import polars as pl
import pytest

from esf.backtest import screens as S

CFG = {"feedstock_share_min": 0.01, "nascent_min": 0.0005, "peer_share_min": 0.05,
       "share_min": 0.01, "related_pct_min": 0.75}


def _fam():
    rows = []
    for iso3, raw, tgt in [("CIV", 0.2, 0.002), ("GHA", 0.0, 0.06), ("VNM", 0.0, 0.0)]:
        rows.append({"iso3": iso3, "year": 2000, "family": "nuts", "role": "raw",
                     "world_share": raw})
        rows.append({"iso3": iso3, "year": 2000, "family": "nuts", "role": "upgraded",
                     "world_share": tgt})
    return pl.DataFrame(rows)


def test_screen_flags_and_peers_exclude_self():
    sc = S.screen_table(_fam(), {"CIV": "Africa", "GHA": "Africa", "VNM": "Asia"}, CFG)
    civ = sc.filter(pl.col("iso3") == "CIV").row(0, named=True)
    assert civ["feedstock"] and civ["nascent"] and civ["peers"] and civ["n_screens"] == 3
    assert civ["peer_share"] == pytest.approx(0.06)
    gha = sc.filter(pl.col("iso3") == "GHA").row(0, named=True)
    assert not gha["nascent"] and not gha["peers"]           # already big; peer CIV is small
    vnm = sc.filter(pl.col("iso3") == "VNM").row(0, named=True)
    assert vnm["n_screens"] == 0 and vnm["region"] == "Asia"


def test_calibration_excludes_big_and_hubs():
    sc = S.screen_table(_fam(), {"CIV": "Africa", "GHA": "Africa", "VNM": "Asia"}, CFG)
    out = pl.DataFrame({"iso3": ["CIV", "GHA", "VNM"], "family": "nuts", "role": "upgraded",
                        "base_year": 2000, "boom_t10": [True, True, False],
                        "grow_t10": [False, True, False]})
    cal = S.calibration(sc, out, CFG, hubs=["VNM"], horizons=[10])
    feed = cal.filter((pl.col("screen") == "feedstock") & (pl.col("value") == "True"))
    big = feed.filter(pl.col("definition") == "big").row(0, named=True)
    # GHA is already big (excluded), VNM is a hub (excluded): only CIV remains
    assert big["n_country_years"] == 1 and big["boom_rate"] == 1.0 and big["lift"] == 1.0
    growth = feed.filter(pl.col("definition") == "growth").row(0, named=True)
    assert growth["horizon"] == 10 and growth["n_booms"] == 0 and growth["lift"] is None


def test_attempt_screens_use_year_before_start():
    sc = S.screen_table(_fam(), {"CIV": "Africa", "GHA": "Africa"}, CFG)
    att = pl.DataFrame({"attempt_id": ["a"], "family": ["nuts"], "country_iso3": ["CIV"],
                        "company": ["X"], "start_year": [2001], "stage_reached": ["built"],
                        "ended": ["closed"], "source_types": ["search_case_study"]})
    out = pl.DataFrame({"iso3": ["CIV"], "family": "nuts", "role": "upgraded",
                        "base_year": [2000], "boom_t10": [False], "grow_t10": [True]})
    r = S.attempt_screens(att, sc, out).row(0, named=True)
    assert r["screen_year"] == 2000 and r["n_screens"] == 3 and r["boom_t10"] is False
    assert r["grow_t10"] is True


def test_relatedness_ranks_countries_on_the_target_codes():
    fams = pl.DataFrame({"family": ["fruit", "fruit"], "classification": ["hs92", "hs92"],
                         "hs_code": ["080450", "081340"], "role": ["raw", "upgraded"]})
    h4 = pl.DataFrame({"country_iso3_code": ["MDG", "VNM", "TZA", "MDG"],
                       "product_hs92_code": ["0813", "0813", "0813", "0804"],
                       "year": [2020] * 4, "distance": [0.8, 0.6, 0.9, 0.1]}).lazy()
    r = S.relatedness(h4, fams)
    assert set(r["role"]) == {"upgraded"}                      # raw codes do not count
    pct = dict(zip(r["iso3"], r["related_pct"]))
    assert pct["VNM"] == 1.0 and pct["TZA"] == pytest.approx(1 / 3)
    assert dict(zip(r["iso3"], r["relatedness"]))["MDG"] == pytest.approx(0.2)
    sc = S.screen_table(_fam(), {"CIV": "Africa", "GHA": "Africa", "VNM": "Asia"}, CFG,
                        pl.DataFrame({"iso3": ["CIV"], "year": [2000], "family": ["nuts"],
                                      "role": ["upgraded"], "relatedness": [0.3],
                                      "related_pct": [0.8]}))
    flags = dict(zip(sc["iso3"], sc["related"]))
    assert flags == {"CIV": True, "GHA": False, "VNM": False}


def test_reverse_calibration_processed_first():
    fam = pl.DataFrame({
        "iso3": ["A", "A", "B", "B"], "year": [2000] * 4, "family": ["fruit"] * 4,
        "role": ["raw", "upgraded"] * 2, "world_share": [0.001, 0.002, 0.001, 0.0]})
    out = pl.DataFrame({"iso3": ["A", "B"], "family": "fruit", "role": "raw",
                        "base_year": 2000, "boom_t10": [True, False], "grow_t10": [True, False]})
    rev = S.reverse_calibration(fam, out, CFG, hubs=[])
    big = {r["value"]: r for r in rev.filter(pl.col("definition") == "big").iter_rows(named=True)}
    assert big["True"]["boom_rate"] == 1.0 and big["False"]["boom_rate"] == 0.0
    assert big["True"]["lift"] == 2.0
