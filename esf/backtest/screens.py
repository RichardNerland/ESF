"""Point-in-time screens and their calibration (PRD sections 9.2 and 9.5), v0.

For every country x family x year t, screens use only trade data for year t (HS92, 1995+):
- feedstock: the country's world share of the family's raw role >= feedstock_share_min;
- nascent:   its world share of the target role is in [nascent_min, boom share_min), i.e.
             it already exports some, but is not yet big;
- peers:     other countries in its region together hold >= peer_share_min of the target role.
- related:   the country is among the most related to the target products, by the Growth Lab's
             relatedness (1 - `distance` in the Atlas 4-digit file, averaged over the target
             role's 4-digit codes): in the top (1 - related_pct_min) of countries that year.
             This is the "what can a country make next" measure; HS12 cashew kernels use 0801.

Reverse test (`reverse_calibration`): does exporting the processed product predict a later
boom in the raw or fresh one? ("A country may export raisins but not grapes.") Among
country-years not yet big in the raw role, the raw-role boom rate with and without a nascent
processed export.

Calibration: among country-years not yet big in the target role (share < boom share_min) and
not re-export hubs, the boom rate at t+h (esf/backtest/outcomes.py) with and without each screen,
and by the number of screens passed, for each boom definition (big: boom_t{h}; growth:
grow_t{h}) and horizon. HS12 families (cashew) start in 2012, so they have t+10 outcomes only
for 2012-2014 and lean on the 5-year horizon. Overlapping base years are not independent, so `n` overstates
the effective sample; rates are descriptive, not tests.

Attempt-level: each attempt with a start year is scored on its screens at start_year - 1 and on
the industry outcome at (start_year - 1) + 10. That table is where "the a priori view said yes and
it failed" (and the reverse) becomes visible.
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl

from esf.backtest.outcomes import load_families
from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

SCREENS = ["feedstock", "nascent", "peers", "related"]
TARGET_ROLES = ["upgraded", "raw_or_upgraded"]


def relatedness(h4: pl.LazyFrame, families: pl.DataFrame) -> pl.DataFrame:
    """Atlas 4-digit rows (country_iso3_code, product_hs92_code, year, distance) and the family
    seed -> iso3, year, family, role, relatedness (1 - mean distance over the role's 4-digit
    codes) and related_pct (its percentile among countries that family-role-year, 1 = most).
    A 6-digit code counts as its heading (HS12 cashew 080132 -> 0801); a chapter code covers
    every heading in it."""
    tgt = families.filter(pl.col("role").is_in(TARGET_ROLES)).with_columns(
        pl.col("hs_code").str.slice(0, 4).alias("prefix"))
    codes = h4.select(pl.col("product_hs92_code").alias("hs4")).unique().collect()
    pairs = (codes.join(tgt.select("family", "role", "prefix").unique(), how="cross")
                  .filter(pl.col("hs4").str.starts_with(pl.col("prefix")))
                  .select("family", "role", "hs4").unique())
    return (h4.filter(pl.col("distance").is_not_null())
              .join(pairs.lazy(), left_on="product_hs92_code", right_on="hs4")
              .group_by(pl.col("country_iso3_code").alias("iso3"), "year", "family", "role")
              .agg((1 - pl.col("distance").mean()).alias("relatedness"))
              .with_columns(pl.col("relatedness").rank("average").over("year", "family", "role")
                            .truediv(pl.len().over("year", "family", "role"))
                            .alias("related_pct"))
              .collect())


def screen_table(fam: pl.DataFrame, region_of: dict[str, str], cfg: dict,
                 related: pl.DataFrame | None = None) -> pl.DataFrame:
    """fam: iso3, year, family, role, world_share -> one row per iso3 x year x family x target
    role with the screen inputs and flags. related: output of relatedness(); without it the
    related screen is False everywhere."""
    fam = fam.with_columns(pl.col("iso3").replace_strict(region_of, default="unknown")
                           .alias("region"))
    raw = (fam.filter(pl.col("role") == "raw")
              .select("iso3", "year", "family", pl.col("world_share").alias("raw_share")))
    tgt = fam.filter(pl.col("role").is_in(TARGET_ROLES)).with_columns(
        (pl.col("world_share").sum().over("region", "year", "family", "role")
         - pl.col("world_share")).alias("peer_share"))
    out = (tgt.join(raw, on=["iso3", "year", "family"], how="left")
              .with_columns(pl.col("raw_share").fill_null(0.0))
              .rename({"world_share": "target_share"})
              .select("iso3", "region", "year", "family", "role", "target_share", "raw_share",
                      "peer_share"))
    if related is None:
        related = pl.DataFrame(schema={"iso3": pl.Utf8, "year": pl.Int64, "family": pl.Utf8,
                                       "role": pl.Utf8, "relatedness": pl.Float64,
                                       "related_pct": pl.Float64})
    out = out.join(related.select("iso3", pl.col("year").cast(out["year"].dtype), "family",
                                  "role", "relatedness", "related_pct"),
                   on=["iso3", "year", "family", "role"], how="left")
    return out.with_columns(
        (pl.col("raw_share") >= cfg["feedstock_share_min"]).alias("feedstock"),
        pl.col("target_share").is_between(cfg["nascent_min"], cfg["share_min"],
                                          closed="left").alias("nascent"),
        (pl.col("peer_share") >= cfg["peer_share_min"]).alias("peers"),
        (pl.col("related_pct").fill_null(0.0) >= cfg["related_pct_min"]).alias("related"),
    ).with_columns(pl.sum_horizontal(SCREENS).alias("n_screens"))


DEFINITIONS = {"big": "boom", "growth": "grow"}


def eligible(screens: pl.DataFrame, outcomes: pl.DataFrame, cfg: dict, hubs: list[str],
             flags: list[str]) -> pl.DataFrame:
    """Screens joined to outcome flags, keeping country-years not yet big in the target role
    (share < share_min) and not re-export hubs."""
    return (screens.join(outcomes.select("iso3", "family", "role",
                                         pl.col("base_year").alias("year"), *flags),
                         on=["iso3", "family", "role", "year"])
                   .filter((pl.col("target_share") < cfg["share_min"])
                           & ~pl.col("iso3").is_in(hubs)))


def rates_by(df: pl.DataFrame, by: list[str], flag: str) -> pl.DataFrame:
    """Boom rate (flag) with and without each screen, and by number of screens passed, per
    group `by`, among rows with a known outcome. One row per group x screen x value, empty
    cells included (n_country_years 0, boom_rate null)."""
    known = df.filter(pl.col(flag).is_not_null())
    base = known.group_by(by).agg(pl.col(flag).mean().alias("base_rate"),
                                  pl.col(flag).sum().cast(pl.Int64).alias("n_boom_all"))
    counts = []
    for screen in [*SCREENS, "n_screens"]:
        value = (pl.col(screen).cast(pl.Utf8) if screen == "n_screens"
                 else pl.when(pl.col(screen)).then(pl.lit("True")).otherwise(pl.lit("False")))
        counts.append(known.group_by(*by, value.alias("value"))
                           .agg(pl.len().cast(pl.Int64).alias("n_country_years"),
                                pl.col(flag).sum().cast(pl.Int64).alias("n_booms"))
                           .with_columns(screen=pl.lit(screen)))
    cells = pl.DataFrame(
        [(s, v) for s in SCREENS for v in ("True", "False")]
        + [("n_screens", str(k)) for k in range(len(SCREENS) + 1)],
        schema=["screen", "value"], orient="row")
    n = pl.col("n_country_years")
    return (base.join(cells, how="cross")
                .join(pl.concat(counts, how="diagonal"), on=[*by, "screen", "value"], how="left")
                .with_columns(n.fill_null(0), pl.col("n_booms").fill_null(0))
                .with_columns(
                    pl.when(pl.col("n_boom_all") > 0)
                      .then(pl.col("n_booms") / pl.col("n_boom_all")).alias("share_of_all_booms"),
                    pl.when(n > 0).then(pl.col("n_booms") / n).alias("boom_rate"))
                .with_columns(pl.when(pl.col("base_rate") > 0)
                                .then(pl.col("boom_rate") / pl.col("base_rate")).alias("lift"))
                .select(*by, "screen", "value", "n_country_years", "n_booms",
                        "share_of_all_booms", "boom_rate", "base_rate", "lift"))


def calibration(screens: pl.DataFrame, outcomes: pl.DataFrame, cfg: dict,
                hubs: list[str], horizons: list[int],
                by: tuple[str, ...] = ("family", "role")) -> pl.DataFrame:
    """Boom rate at t+h by screen, among eligible country-years, per definition and horizon,
    per group `by` (columns of screens)."""
    flags = [f"{f}_t{h}" for f in DEFINITIONS.values() for h in horizons]
    df = eligible(screens, outcomes, cfg, hubs, flags)
    parts = [rates_by(df, list(by), f"{prefix}_t{h}")
             .with_columns(definition=pl.lit(definition), horizon=pl.lit(h))
             for definition, prefix in DEFINITIONS.items() for h in horizons]
    return (pl.concat(parts).select("definition", "horizon", *by, pl.exclude("definition",
                                                                              "horizon", *by))
              .sort("definition", "horizon", *by, "screen", "value"))


def nascent_related_rates(df: pl.DataFrame, by: list[str], flag: str) -> pl.DataFrame:
    """df from eligible(): boom rate (flag) for neither / related only / nascent only / both,
    per group `by`. Shows whether relatedness adds anything beyond already exporting a little."""
    combo = (pl.when(pl.col("nascent") & pl.col("related")).then(pl.lit("both"))
               .when(pl.col("nascent")).then(pl.lit("nascent only"))
               .when(pl.col("related")).then(pl.lit("related only"))
               .otherwise(pl.lit("neither")))
    return (df.filter(pl.col(flag).is_not_null())
              .group_by(*by, combo.alias("combo"))
              .agg(pl.len().cast(pl.Int64).alias("n_country_years"),
                   pl.col(flag).sum().cast(pl.Int64).alias("n_booms"),
                   pl.col(flag).mean().alias("boom_rate"))
              .sort(*by, "combo"))


def _rate_row(key: dict, screen: str, value: str, flag: pl.Series, base: float,
              n_boom_all: int) -> dict:
    rate = flag.mean() if flag.len() else None
    return {**key, "screen": screen, "value": value,
            "n_country_years": flag.len(), "n_booms": int(flag.sum()),
            "share_of_all_booms": (flag.sum() / n_boom_all) if n_boom_all else None,
            "boom_rate": rate, "base_rate": base,
            "lift": (rate / base) if rate is not None and base else None}


def combo_key(flags: dict[str, bool]) -> str:
    """{'feedstock': True, 'nascent': False, ...} -> 'feedstock' ('+'-joined, 'none' if empty)."""
    return "+".join(s for s in SCREENS if flags[s]) or "none"


def combination_rates(screens: pl.DataFrame, outcomes: pl.DataFrame, cfg: dict,
                      hubs: list[str], horizon: int = 10) -> pl.DataFrame:
    """Boom rate for each exact combination of screens passed, per family, role, definition."""
    flags = [f"{p}_t{horizon}" for p in DEFINITIONS.values()]
    df = (screens.join(outcomes.select("iso3", "family", "role",
                                       pl.col("base_year").alias("year"), *flags),
                       on=["iso3", "family", "role", "year"])
                 .filter((pl.col("target_share") < cfg["share_min"])
                         & ~pl.col("iso3").is_in(hubs))
                 .with_columns(pl.concat_str([pl.when(pl.col(s)).then(pl.lit(s))
                                              for s in SCREENS], separator="+",
                                             ignore_nulls=True).alias("combo"))
                 .with_columns(pl.when(pl.col("combo") == "").then(pl.lit("none"))
                               .otherwise(pl.col("combo")).alias("combo")))
    parts = []
    for definition, prefix in DEFINITIONS.items():
        flag = f"{prefix}_t{horizon}"
        parts.append(df.filter(pl.col(flag).is_not_null())
                       .group_by("family", "role", "combo")
                       .agg(pl.len().alias("n_country_years"),
                            pl.col(flag).sum().cast(pl.Int64).alias("n_booms"),
                            pl.col(flag).mean().alias("boom_rate"))
                       .with_columns(definition=pl.lit(definition), horizon=pl.lit(horizon)))
    return pl.concat(parts).sort("definition", "family", "role", "combo")


def reverse_calibration(fam: pl.DataFrame, outcomes: pl.DataFrame, cfg: dict,
                        hubs: list[str], horizon: int = 10) -> pl.DataFrame:
    """Does a nascent processed export predict a later boom in the raw (fresh) product?

    Rows: raw-role country-years not yet big in raw (share < share_min), not hubs, with a known
    outcome. Signal: the country's upgraded-role world share is >= nascent_min."""
    up = (fam.filter(pl.col("role") == "upgraded")
             .select("iso3", "year", "family", pl.col("world_share").alias("upgraded_share")))
    raw = (fam.filter(pl.col("role") == "raw")
              .select("iso3", "year", "family", pl.col("world_share").alias("raw_share")))
    flags = [f"{p}_t{horizon}" for p in DEFINITIONS.values()]
    o = outcomes.filter(pl.col("role") == "raw").select(
        "iso3", "family", pl.col("base_year").alias("year"), *flags)
    df = (raw.join(up, on=["iso3", "year", "family"]).join(o, on=["iso3", "family", "year"])
             .filter((pl.col("raw_share") < cfg["share_min"]) & ~pl.col("iso3").is_in(hubs))
             .with_columns((pl.col("upgraded_share") >= cfg["nascent_min"])
                           .alias("processed_first")))
    rows = []
    for definition, prefix in DEFINITIONS.items():
        flag = f"{prefix}_t{horizon}"
        known = df.filter(pl.col(flag).is_not_null())
        for (family,), g in known.group_by("family", maintain_order=True):
            key = {"definition": definition, "horizon": horizon, "family": family,
                   "role": "raw"}
            base, n_boom = g[flag].mean(), int(g[flag].sum())
            for passed in (True, False):
                sub = g.filter(pl.col("processed_first") == passed)[flag]
                rows.append(_rate_row(key, "processed_first", str(passed), sub, base, n_boom))
    return pl.DataFrame(rows).sort("definition", "family", "value")


