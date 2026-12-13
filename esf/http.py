"""HTTP helpers: per-host pacing, daily call budgets, retries and a file cache.

Every raw payload is written under data/raw so reruns are reproducible offline and the exact
bytes behind each Parquet table can be inspected. Because responses are cached, a run that
stops on a quota resumes where it left off: only uncached calls touch the network.

API rules live in config/pipeline.yaml under `api_limits` (one entry per host) and are
documented for humans and agents in .claude/skills/esf-data-apis/.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
import ssl
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=30.0)
USER_AGENT = "esf-macro-etl/0.1 (research pipeline)"
MAX_RETRY_WAIT_S = 120.0


def _verify() -> ssl.SSLContext | bool:
    bundle = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if bundle and Path(bundle).exists():
        return ssl.create_default_context(cafile=bundle)
    return True


def client() -> httpx.Client:
    return httpx.Client(
        timeout=DEFAULT_TIMEOUT,
        verify=_verify(),
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )


class HttpError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


class QuotaExceeded(HttpError):
    """The API (or our own daily budget) says stop. Cached progress is kept; rerun later."""


# --- per-host policy -------------------------------------------------------------------------

@dataclass
class HostPolicy:
    min_interval_s: float = 0.0       # minimum gap between network calls to this host
    daily_budget: int | None = None   # max network calls per UTC day (None = unlimited)


_POLICIES: dict[str, HostPolicy] = {}
_LAST_CALL: dict[str, float] = {}
_LEDGER_DIR: Path | None = None


def configure(limits: dict[str, dict] | None, ledger_dir: Path | None) -> None:
    """Load `api_limits` from config. Called once by the CLI; tests may call it directly."""
    global _LEDGER_DIR
    _POLICIES.clear()
    for host, spec in (limits or {}).items():
        _POLICIES[host] = HostPolicy(float(spec.get("min_interval_s", 0.0)),
                                     spec.get("daily_budget"))
    _LEDGER_DIR = ledger_dir


def _host(url: str) -> str:
    return urlsplit(url).hostname or ""


def _ledger_path(host: str) -> Path | None:
    if _LEDGER_DIR is None:
        return None
    return _LEDGER_DIR / f"{host}-{dt.datetime.now(dt.UTC).date().isoformat()}.count"


def calls_today(host: str) -> int:
    path = _ledger_path(host)
    return int(path.read_text()) if path and path.exists() else 0


def _before_call(url: str) -> None:
    host = _host(url)
    policy = _POLICIES.get(host)
    if policy is None:
        return
    if policy.daily_budget is not None and calls_today(host) >= policy.daily_budget:
        raise QuotaExceeded(
            f"daily call budget for {host} ({policy.daily_budget}) used up; cached progress is "
            "kept, rerun after 00:00 UTC to resume")
    wait = _LAST_CALL.get(host, 0.0) + policy.min_interval_s - time.monotonic()
    if wait > 0:
        time.sleep(wait)


def _after_call(url: str) -> None:
    host = _host(url)
    _LAST_CALL[host] = time.monotonic()
    path = _ledger_path(host)
    if path is not None and host in _POLICIES:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(calls_today(host) + 1))


# --- request core ----------------------------------------------------------------------------

_QUOTA_RE = re.compile(r"quota", re.IGNORECASE)


def _retry_after(resp: httpx.Response, default: float) -> float:
    value = resp.headers.get("Retry-After")
    if value:
        try:
            return min(float(value), MAX_RETRY_WAIT_S)
        except ValueError:
            pass
    m = re.search(r"try again in (\d+) seconds?", resp.text, re.IGNORECASE)
    return min(float(m.group(1)), MAX_RETRY_WAIT_S) if m else default


def request(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    retries: int = 5,
    backoff_s: float = 2.0,
    http: httpx.Client | None = None,
) -> httpx.Response:
    """One logical call: pacing + budget, retries on transport errors / 429 / 5xx.

    429 waits for Retry-After (or the "try again in N seconds" text). A 403 or 429 whose body
    mentions a quota raises QuotaExceeded immediately: retrying cannot help until it resets.
    Other 4xx raise HttpError with the status and body (callers parse some of them).
    """
    own = http is None
    http = http or client()
    try:
        last: Exception | None = None
        for attempt in range(retries):
            _before_call(url)
            try:
                resp = http.request(method, url, params=params, headers=headers, json=json_body)
            except httpx.TransportError as exc:
                _after_call(url)
                last = exc
                wait = backoff_s * (2**attempt)
                log.warning("%s %s failed (%s); retry %d/%d in %.0fs", method, url, exc,
                            attempt + 1, retries, wait)
                time.sleep(wait)
                continue
            _after_call(url)
            status = resp.status_code
            if status in (403, 429) and _QUOTA_RE.search(resp.text):
                raise QuotaExceeded(f"{_host(url)} quota exhausted: {resp.text[:200]}",
                                    status, resp.text)
            if status == 429 or status >= 500:
                wait = _retry_after(resp, backoff_s * (2**attempt))
                last = HttpError(f"HTTP {status} from {url}", status, resp.text)
                log.warning("%s %s -> HTTP %d; retry %d/%d in %.0fs", method, url, status,
                            attempt + 1, retries, wait)
                time.sleep(wait)
                continue
            if status >= 400:
                raise HttpError(f"HTTP {status} from {url}: {resp.text[:300]}", status, resp.text)
            return resp
        raise HttpError(f"giving up on {url}: {last}")
    finally:
        if own:
            http.close()


def get(url: str, **kw: Any) -> httpx.Response:
    return request("GET", url, **kw)


def download(url: str, dest: Path, *, refresh: bool = False, **kw: Any) -> Path:
    """Stream a file to dest (skips if present unless refresh)."""
    if dest.exists() and dest.stat().st_size > 0 and not refresh:
        log.info("cached: %s", dest.name)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(5):
        _before_call(url)
        try:
            with client() as http, http.stream("GET", url, **kw) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for chunk in resp.iter_bytes(1 << 20):
                        fh.write(chunk)
            _after_call(url)
            tmp.replace(dest)
            log.info("downloaded %s (%.1f MB)", dest.name, dest.stat().st_size / 1e6)
            return dest
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            _after_call(url)
            wait = 2.0 * (2**attempt)
            log.warning("download %s failed (%s); retry in %.0fs", url, exc, wait)
            time.sleep(wait)
    raise HttpError(f"giving up downloading {url}")


def decode_json(resp: httpx.Response) -> Any:
    """JSON body, tolerating 204 No Content and non-UTF-8 (Latin-1) payloads."""
    if resp.status_code == 204 or not resp.content:
        return None
    try:
        text = resp.content.decode("utf-8")
    except UnicodeDecodeError:
        text = resp.content.decode("latin-1")
    return json.loads(text)


def cache_key(url: str, params: Any) -> str:
    blob = json.dumps({"url": url, "params": params or {}}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def get_json_cached(
    url: str,
    cache_dir: Path,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    refresh: bool = False,
    http: httpx.Client | None = None,
    keep_headers: tuple[str, ...] = (),
) -> tuple[Any, bool]:
    """Return ({"_request", "body", "headers"}, from_cache).

    Request-header secrets never reach the cache. `keep_headers` names response headers to
    store (e.g. pagination totals such as X-WP-TotalPages), so cached reruns can page too.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key(url, params)}.json"
    if path.exists() and not refresh:
        payload = json.loads(path.read_text())
        if all(h.lower() in payload.get("headers", {}) for h in keep_headers):
            return payload, True
    resp = get(url, params=params, headers=headers, http=http)
    out = {"_request": {"url": url, "params": params}, "body": decode_json(resp),
           "headers": {h.lower(): resp.headers.get(h) for h in keep_headers}}
    path.write_text(json.dumps(out))
    return out, False


def post_json_cached(
    url: str,
    cache_dir: Path,
    *,
    json_body: dict[str, Any],
    refresh: bool = False,
    http: httpx.Client | None = None,
) -> tuple[Any, bool]:
    """POST a JSON body (e.g. a GraphQL query); cache like get_json_cached."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key(url, json_body)}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text()), True
    resp = request("POST", url, json_body=json_body, http=http)
    out = {"_request": {"url": url, "json": json_body}, "body": decode_json(resp)}
    path.write_text(json.dumps(out))
    return out, False
