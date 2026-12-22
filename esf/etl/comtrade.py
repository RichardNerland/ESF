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
# Free data-API keys return at most 100k rows per call (premium: 250k), silently: `count`
# equals the rows returned, not the rows that matched. A full page is treated as truncated
# and the query is split. Override with comtrade.max_rows_per_call for premium keys.
API_CAP = 100_000
# Sent on every keyed call. Kept constant so cached responses stay valid; the server caps it.
REQUEST_MAX_RECORDS = 250_000
# Ask only for plain totals: no mode-of-transport, customs-procedure or 2nd-partner breakdown.
TOTALS_ONLY = {"motCode": "0", "customsCode": "C00", "partner2Code": "0"}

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
    url = DATA_URL if key else PREVIEW_URL
    headers = {"Ocp-Apim-Subscription-Key": key} if key else None
    cache = raw_dir() / ("api" if key else "preview")

    def fetch(params: dict[str, Any]) -> list[dict]:
        params = {**params, "includeDesc": "false"}
        if key:
            params["maxRecords"] = REQUEST_MAX_RECORDS
        # Pacing (1 call/s) and the daily budget are enforced in esf.http via api_limits.
        payload, _ = http.get_json_cached(url, cache, params=params, headers=headers,
                                          refresh=refresh)
        body = payload["body"] or {}
        if body.get("error"):
            raise http.HttpError(f"Comtrade error for {params}: {body['error']}")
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


def row_cap(uses_key: bool) -> int:
    if not uses_key:
        return PREVIEW_CAP
    return int(settings()["comtrade"].get("max_rows_per_call", API_CAP))


class Truncated(RuntimeError):
    """A single-code, single-year, single-partner query still filled a page."""


def fetch_reported(fetch: Fetcher, hs6: list[str], years: list[int], uses_key: bool,
                   batch: int) -> pl.DataFrame:
    frames = []
    cap = row_cap(uses_key)

    def pull(cmds: list[str], ys: list[int]) -> None:
        rows = fetch({"period": ",".join(map(str, ys)), "cmdCode": ",".join(cmds),
                      "flowCode": "X", "partnerCode": "0", **TOTALS_ONLY})
        if len(rows) >= cap:
            if len(ys) > 1:
                for y in ys:
                    pull(cmds, [y])
                return
            if len(cmds) > 1:
                mid = len(cmds) // 2
                pull(cmds[:mid], ys)
                pull(cmds[mid:], ys)
                return
            raise Truncated(f"reported {cmds} {ys}: {len(rows)} rows fills a page")
        frames.append(normalize(rows, "reported"))

    year_groups = [years] if uses_key else [[y] for y in years]
    for ys in year_groups:
        for cmds in _chunks(hs6, 50 if uses_key else batch):
            pull(cmds, ys)
    return pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)


def fetch_mirror(fetch: Fetcher, hs6: list[str], years: list[int], partner_codes: list[int],
                 uses_key: bool) -> pl.DataFrame:
    """Imports reported by every country from the given African partners."""
    frames = []
    cap = row_cap(uses_key)

    def pull(cmd: str, ys: list[int], partners: list[int]) -> None:
        params = {"period": ",".join(map(str, ys)), "cmdCode": cmd, "flowCode": "M",
                  "partnerCode": ",".join(map(str, partners)), **TOTALS_ONLY}
        rows = fetch(params)
        if len(rows) >= cap:
            if len(ys) > 1:
                for y in ys:
                    pull(cmd, [y], partners)
                return
            if len(partners) > 1:
                mid = len(partners) // 2
                pull(cmd, ys, partners[:mid])
                pull(cmd, ys, partners[mid:])
                return
            raise Truncated(f"mirror {cmd} {ys} partner {partners}: {len(rows)} rows fills a page")
        frames.append(normalize(rows, "mirror"))

    year_groups = [years] if uses_key else [[y] for y in years]
    partner_groups = _chunks(sorted(partner_codes), 60 if uses_key else 12)
    for ys in year_groups:
        for cmd in hs6:
            for partners in partner_groups:
                pull(cmd, ys, partners)
    return pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)


