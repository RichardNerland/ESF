"""World Bank WDI indicators -> Parquet (all countries, so peers/comparators are covered)."""

from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

BASE = "https://api.worldbank.org/v2/country/all/indicator/{indicator}"


def parse_page(body: list) -> tuple[dict, list[dict]]:
    meta, rows = body[0], body[1] or []
    out = [
        {
            "iso3": r.get("countryiso3code") or None,
            "wb_country_id": r["country"]["id"],
            "indicator_code": r["indicator"]["id"],
            "year": int(r["date"]),
            "value": r["value"],
        }
        for r in rows
    ]
    return meta, out


def run(refresh: bool = False) -> Path:
    cfg = settings()["wdi"]
    cache = paths().raw / "wdi"
    last_year = dt.date.today().year
    records: list[dict] = []
    groups = [(cfg["indicators"], cfg["first_year"]),
              (cfg.get("fx_indicators", {}), cfg.get("fx_first_year", cfg["first_year"]))]
    for code, name, first_year in [(c, n, y) for ind, y in groups for c, n in ind.items()]:
        page = 1
        n_before = len(records)
        while True:
            params = {"format": "json", "per_page": 20000, "page": page,
                      "date": f"{first_year}:{last_year}"}
            payload, _ = http.get_json_cached(BASE.format(indicator=code), cache, params=params,
                                              refresh=refresh)
            meta, rows = parse_page(payload["body"])
            for r in rows:
                r["indicator"] = name
            records.extend(rows)
            if page >= int(meta.get("pages", 1)):
                break
            page += 1
        got, expected = len(records) - n_before, int(meta.get("total", 0))
        if got != expected:
            # The API pages by `per_page`; anything short of `total` means a page was lost.
            raise RuntimeError(f"WDI {code}: got {got} rows, API reports total {expected}")
        log.info("WDI %s: %d rows (all %d pages)", code, got, int(meta.get("pages", 1)))
    df = pl.DataFrame(records, schema={
        "iso3": pl.Utf8, "wb_country_id": pl.Utf8, "indicator_code": pl.Utf8, "year": pl.Int32,
        "value": pl.Float64, "indicator": pl.Utf8,
    }).filter(pl.col("iso3").is_not_null() & pl.col("value").is_not_null())
    dest = paths().parquet / "wdi" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("WDI -> %s (%d rows)", dest, df.height)
    return dest
