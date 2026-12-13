"""HTTP helpers: retries with backoff and a file cache for raw downloads.

Every raw payload is written under data/raw so reruns are reproducible offline and
the exact bytes behind each Parquet table can be inspected.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import ssl
import time
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=30.0)
USER_AGENT = "esf-macro-etl/0.1 (research pipeline)"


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
    pass


def get(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retries: int = 5,
    backoff_s: float = 2.0,
    http: httpx.Client | None = None,
) -> httpx.Response:
    own = http is None
    http = http or client()
    try:
        last: Exception | None = None
        for attempt in range(retries):
            try:
                resp = http.get(url, params=params, headers=headers)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise HttpError(f"HTTP {resp.status_code} from {url}")
                if resp.status_code >= 400:
                    # Client errors are not retried; surface the body for debugging.
                    raise HttpError(f"HTTP {resp.status_code} from {url}: {resp.text[:300]}")
                return resp
            except (httpx.TransportError, HttpError) as exc:
                if isinstance(exc, HttpError) and "HTTP 4" in str(exc) and "429" not in str(exc):
                    raise
                last = exc
                wait = backoff_s * (2**attempt)
                log.warning("GET %s failed (%s); retry %d/%d in %.0fs", url, exc, attempt + 1,
                            retries, wait)
                time.sleep(wait)
        raise HttpError(f"giving up on {url}: {last}")
    finally:
        if own:
            http.close()


def download(url: str, dest: Path, *, refresh: bool = False, **kw: Any) -> Path:
    """Stream a file to dest (skips if present unless refresh)."""
    if dest.exists() and dest.stat().st_size > 0 and not refresh:
        log.info("cached: %s", dest.name)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(5):
        try:
            with client() as http, http.stream("GET", url, **kw) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for chunk in resp.iter_bytes(1 << 20):
                        fh.write(chunk)
            tmp.replace(dest)
            log.info("downloaded %s (%.1f MB)", dest.name, dest.stat().st_size / 1e6)
            return dest
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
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


def cache_key(url: str, params: dict[str, Any] | None) -> str:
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
) -> tuple[Any, bool]:
    """Return (json, from_cache). Secrets in headers never reach the cache key or file."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key(url, params)}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text()), True
    resp = get(url, params=params, headers=headers, http=http)
    payload = decode_json(resp)
    path.write_text(json.dumps({"_request": {"url": url, "params": params}, "body": payload}))
    return {"_request": {"url": url, "params": params}, "body": payload}, False


def post_json_cached(
    url: str,
    cache_dir: Path,
    *,
    json_body: dict[str, Any],
    retries: int = 5,
    backoff_s: float = 2.0,
    refresh: bool = False,
    http: httpx.Client | None = None,
) -> tuple[Any, bool]:
    """POST a JSON body (e.g. a GraphQL query) with retries; cache like get_json_cached."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key(url, json_body)}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text()), True
    own = http is None
    http = http or client()
    try:
        last: Exception | None = None
        for attempt in range(retries):
            try:
                resp = http.post(url, json=json_body)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise HttpError(f"HTTP {resp.status_code} from {url}")
                if resp.status_code >= 400:
                    raise HttpError(f"HTTP {resp.status_code} from {url}: {resp.text[:300]}")
                break
            except (httpx.TransportError, HttpError) as exc:
                if isinstance(exc, HttpError) and "HTTP 4" in str(exc) and "429" not in str(exc):
                    raise
                last = exc
                wait = backoff_s * (2**attempt)
                log.warning("POST %s failed (%s); retry %d/%d in %.0fs", url, exc, attempt + 1,
                            retries, wait)
                time.sleep(wait)
        else:
            raise HttpError(f"giving up on {url}: {last}")
    finally:
        if own:
            http.close()
    out = {"_request": {"url": url, "json": json_body}, "body": resp.json()}
    path.write_text(json.dumps(out))
    return out, False