def fetch_all_hs6(fetch: Fetcher, years: list[int], reporter_codes: list[int],
                  african_codes: list[int], mirror: bool) -> pl.DataFrame:
    """Every HS6 line (cmdCode=AG6). Needs the keyed data API.

    - reported: one call per reporter (all years at once), exports to World. Covering every
      reporter gives world market size and unit value for any HS6, not just the crosswalk.
      A truncated page is split by year.
    - mirror: one call per African partner and year, imports from that partner by everyone.
      A truncated page is split into halves of the importer list until it fits.
    Responses are cached, so a run stopped by the daily quota resumes where it left off.
    """
    frames = []
    importers = sorted(reporter_codes)
    cap = row_cap(uses_key=True)

    def reported(code: int, ys: list[int]) -> None:
        rows = fetch({"reporterCode": code, "period": ",".join(map(str, ys)), "cmdCode": "AG6",
                      "flowCode": "X", "partnerCode": "0", **TOTALS_ONLY})
        if len(rows) >= cap:
            if len(ys) > 1:
                for y in ys:
                    reported(code, [y])
                return
            raise Truncated(f"reported {code} {ys}: {len(rows)} rows fills a page; split by "
                            "HS chapter is not implemented")
        frames.append(normalize(rows, "reported"))

    def mirrored(partner: int, year: int, reporters: list[int] | None) -> None:
        params = {"period": year, "cmdCode": "AG6", "flowCode": "M", "partnerCode": partner,
                  **TOTALS_ONLY}
        if reporters is not None:
            params["reporterCode"] = ",".join(map(str, reporters))
        rows = fetch(params)
        if len(rows) >= cap:
            reporters = reporters or importers
            if len(reporters) > 1:
                mid = len(reporters) // 2
                mirrored(partner, year, reporters[:mid])
                mirrored(partner, year, reporters[mid:])
                return
            raise Truncated(f"mirror partner {partner} {year} reporter {reporters}: page full")
        frames.append(normalize(rows, "mirror"))

    for i, code in enumerate(importers, 1):
        reported(code, list(years))
        if i % 25 == 0:
            log.info("all_hs6 reported: %d/%d reporters", i, len(importers))
    if mirror:
        for i, code in enumerate(sorted(african_codes), 1):
            for year in years:
                mirrored(code, year, None)
            if i % 10 == 0:
                log.info("all_hs6 mirror: %d/%d African partners", i, len(african_codes))
    return pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)


def run_targeted(hs6: list[str], years: list[int], african_partner_codes: list[int],
                 table: str, refresh: bool = False) -> Path:
    """A small extra pull for a few HS6 codes over more years (all reporters' exports to World
    plus mirror imports from African partners), written to its own table so the main
    comtrade_hs6 pull is untouched. Used for price reconciliation of older report prices."""
    fetch, uses_key = make_fetcher(refresh)
    cfg = settings()["comtrade"]
    log.info("Comtrade targeted pull -> %s: %d HS6 codes, years %s", table, len(hs6), years)
    groups = [years[i:i + 12] for i in range(0, len(years), 12)]  # API: <= 12 periods per call
    frames = []
    for ys in groups:
        frames.append(fetch_reported(fetch, hs6, ys, uses_key, cfg["cmd_batch_size"]))
        frames.append(fetch_mirror(fetch, hs6, ys, african_partner_codes, uses_key))
    df = pl.concat(frames).unique(
        ["query_kind", "flow", "year", "reporter_code", "partner_code", "hs6"], keep="first")
    dest = paths().parquet / table / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("Comtrade -> %s (%d rows)", dest, df.height)
    return dest


def resolve_scope(cfg: dict) -> str:
    scope = cfg["scope"]
    if scope == "auto":
        return "all_hs6_africa" if secret("COMTRADE_API_KEY") else "crosswalk"
    if scope == "all_hs6_africa" and not secret("COMTRADE_API_KEY"):
        raise RuntimeError("comtrade.scope=all_hs6_africa needs COMTRADE_API_KEY")
    return scope


def run(hs6: list[str], african_partner_codes: list[int], refresh: bool = False,
        reporter_codes: list[int] | None = None) -> Path:
    cfg = settings()["comtrade"]
    scope = resolve_scope(cfg)
    fetch, uses_key = make_fetcher(refresh)
    if scope == "all_hs6_africa":
        if not reporter_codes:
            raise ValueError("all_hs6_africa needs the list of Comtrade reporter codes")
        log.info("Comtrade all-HS6 via data API: %d reporters, %d African partners, years %s",
                 len(reporter_codes), len(african_partner_codes), cfg["years"])
        frames = [fetch_all_hs6(fetch, cfg["years"], reporter_codes, african_partner_codes,
                                cfg["mirror"])]
    else:
        log.info("Comtrade via %s for %d HS6 codes, years %s",
                 "data API (key)" if uses_key else "public preview", len(hs6), cfg["years"])
        frames = [fetch_reported(fetch, hs6, cfg["years"], uses_key, cfg["cmd_batch_size"])]
        if cfg["mirror"]:
            frames.append(fetch_mirror(fetch, hs6, cfg["years"], african_partner_codes, uses_key))
    df = pl.concat(frames).filter(pl.col("hs6").str.len_chars() == 6).unique(
        ["query_kind", "flow", "year", "reporter_code", "partner_code", "hs6"], keep="first"
    )
    dest = paths().parquet / "comtrade_hs6" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("Comtrade -> %s (%d rows)", dest, df.height)
    return dest
