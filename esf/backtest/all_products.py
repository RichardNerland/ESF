"""The backtest on every product (PRD section 9.5): run the outcomes and screens and write tables.

Same boom definitions and screens throughout (config `backtest`), in two layers:

Layer 1, every HS92 heading. Each 4-digit heading (Atlas `atlas_hist_hs92_4`, 1995+; the
unassigned codes 9999 and XXXX left out) is its own target, with no raw input, so the feedstock
screen does not apply. For every country x heading x base year: nascent, peers and related
screens, big and growth boom outcomes, and their calibration pooled over all headings, by WCO HS
section (21 sections by chapter) and by heading. Also the nascent x related table (neither /
related only / nascent only / both): does relatedness add anything beyond already exporting a
little?

Layer 2, raw -> processed chains (seeds/backtest_chains.csv): the agri-food chains in
chapters 01-24 (not flowers 06, beverages 22, or 05, 13 and 14) plus leather, cotton, apparel, wood,
paper, metals, petroleum and rubber. Roles are assigned by HS
heading with a rationale in the seed's note column, not from the official HS-BEC correlation.
For each chain: the calibration (including the feedstock screen), the boom rate for each exact
combination of screens, and the reverse test (processed first -> later raw boom).

Re-export hubs are excluded from calibration but stay in world-share denominators. Base years
overlap, so `n` overstates the independent evidence.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf.backtest import screens as S
from esf.backtest.outcomes import (
    family_exports,
    first_booms,
    load_families,
    outcomes,
    seed_exports,
)
from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

# WCO Harmonized System sections: (first chapter, last chapter, label). Chapter 77 is reserved.
HS_SECTIONS = [
    (1, 5, "I Live animals and animal products"),
    (6, 14, "II Vegetable products"),
    (15, 15, "III Fats and oils"),
    (16, 24, "IV Prepared foodstuffs beverages tobacco"),
    (25, 27, "V Mineral products"),
    (28, 38, "VI Chemicals"),
    (39, 40, "VII Plastics and rubber"),
    (41, 43, "VIII Hides leather and furskins"),
    (44, 46, "IX Wood and articles of wood"),
    (47, 49, "X Pulp and paper"),
    (50, 63, "XI Textiles and apparel"),
    (64, 67, "XII Footwear and headgear"),
    (68, 70, "XIII Stone ceramics and glass"),
    (71, 71, "XIV Precious stones and metals"),
    (72, 83, "XV Base metals"),
    (84, 85, "XVI Machinery and electrical"),
    (86, 89, "XVII Vehicles aircraft ships"),
    (90, 92, "XVIII Instruments clocks musical"),
    (93, 93, "XIX Arms and ammunition"),
    (94, 96, "XX Miscellaneous manufactures"),
    (97, 97, "XXI Works of art"),
]
SECTION_OF_CHAPTER = {f"{c:02d}": label for lo, hi, label in HS_SECTIONS
                      for c in range(lo, hi + 1)}
ALL = "All products"
SECTION_ORDER = pl.Enum([ALL] + [label for _, _, label in HS_SECTIONS])

# Reader's name for each chain in seeds/backtest_chains.csv, in the seed's order (by HS chapter).
CHAIN_LABELS = {
    "live_to_meat": "Live animals → meat",
    "meat_to_prepared": "Meat → prepared meat",
    "fish": "Fish → fillets, preserved fish",
    "shrimp": "Shrimp → prepared shrimp",
    "salmon": "Salmon → smoked, prepared salmon",
    "dairy": "Milk → dairy products",
    "vegetables": "Vegetables → frozen, dried, preserved",
    "pulses": "Pulses → flour, prepared beans",
    "fruit": "Fruit → frozen, dried, preserved, juice",
    "nuts": "Nuts → prepared nuts",
    "coffee": "Coffee → roasted, extracts",
    "tea": "Tea → extracts",
    "cereals": "Cereals → flour, malt, pasta, bakery",
    "rice": "Paddy → milled rice",
    "oilseeds": "Oilseeds → oils, oilcake",
    "sugar": "Sugar → syrups, confectionery",
    "cocoa": "Cocoa → paste, butter, chocolate",
    "tobacco": "Tobacco leaf → cigarettes, other tobacco",
    "hides_to_leather": "Hides → leather",
    "leather_to_goods": "Leather → footwear, bags",
    "cotton_to_textiles": "Cotton → yarn, fabric",
    "textiles_to_apparel": "Cotton yarn, fabric → apparel",
    "wood": "Logs → sawnwood, panels, furniture",
    "pulp_to_paper": "Pulp → paper",
    "iron": "Iron ore → iron, steel",
    "aluminium": "Bauxite → aluminium",
    "copper": "Copper ore → copper metal",
    "petroleum": "Crude → refined petroleum",
    "rubber": "Natural rubber → tyres, gloves",
}


def section(code: pl.Expr) -> pl.Expr:
    """HS code (2+ digits) -> its HS section label; unknown chapters raise."""
    return code.str.slice(0, 2).replace_strict(SECTION_OF_CHAPTER)


def share_band_rates(df: pl.DataFrame, by: list[str], flag: str, cfg: dict) -> pl.DataFrame:
    """df from screens.eligible(): boom rate (flag) by starting world-share band x related, per
    group `by`. The nascent band is split at 0.2%. Separates relatedness from size: within one
    band, does being related still help?"""
    share = pl.col("target_share")
    band = (pl.when(share == 0).then(pl.lit("a 0"))
              .when(share < cfg["nascent_min"]).then(pl.lit("b under 0.05%"))
              .when(share < 0.002).then(pl.lit("c 0.05-0.2%"))
              .when(share < cfg["share_min"]).then(pl.lit("d 0.2-1%")))
    return (df.filter(pl.col(flag).is_not_null())
              .group_by(*by, band.alias("share_band"), "related")
              .agg(pl.len().cast(pl.Int64).alias("n_country_years"),
                   pl.col(flag).sum().cast(pl.Int64).alias("n_booms"),
                   pl.col(flag).mean().alias("boom_rate"))
              .sort(*by, "share_band", "related"))


def heading_families(codes: list[str]) -> pl.DataFrame:
    """Every 4-digit heading as its own one-code family (role upgraded = the target)."""
    keep = sorted(c for c in codes if len(c) == 4 and c.isdigit() and c[:2] in SECTION_OF_CHAPTER)
    return pl.DataFrame({"family": keep, "classification": "hs92", "hs_code": keep,
                         "role": "upgraded"})


def _write(df: pl.DataFrame, table: str, pq: Path) -> Path:
    dest = pq / table / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    return dest


def _report(df: pl.DataFrame, name: str) -> Path:
    dest = REPO_ROOT / "reports" / name
    dest.parent.mkdir(exist_ok=True)
    floats = [c for c, t in df.schema.items() if t == pl.Float64]
    df.with_columns(pl.col(floats).round(4)).write_csv(dest)
    return dest


def _setup() -> tuple[Path, dict, list[str], list[int], dict[str, str]]:
    pq = paths().parquet
    bt = settings()["backtest"]
    cfg = {**bt["boom"], **bt["screens"]}
    geo = pl.read_parquet(pq / "dim_geography" / "*.parquet")
    return (pq, cfg, bt["re_export_hubs"], [int(h) for h in bt["horizons"]],
            dict(geo.select("iso3", "region_name").iter_rows()))


def _h4(pq: Path) -> pl.LazyFrame:
    return pl.scan_parquet(pq / "atlas_hist_hs92_4" / "data.parquet").select(
        "country_iso3_code", "product_hs92_code", "year", "export_value", "distance")


def run_headings() -> dict[str, Path]:
    """Layer 1: every HS92 heading as a target."""
    pq, cfg, hubs, horizons, region_of = _setup()
    h4 = _h4(pq)
    fams = heading_families(h4.select("product_hs92_code").unique().collect()
                            ["product_hs92_code"].to_list())
    cpy = h4.select("country_iso3_code", pl.col("product_hs92_code").alias("product_code"),
                    "year", "export_value")
    series = family_exports(cpy, fams)
    out = outcomes(series, horizons, cfg)
    screens = S.screen_table(series, region_of, cfg, S.relatedness(h4, fams))
    del series
    screens = screens.with_columns(section(pl.col("family")).alias("section"))
    flags = [f"{p}_t{h}" for p in S.DEFINITIONS.values() for h in horizons]
    df = S.eligible(screens, out, cfg, hubs, flags)
    del screens

    pooled = df.with_columns(section=pl.lit(ALL))
    by_section, by_heading, nr, bands = [], [], [], []
    for definition, prefix in S.DEFINITIONS.items():
        for h in horizons:
            flag = f"{prefix}_t{h}"
            tag = {"definition": pl.lit(definition), "horizon": pl.lit(h)}
            for d in (pooled, df):
                by_section.append(S.rates_by(d, ["section"], flag).with_columns(**tag))
                nr.append(S.nascent_related_rates(d, ["section"], flag).with_columns(**tag))
                bands.append(share_band_rates(d, ["section"], flag, cfg).with_columns(**tag))
            by_heading.append(S.rates_by(df, ["section", "family"], flag).with_columns(**tag))
    del pooled
    order = ["definition", "horizon", "section"]

    def tidy(parts: list[pl.DataFrame], sort_by: list[str]) -> pl.DataFrame:
        return (pl.concat(parts).with_columns(pl.col("section").cast(SECTION_ORDER))
                  .select(*order, pl.exclude(order)).sort(*order, *sort_by))

    sec = tidy(by_section, ["screen", "value"]).filter(
        pl.col("screen") != "feedstock")                     # no raw input at heading level
    head = (tidy(by_heading, ["family", "screen", "value"]).rename({"family": "hs4"})
              .filter(pl.col("screen") != "feedstock"))
    nrt = tidy(nr, ["combo"])
    bnd = tidy(bands, ["share_band", "related"])
    written = {
        "backtest_heading_outcomes": _write(out, "backtest_heading_outcomes", pq),
        "backtest_heading_calibration": _write(head, "backtest_heading_calibration", pq),
        "backtest_section_calibration": _write(sec, "backtest_section_calibration", pq),
        "by_section": _report(sec, "backtest_all_products_by_section.csv"),
        "nascent_related": _report(nrt, "backtest_all_products_nascent_related.csv"),
        "share_bands": _report(bnd, "backtest_all_products_share_bands.csv"),
        # per heading: the base rate and the 'passed' cells only, growth and big at +10y
        "by_heading": _report(
            head.filter((pl.col("horizon") == 10) & (pl.col("value") == "True"))
                .drop("value", "share_of_all_booms"),
            "backtest_all_products_by_heading.csv"),
    }
    log.info("all products: %d headings, %d eligible country-years", fams.height, df.height)
    return written


def run_chains() -> dict[str, Path]:
    """Layer 2: raw -> processed chains from seeds/backtest_chains.csv."""
    pq, cfg, hubs, horizons, region_of = _setup()
    families = load_families()
    series = seed_exports(families, pq)
    out = outcomes(series, horizons, cfg)
    screens = S.screen_table(series, region_of, cfg, S.relatedness(_h4(pq), families))
    calib = S.calibration(screens, out, cfg, hubs, horizons)
    df = S.eligible(screens, out, cfg, hubs, [f"{p}_t{h}" for p in S.DEFINITIONS.values()
                                              for h in horizons])
    nr = pl.concat([S.nascent_related_rates(df, ["family", "role"], f"{p}_t{h}")
                    .with_columns(definition=pl.lit(d), horizon=pl.lit(h))
                    for d, p in S.DEFINITIONS.items() for h in horizons])
    nr = nr.select("definition", "horizon", pl.exclude("definition", "horizon"))
    rev = pl.concat([S.reverse_calibration(series, out, cfg, hubs, h) for h in horizons])
    h = int(cfg["horizon_years"])
    booms = pl.concat([first_booms(out, h, f).with_columns(definition=pl.lit(d))
                       for d, f in S.DEFINITIONS.items()]).filter(~pl.col("iso3").is_in(hubs))
    booms = (booms.with_columns((pl.col(f"value_after_{h}y") / 1e6).round(1)
                                .alias(f"musd_after_{h}y")).drop(f"value_after_{h}y")
                  .select("definition", pl.exclude("definition"))
                  .sort("definition", "family", "role", "first_base_year", "iso3"))
    written = {}
    attempts_path = pq / "backtest_attempts" / "data.parquet"
    if attempts_path.exists():
        written["backtest_attempt_screens"] = _write(
            S.attempt_screens(pl.read_parquet(attempts_path), screens, out),
            "backtest_attempt_screens", pq)
    log.info("chains: %d families, %d calibration rows", families["family"].n_unique(),
             calib.height)
    return {
        **written,
        "backtest_chain_exports": _write(series, "backtest_chain_exports", pq),
        "backtest_chain_outcomes": _write(out, "backtest_chain_outcomes", pq),
        "backtest_chain_screens": _write(screens, "backtest_chain_screens", pq),
        "backtest_chain_calibration": _write(calib, "backtest_chain_calibration", pq),
        "backtest_chain_combos": _write(S.combination_rates(screens, out, cfg, hubs, h),
                                        "backtest_chain_combos", pq),
        "chains_booms": _report(booms, "backtest_chains_booms.csv"),
        "chains_calibration": _report(calib, "backtest_chains_calibration.csv"),
        "chains_nascent_related": _report(nr, "backtest_chains_nascent_related.csv"),
        "chains_reverse": _report(rev, "backtest_chains_reverse.csv"),
    }


def run() -> dict[str, Path]:
    return {**run_headings(), **run_chains()}
