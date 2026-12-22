"""Long-run context for the 1962+ backtest: real incomes and population (Maddison Project
Database 2023, CC BY 4.0, 1950-2022) and a US price deflator (World Bank, 1960+).

WDI misses Taiwan and most countries before 1960-1990; Maddison covers both. Trade values are in
current dollars, so thresholds like "$25M more a year" are compared in constant dollars.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)


def maddison(xlsx: Path) -> pl.DataFrame:
    """The 'Full data' sheet -> iso3, year, gdp_pc_real (2011 int. $), population."""
    d = pl.read_excel(xlsx, sheet_name="Full data", engine="openpyxl",
                      infer_schema_length=None)
    return (d.select(iso3=pl.col("countrycode"), year=pl.col("year").cast(pl.Int64),
                     gdp_pc_real=pl.col("gdppc").cast(pl.Float64),
                     population=pl.col("pop").cast(pl.Float64) * 1000)
             .filter((pl.col("year") >= 1950) & pl.col("gdp_pc_real").is_not_null()))


def deflator(rows: list[dict]) -> pl.DataFrame:
    """World Bank rows for one US price index -> year, price (last year = 1)."""
    d = pl.DataFrame([{"year": int(r["date"]), "index": r["value"]} for r in rows
                      if r["value"] is not None]).sort("year")
    return d.select(pl.col("year").cast(pl.Int64), price=pl.col("index") / pl.col("index").last())


def run(refresh: bool = False) -> dict[str, Path]:
    cfg, raw, pq = settings()["long_run"], paths().raw / "long_run", paths().parquet
    xlsx = http.download(cfg["maddison_url"], raw / "mpd2023.xlsx", refresh=refresh)
    payload, _ = http.get_json_cached(cfg["deflator_url"], raw, params={
        "format": "json", "per_page": 200}, refresh=refresh)
    out = {}
    for name, df in {"maddison": maddison(xlsx),
                     "us_deflator": deflator(payload["body"][1])}.items():
        out[name] = pq / name / "data.parquet"
        out[name].parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(out[name])
        log.info("long run: %s, %d rows, %s-%s", name, df.height, df["year"].min(),
                 df["year"].max())
    return out
