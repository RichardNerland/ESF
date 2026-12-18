import polars as pl
import pytest

from esf.backtest import outcomes

FAM = pl.DataFrame({"family": ["nuts", "nuts"], "role": ["raw", "upgraded"],
                    "hs92": ["0801", "200819"]})
BOOM = {"share_min": 0.01, "share_multiple": 3.0, "share_floor": 0.001, "value_min_usd": 25e6}


def _cpy(rows):
    return pl.DataFrame(rows, schema={"country_iso3_code": pl.Utf8, "product_hs92_code": pl.Utf8,
                                      "year": pl.Int64, "export_value": pl.Int64},
                        orient="row").lazy()


def test_family_exports_sums_codes_shares_and_fills_zero_years():
    cpy = _cpy([("VNM", "080130", 1995, 10), ("VNM", "080110", 1995, 5),
                ("IND", "080130", 1995, 85), ("IND", "080130", 2005, 50),
                ("VNM", "080130", 2005, 150), ("VNM", "200819", 2005, 7),
                ("CIV", "999999", 1995, 1)])
    s = outcomes.family_exports(cpy, FAM)
    raw95 = s.filter(pl.col("role") == "raw", pl.col("year") == 1995)
    assert dict(zip(raw95["iso3"], raw95["export_value"])) == {"CIV": 0, "IND": 85, "VNM": 15}
    assert raw95.filter(pl.col("iso3") == "VNM")["world_share"].item() == pytest.approx(0.15)
    # VNM has no upgraded exports in 1995: the row exists with 0
    up = s.filter(pl.col("iso3") == "VNM", pl.col("role") == "upgraded").sort("year")
    assert up["export_value"].to_list() == [0, 7]


def test_overlapping_family_codes_are_refused():
    fam = pl.DataFrame({"family": ["a", "a"], "role": ["raw", "raw"], "hs92": ["0801", "080130"]})
    with pytest.raises(ValueError, match="more than one family code"):
        outcomes.family_exports(_cpy([("VNM", "080130", 1995, 1)]), fam)


def _series(rows):
    return pl.DataFrame(rows, schema=["iso3", "family", "role", "year", "export_value",
                                      "world_share"], orient="row")


def test_boom_needs_share_level_growth_and_value():
    s = _series([
        ("VNM", "nuts", "raw", 1995, 27e6, 0.01), ("VNM", "nuts", "raw", 2005, 463e6, 0.20),
        ("IND", "nuts", "raw", 1995, 345e6, 0.30), ("IND", "nuts", "raw", 2005, 573e6, 0.25),
        ("TGO", "nuts", "raw", 1995, 0, 0.0), ("TGO", "nuts", "raw", 2005, 20e6, 0.012),
        ("GHA", "nuts", "raw", 1995, 0, 0.0), ("GHA", "nuts", "raw", 2005, 30e6, 0.015),
    ])
    out = outcomes.outcomes(s, [10], {**BOOM, "horizon_years": 10})
    b = dict(zip(out.filter(pl.col("base_year") == 1995)["iso3"],
                 out.filter(pl.col("base_year") == 1995)["boom_t10"]))
    assert b == {"VNM": True, "IND": False, "TGO": False, "GHA": True}
    # no t+10 observation -> unknown, not False
    assert out.filter(pl.col("base_year") == 2005)["boom_t10"].null_count() == 4
    first = outcomes.first_booms(out, 10)
    assert set(first["iso3"]) == {"VNM", "GHA"}


def test_seed_families_are_valid():
    fam = outcomes.load_families()
    assert {"nuts", "fruit", "wood"} <= set(fam["family"])
