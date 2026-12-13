"""WTO Timeseries API tariffs -> Parquet. Skipped (with a warning) when WTO_API_KEY is unset.

UNVERIFIED: written without API access. Indicator codes and response fields must be checked
against GET /indicators and a sample /data call once a key is available.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, secret, settings

log = logging.getLogger(__name__)


def run(hs6: list[str], refresh: bool = False) -> Path | None:
    key = secret("WTO_API_KEY")
    if not key:
        log.warning("WTO_API_KEY not set: skipping WTO tariffs (see .env.example)")
        return None
    cfg = settings()["wto"]
    headers = {"Ocp-Apim-Subscription-Key": key}
    records = []
    for indicator, name in cfg["indicators"].items():
        for reporter in cfg["reporters"]:
            params = {"i": indicator, "r": reporter, "pc": ",".join(hs6), "ps": "all",
                      "fmt": "json", "mode": "full", "max": 1000000}
            payload, _ = http.get_json_cached(f"{cfg['base_url']}/data", paths().raw / "wto",
                                              params=params, headers=headers, refresh=refresh)
            for r in payload["body"].get("Dataset", []):
                records.append({
                    "indicator": name,
                    "indicator_code": indicator,
                    "reporter": r.get("ReportingEconomyCode"),
                    "partner": r.get("PartnerEconomyCode"),
                    "hs6": r.get("ProductOrSectorCode"),
                    "year": r.get("Year"),
                    "value": r.get("Value"),
                })
    df = pl.DataFrame(records, infer_schema_length=None)
    dest = paths().parquet / "wto_tariffs" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("WTO -> %s (%d rows)", dest, df.height)
    return dest
