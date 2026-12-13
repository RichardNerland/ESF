"""dim_geography: ISO-3 <-> UN M49 <-> Comtrade reporter code <-> FAO area code.

Sources:
- UN M49 overview page (true M49, ISO-3, region, LDC/LLDC/SIDS flags)
- Comtrade Reporters.json (Comtrade codes differ from M49 for a few countries, e.g. USA 842,
  France 251, India 699, Switzerland 757, Norway 579)
- FAOSTAT AreaCodes.csv (FAO area code -> M49)
- seeds/african_countries.csv (the 54 in-scope African states)
"""

from __future__ import annotations

import polars as pl

from esf.config import SEEDS_DIR


def african_seed() -> pl.DataFrame:
    return pl.read_csv(SEEDS_DIR / "african_countries.csv").rename({"name": "short_name"})


def build(m49: pl.DataFrame, comtrade: pl.DataFrame, fao_areas: pl.DataFrame) -> pl.DataFrame:
    africa = african_seed()

    ct = (
        comtrade.filter(~pl.col("is_group") & pl.col("is_current") & pl.col("iso3").is_not_null())
        .sort("comtrade_code")
        .unique("iso3", keep="first")
        .select("iso3", "comtrade_code", "comtrade_name")
    )
    # FAO sometimes has several area codes per M49 (e.g. China aggregates). Keep the
    # lowest area code, which is the country-level one for every in-scope African state.
    fao = (
        fao_areas.filter(pl.col("m49_code").is_not_null())
        .sort("fao_area_code")
        .unique("m49_code", keep="first")
    )

    dim = (
        m49.filter(pl.col("iso3").is_not_null())
        .join(ct, on="iso3", how="left")
        .join(fao, on="m49_code", how="left")
        .join(africa.with_columns(pl.lit(True).alias("is_africa_in_scope")), on="iso3",
              how="left")
        .with_columns(
            pl.col("is_africa_in_scope").fill_null(False),
            pl.coalesce("short_name", "name").alias("short_name"),
            # Western/Eastern/Middle/Southern Africa for SSA, "Northern Africa" otherwise.
            # Used to group slippage priors by region in later phases.
            pl.coalesce("intermediate_region_name", "subregion_name").alias("analysis_region"),
        )
        .select(
            "iso3", "iso2", "m49_code", "comtrade_code", "fao_area_code", "name", "short_name",
            "region_name", "subregion_name", "intermediate_region_name", "analysis_region",
            "is_africa_in_scope", "is_ldc", "is_lldc", "is_sids",
        )
        .sort("iso3")
    )
    return dim


def validate(dim: pl.DataFrame) -> list[str]:
    """Return human-readable problems; empty list means the dimension is usable."""
    problems: list[str] = []
    africa = dim.filter("is_africa_in_scope")
    expected = african_seed().height
    if africa.height != expected:
        missing = set(african_seed()["iso3"]) - set(africa["iso3"])
        problems.append(f"{africa.height}/{expected} African countries resolved; missing {missing}")
    for col in ("comtrade_code", "fao_area_code"):
        missing = africa.filter(pl.col(col).is_null())["iso3"].to_list()
        if missing:
            problems.append(f"African countries without {col}: {missing}")
    dupes = dim.group_by("iso3").len().filter(pl.col("len") > 1)
    if dupes.height:
        problems.append(f"duplicate iso3 rows: {dupes['iso3'].to_list()}")
    return problems
