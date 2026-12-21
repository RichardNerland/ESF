"""Ex-post outcomes for the backtest (PRD section 9.3): did a country's exports boom?

Industry-level outcomes come from trade data, which has a trajectory for every country x
product, so they are not survivorship-biased. For each pilot product family
(seeds/backtest_families.csv) we sum a country's exports over the family's HS codes, by role
(raw, upgraded, raw_or_upgraded where the classification cannot tell them apart), and compute its
world share. Each family uses one classification: HS92 (1995+) for most; HS12 (2012+) where HS92
lumps raw and processed together (cashew: 080131 in shell vs 080132 kernels).

For every country x family x role x base year t, outcomes at t+5 and t+10: exports, world
share, and two boom flags (config `backtest.boom`):
- boom_t{h} ("big"): at t+h, world share >= share_min, and
  world share >= share_multiple x max(share at t, share_floor), and
  exports >= value_min_usd (current USD).
- grow_t{h} ("growth"): at t+h, world share >= growth.share_multiple x max(share at t,
  growth.share_floor), and exports >= growth.value_min_usd. No minimum share, so a country that
  builds a real industry without reaching 1% of world trade (Gabon's sawnwood after its 2010
  log-export ban) counts.
Shares, not values, carry both tests so that price inflation and world growth do not make
everything a boom.

Outputs: backtest_family_exports, backtest_outcomes (Parquet), and
reports/backtest_booms_pilot.csv (first boom year per country x family x role).
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf.config import REPO_ROOT, SEEDS_DIR, paths, settings

log = logging.getLogger(__name__)


CLASSIFICATIONS = {"hs92": "atlas_hist_hs92_6", "hs12": "atlas_hist_hs12_6"}


def load_families(seed: str = "backtest_families.csv") -> pl.DataFrame:
    """A family seed (seeds/<seed>). An HS code may appear in several families (a chain step's
    output is the next step's input), but only once within a family."""
    fam = pl.read_csv(SEEDS_DIR / seed, infer_schema=False)
    if fam.select("family", "classification", "hs_code").is_duplicated().any():
        raise ValueError(f"duplicate HS code within a family in {seed}")
    bad = fam.filter(~pl.col("hs_code").str.len_chars().is_in([2, 4, 6]))
    if bad.height:
        raise ValueError(f"HS codes must have 2, 4 or 6 digits: {bad['hs_code'].to_list()}")
    unknown = set(fam["classification"]) - set(CLASSIFICATIONS)
    if unknown:
        raise ValueError(f"unknown classification(s) {sorted(unknown)} in {seed}")
    mixed = fam.group_by("family").agg(pl.col("classification").n_unique().alias("n")) \
               .filter(pl.col("n") > 1)
    if mixed.height:
        raise ValueError(f"families mixing classifications: {mixed['family'].to_list()}")
    return fam


def family_exports(cpy6: pl.LazyFrame, families: pl.DataFrame) -> pl.DataFrame:
    """Country x family x role x year exports, summed over the family's 6-digit codes.

    cpy6 has columns country_iso3_code, product_code, year, export_value, all in the families'
    one classification.

    A family code of 2 or 4 digits covers every 6-digit code under it. Within a family, each
    6-digit code may belong to one family code only (checked), so nothing is counted twice; it
    may belong to several families.
    """
    codes = cpy6.select(pl.col("product_code").alias("hs6")).unique().collect()
    pairs = codes.join(families.select("family", "role", "hs_code"), how="cross").filter(
        pl.col("hs6").str.starts_with(pl.col("hs_code")))
    dup = pairs.filter(pl.struct("hs6", "family").is_duplicated())
    if dup.height:
        raise ValueError(f"6-digit codes in more than one family code: {dup.head(5).to_dicts()}")
    mapping = pairs.select("hs6", "family", "role")
    sums = (cpy6.join(mapping.lazy(), left_on="product_code", right_on="hs6")
                .group_by("country_iso3_code", "family", "role", "year")
                .agg(pl.col("export_value").sum().alias("export_value"))
                .rename({"country_iso3_code": "iso3"})
                .collect())
    # Complete grid: a country with no exports of a family in a year exports 0 (booms that
    # start from nothing must stay in the base).
    countries = cpy6.select(pl.col("country_iso3_code").alias("iso3"), "year").unique().collect()
    grid = countries.join(mapping.select("family", "role").unique(), how="cross")
    return (grid.join(sums, on=["iso3", "family", "role", "year"], how="left")
                .with_columns(pl.col("export_value").fill_null(0))
                .with_columns((pl.col("export_value") / pl.col("export_value").sum()
                               .over("family", "role", "year")).alias("world_share"))
                .sort("iso3", "family", "role", "year"))


def outcomes(series: pl.DataFrame, horizons: list[int], boom: dict) -> pl.DataFrame:
    """Per iso3 x family x role x base year: values and shares at t and t+h, boom flags."""
    keys = ["iso3", "family", "role"]
    base = series.select(*keys, "year", pl.col("export_value").alias("value_t"),
                         pl.col("world_share").alias("share_t"))
    out = base
    for h in horizons:
        later = series.select(*keys, (pl.col("year") - h).alias("year"),
                              pl.col("export_value").alias(f"value_t{h}"),
                              pl.col("world_share").alias(f"share_t{h}"))
        out = out.join(later, on=[*keys, "year"], how="left")
        out = out.with_columns(
            pl.when(pl.col(f"share_t{h}").is_null()).then(None).otherwise(
                (pl.col(f"share_t{h}") >= boom["share_min"])
                & (pl.col(f"share_t{h}") >= boom["share_multiple"]
                   * pl.max_horizontal(pl.col("share_t").fill_null(0.0), pl.lit(boom["share_floor"])))
                & (pl.col(f"value_t{h}") >= boom["value_min_usd"])
            ).alias(f"boom_t{h}"))
        g = boom["growth"]
        out = out.with_columns(
            pl.when(pl.col(f"share_t{h}").is_null()).then(None).otherwise(
                (pl.col(f"share_t{h}") >= g["share_multiple"]
                   * pl.max_horizontal(pl.col("share_t").fill_null(0.0), pl.lit(g["share_floor"])))
                & (pl.col(f"value_t{h}") >= g["value_min_usd"])
            ).alias(f"grow_t{h}"))
    return out.rename({"year": "base_year"}).sort(*keys, "base_year")


def first_booms(out: pl.DataFrame, h: int, flag: str = "boom") -> pl.DataFrame:
    """First base year from which a boom (flag boom or grow) at horizon h followed, per
    country x family x role."""
    return (out.filter(pl.col(f"{flag}_t{h}"))
               .group_by("iso3", "family", "role")
               .agg(pl.col("base_year").min().alias("first_base_year"),
                    pl.col("share_t").sort_by("base_year").first().alias("share_at_base"),
                    pl.col(f"share_t{h}").sort_by("base_year").first().alias(f"share_after_{h}y"),
                    pl.col(f"value_t{h}").sort_by("base_year").first().alias(f"value_after_{h}y"))
               .sort("family", "role", "first_base_year", "iso3"))


def seed_exports(families: pl.DataFrame, parquet_dir: Path) -> pl.DataFrame:
    """family_exports for a seed, each family from its own classification's 6-digit file."""
    parts = []
    for cls, sub in families.group_by("classification", maintain_order=True):
        cpy6 = pl.scan_parquet(parquet_dir / CLASSIFICATIONS[cls[0]] / "data.parquet").select(
            "country_iso3_code", pl.col(f"product_{cls[0]}_code").alias("product_code"),
            "year", "export_value")
        parts.append(family_exports(cpy6, sub))
    return pl.concat(parts)


def run() -> dict[str, Path]:
    cfg = settings()["backtest"]
    p = paths()
    series = seed_exports(load_families(), p.parquet)
    out = outcomes(series, [int(h) for h in cfg["horizons"]], cfg["boom"])
    h = int(cfg["boom"]["horizon_years"])
    booms = pl.concat([first_booms(out, h, f).with_columns(definition=pl.lit(name))
                       for f, name in (("boom", "big"), ("grow", "growth"))])

    written = {}
    for table, df in (("backtest_family_exports", series), ("backtest_outcomes", out)):
        dest = p.parquet / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        written[table] = dest
    report = REPO_ROOT / "reports" / "backtest_booms_pilot.csv"
    report.parent.mkdir(exist_ok=True)
    booms.with_columns(pl.col("^share_.*$").round(4),
                       ((pl.col(f"value_after_{h}y") / 1e6).round(1)).alias(f"musd_after_{h}y"))\
         .drop(f"value_after_{h}y").write_csv(report)
    written["backtest_booms_pilot"] = report
    log.info("backtest outcomes: %d country-family-role series, %d rows, %d big and %d growth "
             "booms at +%dy", series.select("iso3", "family", "role").unique().height, out.height,
             (booms["definition"] == "big").sum(), (booms["definition"] == "growth").sum(), h)
    return written
