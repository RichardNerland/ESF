"""UN Comtrade HS6 trade -> Parquet.

Two transports:
- public preview (no key): /public/v1/preview, max 500 rows and one period per call.
- data API (COMTRADE_API_KEY set): /data/v1/get, large pages and multi-period calls.

Two query kinds:
- reported: each reporter's exports to World (partner 0), per HS6.
- mirror: importers' imports from each African partner, per HS6. Many African countries
  report late or not at all, so mirror flows are the usual fallback.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import polars as pl

from esf import http
from esf.config import paths, secret, settings

log = logging.getLogger(__name__)

PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
DATA_URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
PREVIEW_CAP = 500

SCHEMA = {
    "query_kind": pl.Utf8,
    "flow": pl.Utf8,
    "year": pl.Int32,
    "reporter_code": pl.Int32,
    "partner_code": pl.Int32,
    "hs6": pl.Utf8,
    "classification": pl.Utf8,
    "value_usd": pl.Float64,
    "net_wgt_kg": pl.Float64,
    "qty": pl.Float64,
    "qty_unit_code": pl.Int32,
    "is_net_wgt_estimated": pl.Boolean,
    "is_reported": pl.Boolean,
}

Fetcher = Callable[[dict[str, Any]], list[dict]]


def raw_dir() -> Path:
    d = paths().raw / "comtrade"
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_fetcher(refresh: bool = False) -> tuple[Fetcher, bool]:
    """Return (fetch(params) -> rows, uses_key)."""
    key = secret("COMTRADE_API_KEY")
    pause = settings()["comtrade"]["request_pause_s"]
    url = DATA_URL if key else PREVIEW_URL
    headers = {"Ocp-Apim-Subscription-Key": key} if key else None
    cache = raw_dir() / ("api" if key else "preview")

    def fetch(params: dict[str, Any]) -> list[dict]:
        params = {**params, "includeDesc": "false"}
        if key:
            params["maxRecords"] = 250000
        payload, cached = http.get_json_cached(url, cache, params=params, headers=headers,
                                               refresh=refresh)
        body = payload["body"]
        if body.get("error"):
            raise http.HttpError(f"Comtrade error for {params}: {body['error']}")
        if not cached:
            time.sleep(pause)
        return body.get("data") or []

    return fetch, bool(key)


def normalize(rows: Iterable[dict], query_kind: str) -> pl.DataFrame:
    """Keep the plain totals (no mode-of-transport / customs / 2nd-partner breakdown)."""
    out = []
    for r in rows:
        if r.get("motCode", 0) != 0 or r.get("customsCode", "C00") != "C00":
            continue
        if r.get("partner2Code", 0) != 0:
            continue
        out.append({
            "query_kind": query_kind,
            "flow": r["flowCode"],
            "year": int(r["refYear"]),
            "reporter_code": int(r["reporterCode"]),
            "partner_code": int(r["partnerCode"]),
            "hs6": str(r["cmdCode"]),
            "classification": r.get("classificationCode"),
            "value_usd": r.get("primaryValue"),
            "net_wgt_kg": r.get("netWgt") or None,
            "qty": r.get("qty"),
            "qty_unit_code": r.get("qtyUnitCode"),
            "is_net_wgt_estimated": r.get("isNetWgtEstimated"),
            "is_reported": r.get("isReported"),
        })
    return pl.DataFrame(out, schema=SCHEMA)


def _chunks(xs: list, n: int) -> list[list]:
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def fetch_reported(fetch: Fetcher, hs6: list[str], years: list[int], uses_key: bool,
                   batch: int) -> pl.DataFrame:
    frames = []
    year_groups = [years] if uses_key else [[y] for y in years]
    cmd_groups = _chunks(hs6, 50 if uses_key else batch)
    for ys in year_groups:
        for cmds in cmd_groups:
            params = {"period": ",".join(map(str, ys)), "cmdCode": ",".join(cmds),
                      "flowCode": "X", "partnerCode": "0"}
            rows = fetch(params)
            if not uses_key and len(rows) >= PREVIEW_CAP and len(cmds) > 1:
                # Split the batch until each call fits under the preview cap.
                for c in cmds:
                    rows_c = fetch({**params, "cmdCode": c})
                    if len(rows_c) >= PREVIEW_CAP:
                        log.warning("reported %s %s hit the preview cap", c, ys)
                    frames.append(normalize(rows_c, "reported"))
                continue
            frames.append(normalize(rows, "reported"))
    return pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)


def fetch_mirror(fetch: Fetcher, hs6: list[str], years: list[int], partner_codes: list[int],
                 uses_key: bool) -> pl.DataFrame:
    """Imports reported by every country from the given African partners."""
    frames = []

    def pull(cmd: str, ys: list[int], partners: list[int]) -> None:
        params = {"period": ",".join(map(str, ys)), "cmdCode": cmd, "flowCode": "M",
                  "partnerCode": ",".join(map(str, partners))}
        rows = fetch(params)
        if not uses_key and len(rows) >= PREVIEW_CAP:
            if len(partners) == 1:
                log.warning("mirror %s %s partner %s hit the preview cap", cmd, ys, partners)
            else:
                mid = len(partners) // 2
                pull(cmd, ys, partners[:mid])
                pull(cmd, ys, partners[mid:])
                return
        frames.append(normalize(rows, "mirror"))

    year_groups = [years] if uses_key else [[y] for y in years]
    partner_groups = _chunks(sorted(partner_codes), 60 if uses_key else 12)
    for ys in year_groups:
        for cmd in hs6:
            for partners in partner_groups:
                pull(cmd, ys, partners)
    return pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)


def run(hs6: list[str], african_partner_codes: list[int], refresh: bool = False) -> Path:
    cfg = settings()["comtrade"]
    if cfg["scope"] != "crosswalk":
        if not secret("COMTRADE_API_KEY"):
            raise RuntimeError("comtrade.scope=all_hs6_africa needs COMTRADE_API_KEY")
        raise NotImplementedError("all_hs6_africa scope: planned once a key is available")
    fetch, uses_key = make_fetcher(refresh)
    log.info("Comtrade via %s for %d HS6 codes, years %s",
             "data API (key)" if uses_key else "public preview", len(hs6), cfg["years"])
    frames = [fetch_reported(fetch, hs6, cfg["years"], uses_key, cfg["cmd_batch_size"])]
    if cfg["mirror"]:
        frames.append(fetch_mirror(fetch, hs6, cfg["years"], african_partner_codes, uses_key))
    df = pl.concat(frames).unique(
        ["query_kind", "flow", "year", "reporter_code", "partner_code", "hs6"], keep="first"
    )
    dest = paths().parquet / "comtrade_hs6" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("Comtrade -> %s (%d rows)", dest, df.height)
    return dest