def attempt_screens(attempts: pl.DataFrame, screens: pl.DataFrame,
                    outcomes: pl.DataFrame) -> pl.DataFrame:
    """Attempts x target role: screens at start_year - 1 and the industry outcome 10 years on."""
    a = (attempts.filter(pl.col("country_iso3").is_not_null() & pl.col("start_year").is_not_null())
                 .select("attempt_id", "family", pl.col("country_iso3").alias("iso3"), "company",
                         "start_year", "stage_reached", "ended", "source_types")
                 .with_columns((pl.col("start_year") - 1).cast(pl.Int64).alias("year")))
    o = outcomes.select("iso3", "family", "role", pl.col("base_year").alias("year"),
                        "boom_t10", "grow_t10")
    return (a.join(screens, on=["iso3", "family", "year"])
             .join(o, on=["iso3", "family", "role", "year"], how="left")
             .rename({"year": "screen_year"}))


def run() -> dict[str, Path]:
    pq = paths().parquet
    cfg = {**settings()["backtest"]["boom"], **settings()["backtest"]["screens"]}
    hubs = settings()["backtest"]["re_export_hubs"]
    geo = pl.read_parquet(pq / "dim_geography" / "*.parquet")
    region_of = dict(geo.select("iso3", "region_name").iter_rows())
    fam = pl.read_parquet(pq / "backtest_family_exports" / "*.parquet")
    outcomes = pl.read_parquet(pq / "backtest_outcomes" / "*.parquet")
    families = load_families()
    h4 = pl.scan_parquet(pq / "atlas_hist_hs92_4" / "data.parquet").select(
        "country_iso3_code", "product_hs92_code", "year", "distance")
    screens = screen_table(fam, region_of, cfg, relatedness(h4, families))
    horizons = [int(h) for h in settings()["backtest"]["horizons"]]
    calib = calibration(screens, outcomes, cfg, hubs, horizons)
    out = {}
    tables = [("backtest_screens", screens), ("backtest_calibration", calib)]
    attempts_path = pq / "backtest_attempts" / "data.parquet"
    if attempts_path.exists():
        tables.append(("backtest_attempt_screens",
                       attempt_screens(pl.read_parquet(attempts_path), screens, outcomes)))
    for table, df in tables:
        dest = pq / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    report = REPO_ROOT / "reports" / "backtest_calibration_pilot.csv"
    calib.with_columns(pl.col("share_of_all_booms", "boom_rate", "base_rate", "lift").round(4)
                       ).write_csv(report)
    out["calibration_report"] = report
    combos = combination_rates(screens, outcomes, cfg, hubs)
    dest = pq / "backtest_screen_combos" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    combos.write_parquet(dest)
    out["backtest_screen_combos"] = dest
    rev = reverse_calibration(fam, outcomes, cfg, hubs)
    rev_report = REPO_ROOT / "reports" / "backtest_reverse_pilot.csv"
    rev.with_columns(pl.col("share_of_all_booms", "boom_rate", "base_rate", "lift").round(4)
                     ).write_csv(rev_report)
    out["reverse_report"] = rev_report
    log.info("screens: %d rows; calibration: %d rows", screens.height, calib.height)
    return out
