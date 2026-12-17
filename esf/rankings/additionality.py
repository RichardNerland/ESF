"""Additionality screen v0 (PRD v1.1 §5.1): is the branch already happening without us?

Per ranked branch (country × template), evidence from the macro data and from reports:

- share_of_capped_potential: current exports of the target product / capped potential. A
  country that already exports a large part of what we think it could is not a gap.
- export_cagr: growth of the country's exports of the target HS6 over the last
  `cagr_years` years (Growth Lab Atlas), when the base year is above a floor. Fast growth
  from a real base means an industry is emerging without us.
- african_exporters: other African countries exporting more than `peer_floor_usd` of the
  target (latest Atlas year). Evidence only, not scored: peers show plausibility as much as
  competition.
- known_operators: processors named in reports for this country and template
  (known_operators table, each with a page and a verbatim quote).

Tier: low / medium / high additionality, with the rule that fired kept in
`additionality_reasons`. Thresholds live in config `additionality` and are GUESSES.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

OPERATOR_SCHEMA = {"iso3": pl.Utf8, "template_id": pl.Utf8, "operator": pl.Utf8}


def export_growth(atlas_cpy: pl.DataFrame, years: int, base_floor_usd: float) -> pl.DataFrame:
    """(iso3, hs6) -> latest export value, its year, and CAGR over `years` years.

    CAGR is null when either end is missing or the base is below the floor.
    """
    hs6 = atlas_cpy.filter(pl.col("hs6").is_not_null() & pl.col("export_value").is_not_null())
    last = hs6.group_by("iso3", "hs6").agg(pl.col("year").max().alias("latest_year"))
    ends = (
        hs6.join(last, on=["iso3", "hs6"])
        .filter((pl.col("year") == pl.col("latest_year"))
                | (pl.col("year") == pl.col("latest_year") - years))
        .group_by("iso3", "hs6", "latest_year")
        .agg(pl.col("export_value").filter(pl.col("year") == pl.col("latest_year")).first()
             .alias("latest_exports_usd"),
             pl.col("export_value").filter(pl.col("year") < pl.col("latest_year")).first()
             .alias("base_exports_usd"))
    )
    return ends.with_columns(
        pl.when(pl.col("base_exports_usd") >= base_floor_usd)
        .then((pl.col("latest_exports_usd") / pl.col("base_exports_usd")) ** (1 / years) - 1)
        .alias("export_cagr")
    )


def african_peers(atlas_cpy: pl.DataFrame, floor_usd: float) -> pl.DataFrame:
    """(hs6) -> exporting African countries above floor in each one's latest year."""
    hs6 = atlas_cpy.filter(pl.col("hs6").is_not_null())
    latest = hs6.sort("year").group_by("iso3", "hs6").last()
    return (latest.filter(pl.col("export_value") >= floor_usd)
            .group_by("hs6").agg(pl.col("iso3").sort().alias("african_exporters")))


def score(branches: pl.DataFrame, growth: pl.DataFrame, peers: pl.DataFrame,
          operators: pl.DataFrame, cfg: dict) -> pl.DataFrame:
    ops = operators.group_by("iso3", "template_id").agg(
        pl.col("operator").unique().sort().alias("known_operators"))
    df = (
        branches
        .join(growth.rename({"hs6": "target_hs6"}), on=["iso3", "target_hs6"], how="left")
        .join(peers.rename({"hs6": "target_hs6"}), on="target_hs6", how="left")
        .join(ops, on=["iso3", "template_id"], how="left")
        .with_columns(
            (pl.col("current_target_exports_usd") / pl.col("capped_potential_usd"))
            .alias("share_of_capped_potential"),
            pl.col("known_operators").list.len().fill_null(0).alias("n_known_operators"),
            pl.col("african_exporters").list.set_difference(pl.concat_list(pl.col("iso3")))
            .alias("african_exporters"),
        )
    )
    low, med = cfg["low"], cfg["medium"]
    share, cagr, latest, n_ops = (pl.col("share_of_capped_potential"), pl.col("export_cagr"),
                                  pl.col("latest_exports_usd"), pl.col("n_known_operators"))
    rules = {
        "low": [
            (share >= low["share_of_capped_potential"], "already_exports_large_share"),
            ((cagr >= low["export_cagr"]) & (latest >= low["latest_exports_usd"]),
             "fast_growing_exports"),
            (n_ops >= low["known_operators"], "several_known_operators"),
        ],
        "medium": [
            (share >= med["share_of_capped_potential"], "exports_some_share"),
            ((cagr >= med["export_cagr"]) & (latest >= med["latest_exports_usd"]),
             "growing_exports"),
            (n_ops >= med["known_operators"], "known_operator"),
        ],
    }
    reasons = {
        tier: pl.concat_list([pl.when(cond.fill_null(False)).then(pl.lit(name))
                              for cond, name in conds]).list.drop_nulls()
        for tier, conds in rules.items()
    }
    return df.with_columns(
        pl.when(reasons["low"].list.len() > 0).then(pl.lit("low"))
        .when(reasons["medium"].list.len() > 0).then(pl.lit("medium"))
        .otherwise(pl.lit("high")).alias("additionality"),
        pl.when(reasons["low"].list.len() > 0).then(reasons["low"])
        .otherwise(reasons["medium"]).alias("additionality_reasons"),
    )


def load_operators() -> pl.DataFrame:
    path = paths().parquet / "known_operators" / "data.parquet"
    if not path.exists():
        log.warning("no known_operators table yet: operator evidence is empty")
        return pl.DataFrame(schema=OPERATOR_SCHEMA)
    return pl.read_parquet(path).select(list(OPERATOR_SCHEMA))


def run() -> Path:
    p = paths()
    cfg = settings()["additionality"]
    branches = pl.read_parquet(p.parquet / "paper_boom_candidates" / "data.parquet").filter(
        pl.col("rank").is_not_null())
    atlas = pl.read_parquet(p.parquet / "atlas_country_product_year" / "data.parquet")
    out = score(branches, export_growth(atlas, cfg["cagr_years"], cfg["cagr_base_floor_usd"]),
                african_peers(atlas, cfg["peer_floor_usd"]), load_operators(), cfg)
    dest = p.parquet / "branch_additionality" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.write_parquet(dest)
    top = out.sort("rank").head(settings()["paper_boom"]["top_n"]).select(
        "rank", "node_id", "iso3", "short_name", "template_id", "conversion_process",
        "target_hs6", "capped_potential_usd", "current_target_exports_usd",
        "share_of_capped_potential", "latest_exports_usd", "latest_year", "export_cagr",
        pl.col("african_exporters").list.len().alias("n_african_exporters"),
        "n_known_operators", "additionality",
        pl.col("additionality_reasons").list.join(";"),
    )
    top.write_csv(REPO_ROOT / "reports" / "additionality_top100.csv", float_precision=4)
    counts = dict(top.group_by("additionality").len().iter_rows())
    log.info("additionality (top %d): %s", top.height, counts)
    return dest
