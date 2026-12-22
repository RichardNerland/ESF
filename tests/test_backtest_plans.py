import polars as pl
import pytest

from esf.backtest import plans as P

CFG = {"feedstock_share_min": 0.01, "nascent_min": 0.0005, "share_min": 0.01,
       "peer_share_min": 0.05, "related_pct_min": 0.75}
PLAN = {"id": "p", "name": "P", "kind": "trade", "country": "MDG", "family": "fruit",
        "target_hs92": ["081340"], "raw_hs92": ["081090"]}


def _cpy():
    rows = [("MDG", "081340", 2023, 2), ("MDG", "081340", 2024, 6), ("VNM", "081340", 2024, 9994),
            ("VNM", "081340", 2023, 9998), ("MDG", "081090", 2024, 200),
            ("KEN", "081340", 2024, 600), ("THA", "081090", 2024, 9800)]
    return pl.DataFrame(rows, schema=["country_iso3_code", "product_hs92_code", "year",
                                      "export_value"], orient="row")


def _h4():
    return pl.DataFrame({"country_iso3_code": ["MDG", "VNM", "KEN", "THA"],
                         "product_hs92_code": ["0813"] * 4, "year": [2024] * 4,
                         "distance": [0.7, 0.6, 0.9, 0.8]})


def test_plan_screens_on_its_own_codes():
    s = P.plan_screens(PLAN, _cpy(), _h4(), {"MDG": "Africa", "KEN": "Africa", "VNM": "Asia",
                                             "THA": "Asia"}, CFG)
    assert s["year"] == 2024
    assert s["target_share"] == pytest.approx(6 / 10600) and s["raw_share"] == pytest.approx(0.02)
    assert s["peer_share"] == pytest.approx(600 / 10600)               # KEN, same region
    assert s["flags"] == {"feedstock": True, "nascent": True, "peers": True, "related": True}
    assert s["related_pct"] == 0.75 and s["n_screens"] == 4
    assert [r["export_value"] for r in s["target_series"]] == [2, 6]


def test_load_plans_validates(tmp_path):
    f = tmp_path / "plans.yaml"
    f.write_text("plans:\n  - {id: a, name: A, kind: trade, country: MDG, family: fruit,"
                 " target_hs92: ['0813'], raw_hs92: ['081090']}\n")
    with pytest.raises(ValueError, match="6 digits"):
        P.load_plans(f)
    f.write_text("plans:\n  - {id: a, name: A, kind: carbon, country: GHA, family: wood}\n")
    with pytest.raises(ValueError, match="kind"):
        P.load_plans(f)
    f.write_text("plans:\n  - {id: a, name: A, kind: non_trade, country: GHA, family: pine}\n")
    with pytest.raises(ValueError, match="not a chain"):
        P.load_plans(f)
    f.write_text("plans:\n  - {id: a, name: A, kind: non_trade, country: GHA, family: wood}\n")
    assert P.load_plans(f)["plans"][0]["id"] == "a"


def test_combo_evidence_picks_the_exact_combination():
    combos = pl.DataFrame({"family": ["rice", "rice"],
                           "combo": ["nascent+related", "nascent"], "n_country_years": [62, 66],
                           "n_booms": [1, 2], "boom_rate": [1 / 62, 2 / 66],
                           "definition": ["growth"] * 2, "horizon": [10] * 2})
    e = P.combo_evidence("rice", {"feedstock": False, "nascent": True, "peers": False,
                                  "related": True}, combos)
    assert e["combo"] == "nascent+related" and e["n_booms"] == 1
    none = P.combo_evidence("rice", dict.fromkeys(["feedstock", "nascent", "peers", "related"],
                                                  False), combos)
    assert none == {"combo": "none", "n_country_years": 0, "n_booms": 0, "boom_rate": None}
