import polars as pl

from esf.dims.geography import african_seed, build, validate


def _inputs():
    seed = african_seed()
    m49 = pl.DataFrame({
        "m49_code": list(range(1, seed.height + 1)) + [840],
        "iso3": seed["iso3"].to_list() + ["USA"],
        "iso2": ["XX"] * (seed.height + 1),
        "name": seed["short_name"].to_list() + ["United States"],
        "region_name": ["Africa"] * seed.height + ["Americas"],
        "subregion_name": ["Sub-Saharan Africa"] * seed.height + ["Northern America"],
        "intermediate_region_name": ["Western Africa"] * seed.height + [None],
        "is_ldc": [False] * (seed.height + 1),
        "is_lldc": [False] * (seed.height + 1),
        "is_sids": [False] * (seed.height + 1),
    })
    comtrade = pl.DataFrame({
        "comtrade_code": list(range(1, seed.height + 1)) + [842, 841],
        "iso3": seed["iso3"].to_list() + ["USA", "USA"],
        "comtrade_name": ["x"] * (seed.height + 2),
        "is_group": [False] * (seed.height + 2),
        "is_current": [True] * (seed.height + 1) + [False],
    })
    fao = pl.DataFrame({
        "fao_area_code": list(range(1001, 1001 + seed.height)) + [231, 5100],
        "m49_code": list(range(1, seed.height + 1)) + [840, 2],
        "fao_area_name": ["x"] * (seed.height + 2),
    }, schema_overrides={"fao_area_code": pl.Int32, "m49_code": pl.Int32})
    return m49, comtrade, fao


def test_build_resolves_all_codes():
    dim = build(*_inputs())
    assert validate(dim) == []
    usa = dim.filter(pl.col("iso3") == "USA").row(0, named=True)
    # Comtrade code differs from M49 for the USA; the current (non-expired) one wins.
    assert (usa["m49_code"], usa["comtrade_code"], usa["fao_area_code"]) == (840, 842, 231)
    assert not usa["is_africa_in_scope"]
    assert dim.filter("is_africa_in_scope").height == 54
    assert dim["analysis_region"].null_count() == 0


def test_validate_reports_missing_country():
    m49, comtrade, fao = _inputs()
    dim = build(m49.filter(pl.col("iso3") != "NGA"), comtrade, fao)
    assert any("NGA" in p for p in validate(dim))
