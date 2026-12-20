"""Point-in-time screens and their calibration (PRD sections 9.2 and 9.5), v0.

For every country x family x year t, screens use only trade data for year t (HS92, 1995+):
- feedstock: the country's world share of the family's raw role >= feedstock_share_min;
- nascent:   its world share of the target role is in [nascent_min, boom share_min), i.e.
             it already exports some, but is not yet big;
- peers:     other countries in its region together hold >= peer_share_min of the target role.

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

from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

SCREENS = ["feedstock", "nascent", "peers"]
TARGET_ROLES = ["upgraded", "raw_or_upgraded"]


def screen_table(fam: pl.DataFrame, region_of: dict[str, str], cfg: dict) -> pl.DataFrame:
    """fam: iso3, year, family, role, world_share -> one row per iso3 x year x family x target
    role with the screen inputs and flags."""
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
    return out.with_columns(
        (pl.col("raw_share") >= cfg["feedstock_share_min"]).alias("feedstock"),
        pl.col("target_share").is_between(cfg["nascent_min"], cfg["share_min"],
                                          closed="left").alias("nascent"),
        (pl.col("peer_share") >= cfg["peer_share_min"]).alias("peers"),
    ).with_columns(pl.sum_horizontal(SCREENS).alias("n_screens"))


DEFINITIONS = {"big": "boom", "growth": "grow"}


def calibration(screens: pl.DataFrame, outcomes: pl.DataFrame, cfg: dict,
                hubs: list[str], horizons: list[int]) -> pl.DataFrame:
    """Boom rate at t+h by screen, among eligible country-years, per definition and horizon."""
    flags = [f"{f}_t{h}" for f in DEFINITIONS.values() for h in horizons]
    df = (screens.join(outcomes.select("iso3", "family", "role",
                                       pl.col("base_year").alias("year"), *flags),
                       on=["iso3", "family", "role", "year"])
                 .filter((pl.col("target_share") < cfg["share_min"])
                         & ~pl.col("iso3").is_in(hubs)))
    rows = []
    for definition, prefix in DEFINITIONS.items():
        for h in horizons:
            flag = f"{prefix}_t{h}"
            known = df.filter(pl.col(flag).is_not_null())
            for (family, role), g in known.group_by("family", "role", maintain_order=True):
                key = {"definition": definition, "horizon": h, "family": family, "role": role}
                base, n_boom = g[flag].mean(), int(g[flag].sum())
                for screen in SCREENS:
                    for passed in (True, False):
                        sub = g.filter(pl.col(screen) == passed)
                        rows.append(_rate_row(key, screen, str(passed), sub[flag], base, n_boom))
                for k in range(len(SCREENS) + 1):
                    sub = g.filter(pl.col("n_screens") == k)
                    rows.append(_rate_row(key, "n_screens", str(k), sub[flag], base, n_boom))
    return pl.DataFrame(rows).sort("definition", "horizon", "family", "role", "screen", "value")


def _rate_row(key: dict, screen: str, value: str, flag: pl.Series, base: float,
              n_boom_all: int) -> dict:
    rate = flag.mean() if flag.len() else None
    return {**key, "screen": screen, "value": value,
            "n_country_years": flag.len(), "n_booms": int(flag.sum()),
            "share_of_all_booms": (flag.sum() / n_boom_all) if n_boom_all else None,
            "boom_rate": rate, "base_rate": base,
            "lift": (rate / base) if rate is not None and base else None}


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
    screens = screen_table(fam, region_of, cfg)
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
    log.info("screens: %d rows; calibration: %d rows", screens.height, calib.height)
    return out
