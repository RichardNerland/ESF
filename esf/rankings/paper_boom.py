"""Baseline "paper boom" rankings for (country x feedstock x upgraded product) branches.

INTERIM SCORE (Phase 1). Phase 3 replaces it with the Fellows Ventures BOTEC math:

    potential_usd   = feedstock_t * processing_share * yield * world_unit_value_usd_per_t
    capped_usd      = min(potential_usd, market_capture_cap * world_exports_usd)
    headroom_usd    = max(0, capped_usd - current_target_exports_usd)
    paper_boom_score = headroom_usd / gdp_per_capita_usd

The score reads as "how many average local annual incomes the untapped export headroom is
worth", which keeps the poverty weighting of the BOTEC without its uncalibrated haircuts.
processing_share, market_capture_cap and all template yields are GUESSES (config/seeds).
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

import polars as pl

from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

NODE_NAMESPACE = uuid.UUID("3f6c1a4e-5b8d-4c1e-9a7e-0e5f2d9b6a11")


def node_id(iso3: str, template_id: str) -> str:
    """Stable id so later phases (markups, slippage) can key on the same branch."""
    return str(uuid.uuid5(NODE_NAMESPACE, f"{iso3}|{template_id}"))


def feedstock_production(fao: pl.DataFrame, geo: pl.DataFrame, products: pl.DataFrame,
                         window: int, wood_density: float) -> pl.DataFrame:
    """Average production (tonnes) over the last `window` years, per country and feedstock."""
    feed = products.filter(pl.col("fao_item_code").is_not_null()).select(
        "product_id", pl.col("fao_dataset").alias("dataset"), pl.col("fao_item_code")
        .alias("item_code"), "unit_basis")
    countries = geo.filter(pl.col("fao_area_code").is_not_null()).select(
        "iso3", "fao_area_code", "is_africa_in_scope")
    prod = (
        fao.filter(pl.col("element") == "Production")
        .join(feed, on=["dataset", "item_code"])
        .join(countries, on="fao_area_code")
    )
    last_year = prod.group_by("product_id").agg(pl.col("year").max().alias("last_year"))
    prod = prod.join(last_year, on="product_id").filter(
        pl.col("year") > pl.col("last_year") - window)
    out = prod.group_by("product_id", "iso3", "is_africa_in_scope", "unit_basis", "last_year").agg(
        pl.col("value").mean().alias("feedstock_native"),
    ).with_columns(
        pl.when(pl.col("unit_basis") == "m3")
        .then(pl.col("feedstock_native") * wood_density)
        .otherwise(pl.col("feedstock_native"))
        .alias("feedstock_t"),
    )
    world = out.group_by("product_id").agg(pl.col("feedstock_t").sum().alias("world_feedstock_t"))
    return out.join(world, on="product_id").with_columns(
        (pl.col("feedstock_t") / pl.col("world_feedstock_t")).alias("world_feedstock_share")
    ).rename({"last_year": "fao_last_year"})


def country_exports(trade: pl.DataFrame, geo: pl.DataFrame, cif_to_fob: float) -> pl.DataFrame:
    """Per (iso3, hs6, year) exports: reported where available, else mirror * cif_to_fob."""
    codes = geo.filter(pl.col("comtrade_code").is_not_null()).select("iso3", "comtrade_code")
    reported = (
        trade.filter((pl.col("query_kind") == "reported") & (pl.col("partner_code") == 0))
        .join(codes, left_on="reporter_code", right_on="comtrade_code")
        .group_by("iso3", "hs6", "year")
        .agg(pl.col("value_usd").sum().alias("reported_usd"),
             pl.col("net_wgt_kg").sum().alias("reported_kg"))
    )
    mirror = (
        trade.filter(pl.col("query_kind") == "mirror")
        .join(codes, left_on="partner_code", right_on="comtrade_code")
        .group_by("iso3", "hs6", "year")
        .agg((pl.col("value_usd").sum() * cif_to_fob).alias("mirror_usd"))
    )
    both = reported.join(mirror, on=["iso3", "hs6", "year"], how="full", coalesce=True)
    return both.with_columns(
        pl.coalesce("reported_usd", "mirror_usd").alias("exports_usd"),
        pl.when(pl.col("reported_usd").is_not_null()).then(pl.lit("reported"))
        .otherwise(pl.lit("mirror")).alias("exports_source"),
    )


def world_markets(trade: pl.DataFrame, geo: pl.DataFrame) -> pl.DataFrame:
    """World exports and unit value per HS6, averaged over the configured years."""
    codes = geo.filter(pl.col("comtrade_code").is_not_null()).select("comtrade_code")
    rep = trade.filter((pl.col("query_kind") == "reported") & (pl.col("partner_code") == 0)).join(
        codes, left_on="reporter_code", right_on="comtrade_code", how="semi")
    by_year = rep.group_by("hs6", "year").agg(
        pl.col("value_usd").sum().alias("world_exports_usd"),
        pl.col("value_usd").filter(pl.col("net_wgt_kg") > 0).sum().alias("_v_w"),
        pl.col("net_wgt_kg").filter(pl.col("net_wgt_kg") > 0).sum().alias("_kg"),
        pl.len().alias("n_reporters"),
    )
    return by_year.group_by("hs6").agg(
        pl.col("world_exports_usd").mean(),
        (pl.col("_v_w").sum() / (pl.col("_kg").sum() / 1000)).alias("unit_value_usd_per_t"),
        pl.col("n_reporters").max(),
        pl.col("year").max().alias("trade_last_year"),
    )


def latest_wdi(wdi: pl.DataFrame, indicator: str) -> pl.DataFrame:
    return (
        wdi.filter(pl.col("indicator") == indicator)
        .sort("year")
        .group_by("iso3")
        .agg(pl.col("value").last().alias(indicator), pl.col("year").last()
             .alias(f"{indicator}_year"))
    )


def tariff_context(wto: pl.DataFrame | None) -> tuple[pl.DataFrame | None, pl.DataFrame | None]:
    """Latest MFN duty in the EU/US/China per HS6, and the best preferential duty an African
    exporter gets across the WTO preference markets (informational; not in the score)."""
    if wto is None or wto.is_empty():
        return None, None
    latest = wto.sort("year").group_by("indicator", "reporter_iso3", "partner_iso3", "hs6",
                                       maintain_order=True).last()
    mfn = (
        latest.filter((pl.col("indicator") == "mfn_applied_simple_avg")
                      & pl.col("reporter_iso3").is_in(["EEC", "USA", "CHN"]))
        .pivot(on="reporter_iso3", index="hs6", values="value")
        .rename({"EEC": "mfn_eu_pct", "USA": "mfn_usa_pct", "CHN": "mfn_chn_pct"}, strict=False)
    )
    pref = (
        latest.filter(pl.col("indicator") == "lowest_preferential_avg")
        .group_by("partner_iso3", "hs6")
        .agg(pl.col("value").min().alias("best_pref_major_markets_pct"))
        .rename({"partner_iso3": "iso3"})
    )
    return mfn, pref


def score(fao: pl.DataFrame, trade: pl.DataFrame, wdi: pl.DataFrame, geo: pl.DataFrame,
          products: pl.DataFrame, templates: pl.DataFrame, cfg: dict | None = None,
          wto: pl.DataFrame | None = None) -> pl.DataFrame:
    cfg = cfg or settings()["paper_boom"]
    prune = cfg["pruning"]

    feed = feedstock_production(fao, geo, products, cfg["production_window_years"],
                                cfg["wood_density_t_per_m3"])
    exports = country_exports(trade, geo, cfg["mirror_cif_to_fob"])
    exp_avg = exports.group_by("iso3", "hs6").agg(
        pl.col("exports_usd").mean(),
        pl.col("exports_source").sort_by("year").last(),
    )
    markets = world_markets(trade, geo)
    gdp = latest_wdi(wdi, "gdp_per_capita_usd")

    target_hs = products.select(pl.col("product_id").alias("target_product_id"),
                                pl.col("hs6").alias("target_hs6"),
                                pl.col("name").alias("target_name"),
                                pl.col("unit_value_override_usd_per_t"))
    feed_meta = products.select(pl.col("product_id").alias("feedstock_product_id"),
                                pl.col("name").alias("feedstock_name"),
                                pl.col("hs6").alias("feedstock_raw_hs6"))
    africa = geo.filter("is_africa_in_scope").select("iso3", "short_name", "analysis_region",
                                                     "is_lldc")

    nodes = (
        templates.join(africa, how="cross")
        .join(target_hs, on="target_product_id", how="left")
        .join(feed_meta, on="feedstock_product_id", how="left")
        .join(feed.select("product_id", "iso3", "feedstock_t", "world_feedstock_share",
                          "fao_last_year"),
              left_on=["feedstock_product_id", "iso3"], right_on=["product_id", "iso3"],
              how="left")
        .join(markets, left_on="target_hs6", right_on="hs6", how="left")
        .join(markets.select("hs6", pl.col("unit_value_usd_per_t").alias("raw_unit_value_usd_per_t")),
              left_on="feedstock_raw_hs6", right_on="hs6", how="left")
        .join(exp_avg.rename({"exports_usd": "current_target_exports_usd",
                              "exports_source": "current_exports_source"}),
              left_on=["iso3", "target_hs6"], right_on=["iso3", "hs6"], how="left")
        .join(exp_avg.select("iso3", "hs6", pl.col("exports_usd").alias("raw_feedstock_exports_usd")),
              left_on=["iso3", "feedstock_raw_hs6"], right_on=["iso3", "hs6"], how="left")
        .join(exp_avg.select(pl.col("iso3").alias("comparator_iso3"), "hs6",
                             pl.col("exports_usd").alias("comparator_target_exports_usd")),
              left_on=["comparator_iso3", "target_hs6"], right_on=["comparator_iso3", "hs6"],
              how="left")
        .join(gdp, on="iso3", how="left")
        .with_columns(
            pl.col("feedstock_t").fill_null(0.0),
            pl.col("current_target_exports_usd").fill_null(0.0),
            pl.col("current_exports_source").fill_null("none"),
            pl.when(pl.col("unit_value_override_usd_per_t").is_not_null())
            .then(pl.lit("seed_override")).otherwise(pl.lit("comtrade_world"))
            .alias("unit_value_source"),
            pl.coalesce("unit_value_override_usd_per_t", "unit_value_usd_per_t")
            .alias("unit_value_usd_per_t"),
        )
        .with_columns(
            # Share of the feedstock (valued at world raw prices) already exported raw.
            (pl.col("raw_feedstock_exports_usd")
             / (pl.col("feedstock_t") * pl.col("raw_unit_value_usd_per_t")))
            .alias("raw_export_ratio"),
        )
    )

    mfn, pref = tariff_context(wto)
    for col in ("mfn_eu_pct", "mfn_usa_pct", "mfn_chn_pct", "best_pref_major_markets_pct"):
        nodes = nodes.with_columns(pl.lit(None, pl.Float64).alias(col))
    if mfn is not None:
        nodes = nodes.drop([c for c in mfn.columns if c != "hs6"]).join(
            mfn, left_on="target_hs6", right_on="hs6", how="left")
    if pref is not None:
        nodes = nodes.drop("best_pref_major_markets_pct").join(
            pref, left_on=["iso3", "target_hs6"], right_on=["iso3", "hs6"], how="left")

    nodes = nodes.with_columns(
        (pl.col("feedstock_t") * cfg["processing_share"] * pl.col("yield_t_per_t_feedstock")
         * pl.col("unit_value_usd_per_t")).alias("potential_exports_usd"),
        (cfg["market_capture_cap"] * pl.col("world_exports_usd")).alias("market_cap_usd"),
        (pl.col("current_target_exports_usd") / pl.col("world_exports_usd"))
        .alias("current_target_export_share"),
    ).with_columns(
        pl.min_horizontal("potential_exports_usd", "market_cap_usd").alias("capped_potential_usd"),
    ).with_columns(
        (pl.col("capped_potential_usd") - pl.col("current_target_exports_usd")).clip(0)
        .alias("headroom_usd"),
    ).with_columns(
        (pl.col("headroom_usd") / pl.col("gdp_per_capita_usd")).alias("paper_boom_score"),
    )

    reasons = pl.concat_list(
        pl.when(pl.col("assumption_status") == "needs_manual_market")
        .then(pl.lit("needs_manual_market")),
        pl.when(pl.col("feedstock_t") < prune["min_feedstock_tonnes"])
        .then(pl.lit("feedstock_below_threshold")),
        pl.when(pl.col("current_target_export_share") >= prune["max_current_target_export_share"])
        .then(pl.lit("already_exporter")),
        pl.when(pl.col("unit_value_usd_per_t") < prune["min_target_unit_value_usd_per_t"])
        .then(pl.lit("low_value_density")),
        pl.when(pl.col("gdp_per_capita_usd").is_null()).then(pl.lit("missing_gdp")),
        pl.when(pl.col("world_exports_usd").is_null() &
                (pl.col("assumption_status") != "needs_manual_market"))
        .then(pl.lit("missing_market_data")),
    ).list.drop_nulls()

    # Data-quality flags do not prune; they tell reviewers which inputs to distrust.
    dq = pl.concat_list(
        pl.when(pl.col("unit_value_source") == "seed_override")
        .then(pl.lit("unit_value_is_seed_guess")),
        pl.when(pl.col("target_product_id").str.starts_with("NICHE:"))
        .then(pl.lit("market_size_is_parent_bucket")),
        pl.when((pl.col("feedstock_t") > 0) & (pl.col("raw_export_ratio").fill_null(0) < 0.01)
                & pl.col("feedstock_raw_hs6").is_not_null())
        .then(pl.lit("raw_exports_under_1pct_of_output")),
        pl.when(pl.col("current_exports_source") == "mirror")
        .then(pl.lit("exports_from_mirror")),
    ).list.drop_nulls()

    nodes = nodes.with_columns(reasons.alias("prune_reasons"), dq.alias("dq_flags")).with_columns(
        pl.when(pl.col("prune_reasons").list.len() == 0).then(pl.lit("auto_generated"))
        .otherwise(pl.lit("pruned")).alias("status"),
        pl.struct("iso3", "template_id").map_elements(
            lambda s: node_id(s["iso3"], s["template_id"]), return_dtype=pl.Utf8).alias("node_id"),
    )
    ranked = nodes.filter(pl.col("status") == "auto_generated").sort(
        "paper_boom_score", descending=True).with_row_index("rank", offset=1)
    nodes = nodes.join(ranked.select("node_id", "rank"), on="node_id", how="left")

    return nodes.select(
        "rank", "node_id", "status", "prune_reasons", "dq_flags", "iso3", "short_name", "analysis_region",
        "is_lldc", "template_id", "category", "feedstock_product_id", "feedstock_name",
        "conversion_process", "target_product_id", "target_name", "target_hs6",
        "comparator_iso3", "assumption_status", "yield_t_per_t_feedstock",
        "feedstock_t", "world_feedstock_share", "fao_last_year", "raw_feedstock_exports_usd",
        "raw_export_ratio", "unit_value_usd_per_t", "unit_value_source", "world_exports_usd", "trade_last_year",
        "current_target_exports_usd", "current_exports_source", "current_target_export_share",
        "comparator_target_exports_usd", "potential_exports_usd", "market_cap_usd",
        "capped_potential_usd", "headroom_usd", "gdp_per_capita_usd", "gdp_per_capita_usd_year",
        "mfn_eu_pct", "mfn_usa_pct", "mfn_chn_pct", "best_pref_major_markets_pct",
        "paper_boom_score",
    ).sort("rank", "paper_boom_score", nulls_last=True, descending=[False, True])


def run() -> Path:
    p = paths()
    fao = pl.read_parquet(p.parquet / "fao_production" / "**" / "*.parquet",
                          hive_partitioning=True)
    trade = pl.read_parquet(p.parquet / "comtrade_hs6" / "data.parquet")
    wdi = pl.read_parquet(p.parquet / "wdi" / "data.parquet")
    geo = pl.read_parquet(p.parquet / "dim_geography" / "data.parquet")
    products = pl.read_parquet(p.parquet / "dim_product_crosswalk" / "data.parquet")
    templates = pl.read_parquet(p.parquet / "conversion_templates" / "data.parquet")
    wto_path = p.parquet / "wto_tariffs" / "data.parquet"
    wto = pl.read_parquet(wto_path) if wto_path.exists() else None

    nodes = score(fao, trade, wdi, geo, products, templates, wto=wto)
    dest = p.parquet / "paper_boom_candidates" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    nodes.write_parquet(dest)

    top_n = settings()["paper_boom"]["top_n"]
    top = nodes.filter(pl.col("rank").is_not_null()).head(top_n).with_columns(
        pl.col("prune_reasons").list.join(";"), pl.col("dq_flags").list.join(";"))
    top.write_csv(p.outputs / f"paper_boom_top{top_n}.csv")
    reports = REPO_ROOT / "reports"
    reports.mkdir(exist_ok=True)
    top.write_csv(reports / f"paper_boom_top{top_n}.csv", float_precision=4)
    log.info("paper boom: %d branches, %d unpruned -> %s", nodes.height,
             nodes["rank"].is_not_null().sum(), dest)
    return dest
