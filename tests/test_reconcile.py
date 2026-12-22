import polars as pl
import pytest

from esf.extraction import reconcile as rc

CFG = {"band": [0.5, 2.0], "year_window": 1}
GEO = pl.DataFrame({"iso3": ["KEN", "UGA"], "comtrade_code": [404, 800],
                    "fao_area_code": [114, 226], "analysis_region": ["Eastern Africa"] * 2})


def _trade(rows):
    cols = ["query_kind", "flow", "year", "reporter_code", "partner_code", "hs6", "value_usd",
            "net_wgt_kg"]
    return pl.DataFrame(rows, schema=cols, orient="row")


def test_export_unit_values_prefers_own_report_and_scales_mirror():
    trade = _trade([
        ("reported", "X", 2022, 404, 0, "090111", 3_000_000.0, 1_000_000.0),   # KEN own: 3000/t
        ("mirror", "M", 2022, 276, 404, "090111", 9_000_000.0, 1_000_000.0),   # ignored for KEN
        ("mirror", "M", 2022, 276, 800, "090111", 2_000_000.0, 1_000_000.0),   # UGA mirror
        ("mirror", "M", 2022, 840, 800, "090111", 2_000_000.0, 1_000_000.0),
        ("reported", "X", 2022, 800, 0, "180100", 1.0, 0.0),                   # no weight: skip
    ])
    uv = rc.export_unit_values(trade, GEO, cif_to_fob=0.9).sort("iso3")
    assert uv.select("iso3", "usd_per_t", "uv_source").rows() == [
        ("KEN", 3000.0, "reported"), ("UGA", pytest.approx(1800.0), "mirror")]


def test_nearest_year_window_and_tie_break():
    left = pl.DataFrame({"iso3": ["KEN"] * 3, "match_year": [2016, 2019, 2030]})
    right = pl.DataFrame({"iso3": ["KEN"] * 2, "year": [2015, 2017], "usd_per_t": [10.0, 20.0]})
    out = rc.nearest_year(left, right, ["iso3"], 1, "x")
    assert out["x_usd_per_t"].to_list() == [10.0, None, None]   # 2016: tie -> earlier year
    assert out["x_year"].to_list() == [2015, None, None]


def _prices(**over):
    row = {"source_doc_id": "D", "page_num": 3, "parameter_name": "farmgate_price_usd_per_t",
           "value": 400.0, "basis": "observed", "extraction_confidence": 0.8,
           "country_iso3": "KEN", "commodity": "Paddy rice", "commodity_text": "paddy rice",
           "price_form": "fao_basis", "fao_item_code": 27, "fao_item": "Rice", "hs6": "100610",
           "data_year": 2020, "match_year": 2020, "year_source": "data_year"}
    return pl.DataFrame([{**row, **over}])


FAO_PP = pl.DataFrame({"iso3": ["KEN"], "fao_item_code": [27], "year": [2020],
                       "usd_per_t": [1000.0]})
UV = pl.DataFrame({"iso3": ["KEN"], "hs6": ["100610"], "year": [2021], "usd_per_t": [500.0],
                   "uv_source": ["reported"]})


def test_reconcile_ratios_and_band():
    out = rc.reconcile(_prices(), FAO_PP, UV, CFG).row(0, named=True)
    assert out["ratio_to_fao_pp"] == 0.4 and out["fao_pp_outside_band"] is True
    assert out["ratio_to_export_uv"] == 0.8 and out["export_uv_outside_band"] is False
    assert (out["export_uv_year"], out["export_uv_source"]) == (2021, "reported")


@pytest.mark.parametrize("over, status", [
    ({}, "matched"),
    ({"price_form": "unclear"}, "form_not_comparable"),
    ({"match_year": None}, "no_year"),
    ({"fao_item_code": 56}, "no_fao_series"),
    ({"match_year": 2010}, "no_fao_year_in_window"),
])
def test_fao_pp_status(over, status):
    assert rc.reconcile(_prices(**over), FAO_PP, UV, CFG)["fao_pp_status"].item() == status


def test_reconcile_skips_fao_when_form_differs():
    out = rc.reconcile(_prices(price_form="other_form"), FAO_PP, UV, CFG).row(0, named=True)
    assert out["fao_pp_usd_per_t"] is None and out["ratio_to_fao_pp"] is None
    assert out["ratio_to_export_uv"] == 0.8


def test_price_benchmarks_year_fallback_and_filter():
    bench = pl.DataFrame({
        "source_doc_id": ["A", "B", "B"], "parameter_name": ["farmgate_price_usd_per_t",
                                                              "fob_price_usd_per_t",
                                                              "sme_lending_rate"],
        "commodity": ["Paddy Rice", "paddy rice", "x"], "data_year": [2018, None, None],
        "value": [1.0, 2.0, 0.2]})
    aliases = pl.DataFrame({"commodity_text": ["paddy rice"], "fao_item_code": [27],
                            "fao_item": ["Rice"], "price_form": ["fao_basis"], "hs6": ["100610"]})
    docs = pl.DataFrame({"doc_id": ["A", "B"], "pub_year": ["2019", "2021"]})
    out = rc.price_benchmarks(bench, aliases, docs).sort("source_doc_id")
    assert out.height == 2
    assert out["match_year"].to_list() == [2018, 2020]
    assert out["year_source"].to_list() == ["data_year", "pub_year-1"]
    assert out["fao_item_code"].to_list() == [27, 27]


def test_summarize_groups_by_basis():
    rec = pl.concat([
        rc.reconcile(_prices(), FAO_PP, UV, CFG),
        rc.reconcile(_prices(basis="modelled", value=1500.0), FAO_PP, UV, CFG),
    ])
    s = rc.summarize(rec, GEO)
    fao = s.filter(pl.col("comparison") == "farmgate_vs_fao_producer_price").sort("basis_group")
    assert fao["basis_group"].to_list() == ["modelled_or_scenario", "observed"]
    assert fao["ratio_median"].to_list() == [1.5, 0.4]
    assert fao["share_outside_band"].to_list() == [0.0, 1.0]
    assert fao["n_docs"].to_list() == [1, 1]
