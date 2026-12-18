import polars as pl
import pytest

from esf.backtest import screens as S

CFG = {"feedstock_share_min": 0.01, "nascent_min": 0.0005, "peer_share_min": 0.05,
       "share_min": 0.01}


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
                        "base_year": 2000, "boom_t10": [True, True, False]})
    cal = S.calibration(sc, out, CFG, hubs=["VNM"])
    feed = cal.filter((pl.col("screen") == "feedstock") & (pl.col("value") == "True")).row(
        0, named=True)
    # GHA is already big (excluded), VNM is a hub (excluded): only CIV remains
    assert feed["n_country_years"] == 1 and feed["boom_rate"] == 1.0 and feed["lift"] == 1.0


def test_attempt_screens_use_year_before_start():
    sc = S.screen_table(_fam(), {"CIV": "Africa", "GHA": "Africa"}, CFG)
    att = pl.DataFrame({"attempt_id": ["a"], "family": ["nuts"], "country_iso3": ["CIV"],
                        "company": ["X"], "start_year": [2001], "stage_reached": ["built"],
                        "ended": ["closed"], "source_types": ["search_case_study"]})
    out = pl.DataFrame({"iso3": ["CIV"], "family": "nuts", "role": "upgraded",
                        "base_year": [2000], "boom_t10": [False]})
    r = S.attempt_screens(att, sc, out).row(0, named=True)
    assert r["screen_year"] == 2000 and r["n_screens"] == 3 and r["boom_t10"] is False
