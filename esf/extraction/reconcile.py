"""Price reconciliation (PRD v1.1 §3.3): do report prices match the big databases?

One row per extracted price benchmark (farmgate or FOB), compared with:
- the FAOSTAT producer price (PP) for the same item, country and year (± window), only when
  the report price is in the same physical form as FAOSTAT's (price_form == "fao_basis").
  fao_pp_status says why a price was not compared: form_not_comparable, no_year,
  no_fao_series (FAOSTAT has no PP for that country and item) or no_fao_year_in_window;
- the Comtrade export unit value of the commodity's HS6 for the same country and year
  (± window): the country's own reported exports, else importers' mirror imports scaled from
  CIF to FOB.

A benchmark without data_year uses its document's pub_year - 1 (year_source records which).
Ratios are report / database; `outside_band` flags ratios outside the configured band.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf.config import paths, settings
from esf.extraction.aliases import norm_commodity

log = logging.getLogger(__name__)

PRICE_FIELDS = ("farmgate_price_usd_per_t", "fob_price_usd_per_t")


def price_benchmarks(bench: pl.DataFrame, aliases: pl.DataFrame,
                     docs: pl.DataFrame) -> pl.DataFrame:
    """Price rows with alias columns and the year used for matching."""
    pub = docs.select(pl.col("doc_id").alias("source_doc_id"),
                      pl.col("pub_year").cast(pl.Int64, strict=False))
    return (
        bench.filter(pl.col("parameter_name").is_in(PRICE_FIELDS))
        .with_columns(pl.col("commodity").map_elements(norm_commodity, return_dtype=pl.Utf8)
                      .alias("commodity_text"))
        .join(aliases.select("commodity_text", "fao_item_code", "fao_item", "price_form", "hs6"),
              on="commodity_text", how="left")
        .join(pub, on="source_doc_id", how="left")
        .with_columns(
            pl.coalesce(pl.col("data_year"), pl.col("pub_year") - 1).alias("match_year"),
            pl.when(pl.col("data_year").is_not_null()).then(pl.lit("data_year"))
            .when(pl.col("pub_year").is_not_null()).then(pl.lit("pub_year-1"))
            .otherwise(None).alias("year_source"),
        )
    )


def fao_producer_prices(fao: pl.DataFrame, geo: pl.DataFrame) -> pl.DataFrame:
    """(iso3, fao_item_code, year) -> USD/t from FAOSTAT PP."""
    return (
        fao.filter((pl.col("dataset") == "PP") & (pl.col("element") == "Producer Price (USD/tonne)"))
        .join(geo.select("iso3", "fao_area_code").drop_nulls(), on="fao_area_code")
        .select("iso3", pl.col("item_code").cast(pl.Int64).alias("fao_item_code"),
                pl.col("year").cast(pl.Int64), pl.col("value").alias("usd_per_t"))
    )


def export_unit_values(trade: pl.DataFrame, geo: pl.DataFrame,
                       cif_to_fob: float) -> pl.DataFrame:
    """(iso3, hs6, year) -> export unit value USD/t, own report preferred over mirror."""
    codes = geo.select("iso3", "comtrade_code").drop_nulls()
    weighted = trade.filter(pl.col("net_wgt_kg") > 0)
    own = (
        weighted.filter((pl.col("query_kind") == "reported") & (pl.col("flow") == "X")
                        & (pl.col("partner_code") == 0))
        .join(codes, left_on="reporter_code", right_on="comtrade_code")
        .group_by("iso3", "hs6", "year")
        .agg((pl.col("value_usd").sum() / (pl.col("net_wgt_kg").sum() / 1000)).alias("usd_per_t"))
        .with_columns(pl.lit("reported").alias("uv_source"))
    )
    mirror = (
        weighted.filter((pl.col("query_kind") == "mirror") & (pl.col("flow") == "M"))
        .join(codes, left_on="partner_code", right_on="comtrade_code")
        .group_by("iso3", "hs6", "year")
        .agg((pl.col("value_usd").sum() * cif_to_fob / (pl.col("net_wgt_kg").sum() / 1000))
             .alias("usd_per_t"))
        .with_columns(pl.lit("mirror").alias("uv_source"))
    )
    mirror = mirror.join(own, on=["iso3", "hs6", "year"], how="anti")
    return pl.concat([own, mirror]).with_columns(pl.col("year").cast(pl.Int64))


def nearest_year(left: pl.DataFrame, right: pl.DataFrame, keys: list[str], window: int,
                 prefix: str) -> pl.DataFrame:
    """Attach right.usd_per_t (and uv_source if present) from the closest year within window.

    Ties prefer the earlier year. Adds <prefix>_usd_per_t and <prefix>_year columns.
    """
    extra = [c for c in right.columns if c not in {*keys, "year", "usd_per_t"}]
    cand = (
        left.with_row_index("_rid").select("_rid", *keys, "match_year")
        .join(right, on=keys, how="inner")
        .with_columns((pl.col("year") - pl.col("match_year")).abs().alias("_gap"))
        .filter(pl.col("_gap") <= window)
        .sort("_rid", "_gap", "year")
        .group_by("_rid", maintain_order=True).first()
        .select("_rid", pl.col("usd_per_t").alias(f"{prefix}_usd_per_t"),
                pl.col("year").alias(f"{prefix}_year"),
                *[pl.col(c).alias(f"{prefix}_{c}") for c in extra])
    )
    return left.with_row_index("_rid").join(cand, on="_rid", how="left").drop("_rid")


def reconcile(prices: pl.DataFrame, fao_pp: pl.DataFrame, uv: pl.DataFrame,
              cfg: dict) -> pl.DataFrame:
    lo, hi = cfg["band"]
    window = cfg["year_window"]
    out = nearest_year(
        prices.with_columns(pl.col("country_iso3").alias("iso3")),
        fao_pp, ["iso3", "fao_item_code"], window, "fao_pp")
    out = out.with_columns(  # FAOSTAT comparison only for prices in FAOSTAT's form
        pl.when(pl.col("price_form") == "fao_basis").then(pl.col("fao_pp_usd_per_t"))
        .alias("fao_pp_usd_per_t"))
    series = fao_pp.group_by("iso3", "fao_item_code").agg(
        pl.col("year").min().alias("_pp_first"), pl.col("year").max().alias("_pp_last"))
    out = out.join(series, on=["iso3", "fao_item_code"], how="left").with_columns(
        pl.when(pl.col("price_form") != "fao_basis").then(pl.lit("form_not_comparable"))
        .when(pl.col("fao_pp_usd_per_t").is_not_null()).then(pl.lit("matched"))
        .when(pl.col("match_year").is_null()).then(pl.lit("no_year"))
        .when(pl.col("_pp_last").is_null()).then(pl.lit("no_fao_series"))
        .otherwise(pl.lit("no_fao_year_in_window")).alias("fao_pp_status"),
        pl.col("_pp_last").alias("fao_pp_last_year"),
    ).drop("_pp_first", "_pp_last")
    out = nearest_year(out, uv, ["iso3", "hs6"], window, "export_uv")
    ratio_fao = pl.col("value") / pl.col("fao_pp_usd_per_t")
    ratio_uv = pl.col("value") / pl.col("export_uv_usd_per_t")
    return out.with_columns(
        ratio_fao.alias("ratio_to_fao_pp"),
        ratio_uv.alias("ratio_to_export_uv"),
        ((ratio_fao < lo) | (ratio_fao > hi)).alias("fao_pp_outside_band"),
        ((ratio_uv < lo) | (ratio_uv > hi)).alias("export_uv_outside_band"),
    ).select(
        "source_doc_id", "page_num", "parameter_name", "value", "basis", "extraction_confidence",
        "iso3", "commodity", "commodity_text", "price_form", "fao_item_code", "fao_item", "hs6",
        "data_year", "match_year", "year_source",
        "fao_pp_status", "fao_pp_last_year",
        "fao_pp_usd_per_t", "fao_pp_year", "ratio_to_fao_pp", "fao_pp_outside_band",
        "export_uv_usd_per_t", "export_uv_year", "export_uv_uv_source", "ratio_to_export_uv",
        "export_uv_outside_band",
    ).rename({"export_uv_uv_source": "export_uv_source"})


def summarize(rec: pl.DataFrame, geo: pl.DataFrame) -> pl.DataFrame:
    """By comparison, commodity, region and basis group: counts (values, documents, countries),
    quartiles of the ratio and the share outside the band. One document can contribute many
    values (e.g. year-by-year projections), so read n_docs before trusting a median."""
    region = geo.select("iso3", pl.col("analysis_region").alias("region"))
    long = pl.concat([
        rec.filter(pl.col("ratio_to_fao_pp").is_not_null()).select(
            pl.concat_str(pl.col("parameter_name").str.replace("_price_usd_per_t", ""),
                          pl.lit("_vs_fao_producer_price")).alias("comparison"),
            "fao_item", "iso3", "source_doc_id", "basis", pl.col("ratio_to_fao_pp").alias("ratio"),
            pl.col("fao_pp_outside_band").alias("outside")),
        rec.filter(pl.col("ratio_to_export_uv").is_not_null()).select(
            pl.concat_str(pl.col("parameter_name").str.replace("_price_usd_per_t", ""),
                          pl.lit("_vs_comtrade_export_uv")).alias("comparison"),
            "fao_item", "iso3", "source_doc_id", "basis",
            pl.col("ratio_to_export_uv").alias("ratio"),
            pl.col("export_uv_outside_band").alias("outside")),
    ])
    long = long.join(region, on="iso3", how="left").with_columns(
        pl.when(pl.col("basis") == "observed").then(pl.lit("observed"))
        .otherwise(pl.lit("modelled_or_scenario")).alias("basis_group"))
    return (
        long.group_by("comparison", "fao_item", "region", "basis_group")
        .agg(pl.len().alias("n"), pl.col("source_doc_id").n_unique().alias("n_docs"),
             pl.col("iso3").n_unique().alias("n_countries"),
             pl.col("ratio").quantile(0.25).alias("ratio_p25"),
             pl.col("ratio").median().alias("ratio_median"),
             pl.col("ratio").quantile(0.75).alias("ratio_p75"),
             pl.col("outside").mean().alias("share_outside_band"))
        .with_columns(pl.col(c).round(3) for c in
                      ("ratio_p25", "ratio_median", "ratio_p75", "share_outside_band"))
        .sort("comparison", "fao_item", "region", "basis_group")
    )


def run() -> dict[str, Path]:
    from esf.config import REPO_ROOT

    p = paths()
    cfg = settings()["price_reconciliation"]

    def read(table: str) -> pl.DataFrame:
        return pl.read_parquet(p.parquet / table / "data.parquet")

    geo = read("dim_geography")
    prices = price_benchmarks(read("extracted_benchmarks"), read("benchmark_aliases"),
                              read("report_documents"))
    fao = pl.read_parquet(p.parquet / "fao_production" / "**" / "*.parquet",
                          hive_partitioning=True)
    trade_files = [*sorted((p.parquet / "comtrade_hs6").glob("*.parquet")),
                   *sorted((p.parquet / "comtrade_benchmark_hs6").glob("*.parquet"))]
    if trade_files:
        trade = pl.concat([pl.read_parquet(f) for f in trade_files], how="diagonal_relaxed")
        uv = export_unit_values(trade.unique(["query_kind", "flow", "year", "reporter_code",
                                              "partner_code", "hs6"]),
                                geo, settings()["paper_boom"]["mirror_cif_to_fob"])
    else:
        log.warning("no Comtrade tables (run `esf comtrade` or `esf comtrade-benchmarks`): "
                    "comparing with FAOSTAT producer prices only")
        uv = pl.DataFrame(schema={"iso3": pl.Utf8, "hs6": pl.Utf8, "year": pl.Int64,
                                  "usd_per_t": pl.Float64, "uv_source": pl.Utf8})
    rec = reconcile(prices, fao_producer_prices(fao, geo), uv, cfg)
    summary = summarize(rec, geo)

    dest = p.parquet / "price_reconciliation" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    rec.write_parquet(dest)
    report = REPO_ROOT / "reports" / "price_reconciliation_summary.csv"
    summary.write_csv(report)
    log.info("price reconciliation: %d prices, %d vs FAOSTAT PP, %d vs Comtrade unit value",
             rec.height, rec["ratio_to_fao_pp"].is_not_null().sum(),
             rec["ratio_to_export_uv"].is_not_null().sum())
    return {"price_reconciliation": dest, "summary": report}
