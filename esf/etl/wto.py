"""WTO Timeseries API tariffs -> Parquet. Skipped (with a warning) when WTO_API_KEY is unset.

Verified against the live API (2026-12-13):
- HS_A_0010: MFN simple average ad valorem duty by HS6, per importing economy.
- HS_P_0070: lowest preferential ad valorem duty by HS6, per importer x beneficiary partner.
- Economy codes are 3-digit WTO codes (mostly UN M49; EU = 918). r/p accept "all".
- A product code missing from the indicator's classification fails the whole call with 400,
  so unknown codes are dropped and the call retried. 204 means no data.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, secret, settings

log = logging.getLogger(__name__)

MISSING_PRODUCTS = re.compile(r"Product codes have not been found[^:]*:\s*([\d,\s]+)")
MISSING_PARTNERS = re.compile(r"Partner codes have not been found[^:]*:\s*\[?([\d,\s]+)")

SCHEMA = {
    "indicator": pl.Utf8, "indicator_code": pl.Utf8, "reporter_wto": pl.Utf8,
    "reporter_iso3": pl.Utf8, "partner_wto": pl.Utf8, "partner_iso3": pl.Utf8, "hs6": pl.Utf8, "year": pl.Int32,
    "value": pl.Float64, "unit": pl.Utf8,
}


class Truncated(RuntimeError):
    """/data returned fewer rows than /data_count promised."""


COUNT_ONLY_DROP = ("fmt", "mode", "max", "lang")


def _call(base_url: str, endpoint: str, params: dict, headers: dict, refresh: bool
          ) -> tuple[object, dict]:
    """GET base/endpoint, dropping product or partner codes the API rejects with a 400.

    Returns (body, params actually used). Body is None for 204 No Content.
    """
    params = dict(params)
    while params.get("pc") and params.get("p", "x"):
        try:
            payload, _ = http.get_json_cached(f"{base_url}/{endpoint}", paths().raw / "wto",
                                              params=params, headers=headers, refresh=refresh)
            return payload["body"], params
        except http.HttpError as exc:
            for field, pattern in (("pc", MISSING_PRODUCTS), ("p", MISSING_PARTNERS)):
                m = pattern.search(str(exc))
                if m and field in params:
                    missing = {c.strip() for c in m.group(1).split(",") if c.strip()}
                    log.warning("WTO %s: dropping unknown %s codes %s", params["i"], field,
                                sorted(missing))
                    params[field] = ",".join(c for c in params[field].split(",")
                                             if c not in missing)
                    break
            else:
                raise
    return None, params


def _fetch(base_url: str, params: dict, headers: dict, refresh: bool,
           max_rows: int = 1_000_000) -> list[dict]:
    """All rows for a /data query, never silently truncated.

    /data stops at `max` rows without saying so, so ask /data_count first. If the count is
    above max_rows, split the years (then the product list) and recurse; afterwards check that
    /data returned exactly the promised number of rows.
    """
    count_params = {k: v for k, v in params.items() if k not in COUNT_ONLY_DROP}
    body, used = _call(base_url, "data_count", count_params, headers, refresh)
    count = int(body or 0)
    if count == 0:
        return []
    params = {**params, "pc": used["pc"], **({"p": used["p"]} if "p" in used else {})}
    if count > max_rows:
        years = str(params["ps"]).split(",")
        codes = params["pc"].split(",")
        if len(years) > 1:
            mid = len(years) // 2
            halves = [{**params, "ps": ",".join(years[:mid])}, {**params, "ps": ",".join(years[mid:])}]
        elif len(codes) > 1:
            mid = len(codes) // 2
            halves = [{**params, "pc": ",".join(codes[:mid])}, {**params, "pc": ",".join(codes[mid:])}]
        else:
            raise Truncated(f"WTO {params['i']}: {count} rows for one year and one product")
        return [r for h in halves for r in _fetch(base_url, h, headers, refresh, max_rows)]
    body, _ = _call(base_url, "data", {**params, "max": max_rows}, headers, refresh)
    rows = (body or {}).get("Dataset", []) if isinstance(body, dict) else []
    if len(rows) != count:
        raise Truncated(f"WTO {params['i']}: /data gave {len(rows)} rows, /data_count {count}")
    return rows


def parse(rows: list[dict], name: str, iso3_by_wto: dict[str, str]) -> pl.DataFrame:
    out = [{
        "indicator": name,
        "indicator_code": r.get("IndicatorCode"),
        "reporter_wto": r.get("ReportingEconomyCode"),
        "reporter_iso3": iso3_by_wto.get(r.get("ReportingEconomyCode") or ""),
        "partner_wto": r.get("PartnerEconomyCode"),
        "partner_iso3": iso3_by_wto.get(r.get("PartnerEconomyCode") or ""),
        "hs6": r.get("ProductOrSectorCode"),
        "year": r.get("Year"),
        "value": r.get("Value"),
        "unit": r.get("UnitCode"),
    } for r in rows]
    return pl.DataFrame(out, schema=SCHEMA)


def economies(base_url: str, headers: dict, refresh: bool) -> dict[str, str]:
    payload, _ = http.get_json_cached(f"{base_url}/reporters", paths().raw / "wto",
                                      params={"lang": 1}, headers=headers, refresh=refresh)
    return {r["code"]: r.get("iso3A") for r in payload["body"] or []}


def run(hs6: list[str], refresh: bool = False, african_iso3: list[str] | None = None
        ) -> Path | None:
    key = secret("WTO_API_KEY")
    if not key:
        log.warning("WTO_API_KEY not set: skipping WTO tariffs (see .env.example)")
        return None
    cfg = settings()["wto"]
    headers = {"Ocp-Apim-Subscription-Key": key}
    base = cfg["base_url"]
    years = ",".join(str(y) for y in range(cfg["first_year"], dt.date.today().year + 1))
    iso3_by_wto = economies(base, headers, refresh)
    max_rows = int(cfg.get("max_rows_per_call", 1_000_000))
    frames = []

    for code, name in cfg["mfn_indicators"].items():
        params = {"i": code, "r": "all", "pc": ",".join(hs6), "ps": years, "fmt": "json",
                  "mode": "full", "lang": 1}
        frames.append(parse(_fetch(base, params, headers, refresh, max_rows), name, iso3_by_wto))

    wto_by_iso3 = {iso3: code for code, iso3 in iso3_by_wto.items() if iso3}
    partners = ",".join(sorted(wto_by_iso3[i] for i in (african_iso3 or []) if i in wto_by_iso3))
    if partners:
        for code, name in cfg["preferential_indicators"].items():
            for reporter in cfg["preference_markets"]:
                params = {"i": code, "r": reporter, "p": partners, "pc": ",".join(hs6),
                          "ps": years, "fmt": "json", "mode": "full", "lang": 1}
                frames.append(parse(_fetch(base, params, headers, refresh, max_rows), name,
                                    iso3_by_wto))

    df = pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)
    dest = paths().parquet / "wto_tariffs" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("WTO -> %s (%d rows)", dest, df.height)
    return dest
