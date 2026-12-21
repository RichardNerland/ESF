import polars as pl
import pytest

from esf.backtest import all_products as A
from esf.backtest import outcomes
from esf.backtest import screens as S

CFG = {"feedstock_share_min": 0.01, "nascent_min": 0.0005, "peer_share_min": 0.05,
       "share_min": 0.01, "related_pct_min": 0.75}


def _eligible():
    # 6 country-years in two sections; flags chosen so every cell is checkable by hand
    return pl.DataFrame({
        "iso3": ["A", "B", "C", "D", "E", "F"],
        "section": ["s1", "s1", "s1", "s1", "s2", "s2"],
        "target_share": [0.0, 0.0003, 0.001, 0.005, 0.0, 0.003],
        "feedstock": [False] * 6,
        "nascent": [False, False, True, True, False, True],
        "peers": [True, False, False, True, False, False],
        "related": [True, False, False, True, False, True],
        "grow_t10": [False, False, True, True, None, True],
    }).with_columns(pl.sum_horizontal(S.SCREENS).alias("n_screens"))


def test_rates_by_counts_every_cell_and_skips_unknown_outcomes():
    r = S.rates_by(_eligible(), ["section"], "grow_t10")
    # 4 screens x 2 values + n_screens 0..4 = 13 cells per group, empty ones included
    assert r.group_by("section").len().sort("section")["len"].to_list() == [13, 13]
    s1 = {(x["screen"], x["value"]): x for x in r.filter(pl.col("section") == "s1")
          .iter_rows(named=True)}
    assert s1[("nascent", "True")]["n_country_years"] == 2
    assert s1[("nascent", "True")]["boom_rate"] == 1.0
    assert s1[("nascent", "True")]["lift"] == pytest.approx(2.0)          # base 2 of 4
    assert s1[("nascent", "False")]["boom_rate"] == 0.0
    assert s1[("feedstock", "True")]["n_country_years"] == 0
    assert s1[("feedstock", "True")]["boom_rate"] is None
    assert s1[("feedstock", "True")]["lift"] is None
    s2 = r.filter(pl.col("section") == "s2", pl.col("screen") == "nascent",
                  pl.col("value") == "True").row(0, named=True)
    # E's outcome is unknown, so s2 has one known country-year, which boomed
    assert s2["n_country_years"] == 1 and s2["base_rate"] == 1.0 and s2["lift"] == 1.0


def test_nascent_related_split():
    r = S.nascent_related_rates(_eligible(), ["section"], "grow_t10")
    cells = {(x["section"], x["combo"]): (x["n_country_years"], x["n_booms"])
             for x in r.iter_rows(named=True)}
    assert cells == {("s1", "related only"): (1, 0), ("s1", "neither"): (1, 0),
                     ("s1", "nascent only"): (1, 1), ("s1", "both"): (1, 1),
                     ("s2", "both"): (1, 1)}


def test_share_bands_split_the_nascent_band():
    r = A.share_band_rates(_eligible(), ["section"], "grow_t10", CFG)
    s1 = dict(zip(r.filter(pl.col("section") == "s1")["share_band"],
                  r.filter(pl.col("section") == "s1")["n_booms"], strict=True))
    assert s1 == {"a 0": 0, "b under 0.05%": 0, "c 0.05-0.2%": 1, "d 0.2-1%": 1}


def test_sections_cover_every_chapter_and_headings_skip_unassigned_codes():
    assert len(A.HS_SECTIONS) == 21
    chapters = set(A.SECTION_OF_CHAPTER)
    assert len(chapters) == 97 and "77" in chapters and "99" not in chapters
    labels = pl.DataFrame({"c": ["0801", "6109", "9701"]}).select(A.section(pl.col("c")))
    assert labels["c"].to_list() == ["II Vegetable products", "XI Textiles and apparel",
                                     "XXI Works of art"]
    fams = A.heading_families(["0801", "9999", "XXXX", "080130", "6109"])
    assert fams["family"].to_list() == ["0801", "6109"]
    assert set(fams["role"]) == {"upgraded"}


def test_a_code_may_sit_in_two_families():
    fam = pl.DataFrame({"family": ["a", "a", "b", "b"], "role": ["raw", "upgraded"] * 2,
                        "hs_code": ["0801", "200819", "200819", "2106"]})
    cpy = pl.DataFrame({"country_iso3_code": ["VNM", "VNM"], "product_code": ["200819", "080130"],
                        "year": [2000, 2000], "export_value": [5, 10]}).lazy()
    s = outcomes.family_exports(cpy, fam)
    vals = {(r["family"], r["role"]): r["export_value"] for r in s.iter_rows(named=True)}
    # 200819 counts in both families (b's 2106 has no trade, so b has no upgraded row)
    assert vals == {("a", "raw"): 10, ("a", "upgraded"): 5, ("b", "raw"): 5}


def test_chain_seed_is_valid():
    fam = outcomes.load_families("backtest_chains.csv")
    roles = fam.group_by("family").agg(pl.col("role").unique().sort())
    assert all(r == ["raw", "upgraded"] for r in roles["role"].to_list())
    # every agri-food chapter group asked for is covered by some chain
    chapters = set(fam["hs_code"].str.slice(0, 2))
    assert {"01", "02", "03", "04", "07", "08", "09", "10", "12", "15", "16", "17", "18",
            "20", "21", "23", "24"} <= chapters
    # cashew is a case study inside nuts, not a top-level family
    assert "cashew" not in set(fam["family"])
    assert set(fam.filter(pl.col("family") == "nuts_cashew_hs12")["classification"]) == {"hs12"}


def test_relatedness_expands_chapter_codes_to_headings():
    fams = pl.DataFrame({"family": ["apparel", "apparel"], "role": ["raw", "upgraded"],
                         "hs_code": ["5208", "61"], "classification": "hs92"})
    h4 = pl.DataFrame({"country_iso3_code": ["BGD", "BGD", "ETH", "ETH", "BGD"],
                       "product_hs92_code": ["6109", "6110", "6109", "6110", "5208"],
                       "year": [2000] * 5, "distance": [0.2, 0.4, 0.8, 0.6, 0.0]}).lazy()
    r = S.relatedness(h4, fams)
    rel = dict(zip(r["iso3"], r["relatedness"], strict=True))
    assert rel["BGD"] == pytest.approx(0.7) and rel["ETH"] == pytest.approx(0.3)
