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


def _fetch(base_url: str, params: dict, headers: dict, refresh: bool) -> list[dict]:
    """Call /data, dropping product or partner codes the API does not know about."""
    params = dict(params)
    while params["pc"] and params.get("p", "x"):
        try:
            payload, _ = http.get_json_cached(f"{base_url}/data", paths().raw / "wto",
                                              params=params, headers=headers, refresh=refresh)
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
            continue
        body = payload["body"]
        return (body or {}).get("Dataset", []) if isinstance(body, dict) else []
    return []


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
    frames = []

    for code, name in cfg["mfn_indicators"].items():
        params = {"i": code, "r": "all", "pc": ",".join(hs6), "ps": years, "fmt": "json",
                  "mode": "full", "max": 1000000, "lang": 1}
        frames.append(parse(_fetch(base, params, headers, refresh), name, iso3_by_wto))

    wto_by_iso3 = {iso3: code for code, iso3 in iso3_by_wto.items() if iso3}
    partners = ",".join(sorted(wto_by_iso3[i] for i in (african_iso3 or []) if i in wto_by_iso3))
    if partners:
        for code, name in cfg["preferential_indicators"].items():
            for reporter in cfg["preference_markets"]:
                params = {"i": code, "r": reporter, "p": partners, "pc": ",".join(hs6),
                          "ps": years, "fmt": "json", "mode": "full", "max": 1000000, "lang": 1}
                frames.append(parse(_fetch(base, params, headers, refresh), name, iso3_by_wto))

    df = pl.concat(frames) if frames else pl.DataFrame(schema=SCHEMA)
    dest = paths().parquet / "wto_tariffs" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("WTO -> %s (%d rows)", dest, df.height)
    return dest
