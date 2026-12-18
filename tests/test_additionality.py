import polars as pl
import pytest

from esf.extraction import operators
from esf.rankings import additionality as ad

CFG = {
    "cagr_years": 5, "cagr_base_floor_usd": 1e6, "peer_floor_usd": 1e7,
    "low": {"share_of_capped_potential": 0.25, "export_cagr": 0.20,
            "latest_exports_usd": 5e6, "known_operators": 3},
    "medium": {"share_of_capped_potential": 0.05, "export_cagr": 0.10,
               "latest_exports_usd": 1e6, "known_operators": 1},
}


def _atlas(rows):
    return pl.DataFrame(rows, schema=["iso3", "hs6", "year", "export_value"], orient="row")


def test_export_growth_cagr_and_floor():
    atlas = _atlas([
        ("KEN", "090121", 2019, 2e6), ("KEN", "090121", 2024, 2e6 * 1.2 ** 5),
        ("UGA", "090121", 2019, 1e5), ("UGA", "090121", 2024, 5e6),     # base below floor
        ("TZA", "090121", 2024, 3e6),                                    # no base year
    ])
    g = {r["iso3"]: r for r in ad.export_growth(atlas, 5, 1e6).iter_rows(named=True)}
    assert g["KEN"]["export_cagr"] == pytest.approx(0.2)
    assert g["UGA"]["export_cagr"] is None and g["UGA"]["latest_exports_usd"] == 5e6
    assert g["TZA"]["export_cagr"] is None and g["TZA"]["latest_year"] == 2024


def test_african_peers_uses_latest_year_and_floor():
    atlas = _atlas([("KEN", "x", 2023, 2e7), ("KEN", "x", 2024, 5e6),
                    ("UGA", "x", 2024, 3e7), ("ETH", "x", 2024, 1e7)])
    assert ad.african_peers(atlas, 1e7).row(0) == ("x", ["ETH", "UGA"])


def _branch(**over):
    row = {"rank": 1, "node_id": "n", "iso3": "KEN", "template_id": "T007",
           "target_hs6": "090121", "current_target_exports_usd": 1e5,
           "capped_potential_usd": 1e8}
    return pl.DataFrame([{**row, **over}])


GROWTH_NONE = pl.DataFrame(schema={"iso3": pl.Utf8, "hs6": pl.Utf8, "latest_year": pl.Int32,
                                   "latest_exports_usd": pl.Float64,
                                   "base_exports_usd": pl.Float64, "export_cagr": pl.Float64})
PEERS = pl.DataFrame({"hs6": ["090121"], "african_exporters": [["ETH", "KEN"]]})
NO_OPS = pl.DataFrame(schema=ad.OPERATOR_SCHEMA)


def _ops(n):
    return pl.DataFrame({"iso3": ["KEN"] * n, "template_id": ["T007"] * n,
                         "operator": [f"firm{i}" for i in range(n)]})


def _growth(cagr, latest):
    return pl.DataFrame({"iso3": ["KEN"], "hs6": ["090121"], "latest_year": [2024],
                         "latest_exports_usd": [latest], "base_exports_usd": [1e6],
                         "export_cagr": [cagr]})


@pytest.mark.parametrize("branch, growth, ops, tier, reason", [
    (_branch(), GROWTH_NONE, NO_OPS, "high", []),
    (_branch(current_target_exports_usd=3e7), GROWTH_NONE, NO_OPS, "low",
     ["already_exports_large_share"]),
    (_branch(current_target_exports_usd=6e6), GROWTH_NONE, NO_OPS, "medium",
     ["exports_some_share"]),
    (_branch(), _growth(0.3, 8e6), NO_OPS, "low", ["fast_growing_exports"]),
    (_branch(), _growth(0.3, 2e6), NO_OPS, "medium", ["growing_exports"]),
    (_branch(), GROWTH_NONE, _ops(3), "low", ["several_known_operators"]),
    (_branch(), GROWTH_NONE, _ops(1), "medium", ["known_operator"]),
])
def test_score_tiers(branch, growth, ops, tier, reason):
    out = ad.score(branch, growth, PEERS, ops, CFG).row(0, named=True)
    assert out["additionality"] == tier
    assert out["additionality_reasons"] == reason
    assert out["african_exporters"] == ["ETH"]      # the branch's own country is removed


def _op_rows(**over):
    row = {"filename": "r.pdf", "operator": "Acme Roasters", "country_iso3": "KEN",
           "template_id": "T007", "commodity": "coffee", "conversion_process": "roasting",
           "capacity_t_per_year": "1,200", "start_year": "2015", "page": "4",
           "quote": "Acme Roasters (1,200 t/yr) started in 2015.", "source_file": "x.csv"}
    return pl.DataFrame([{**row, **over}])


def test_operator_validation_accepts_and_resolves_file():
    good, bad = operators.validate(_op_rows(), {"r.pdf": "DOC-1"}, {"T007"})
    assert bad.height == 0
    r = good.row(0, named=True)
    assert (r["source_doc_id"], r["capacity_t_per_year"], r["start_year"]) == ("DOC-1", 1200.0, 2015)


@pytest.mark.parametrize("over, fragment", [
    ({"operator": ""}, "no operator"),
    ({"country_iso3": "Kenya"}, "ISO-3"),
    ({"template_id": "T999"}, "unknown template_id"),
    ({"page": "0"}, "bad page"),
    ({"quote": ""}, "no verbatim quote"),
    ({"filename": "other.pdf"}, "not in report_documents"),
    ({"capacity_t_per_year": "lots"}, "not a number"),
])
def test_operator_validation_rejects(over, fragment):
    good, bad = operators.validate(_op_rows(**over), {"r.pdf": "DOC-1"}, {"T007"})
    assert good.height == 0 and fragment in bad["reject_reason"].item()


def test_file_to_doc_map_includes_bare_name_of_subfolder_file():
    docs = pl.DataFrame({"doc_id": ["C2-X", "IDH-Y", "NOFILE"],
                         "local_file": ["corpus2/C2-X.pdf", "y.pdf", None]})
    m = operators.file_to_doc_map(docs)
    assert m["C2-X.pdf"] == m["corpus2/C2-X.pdf"] == "C2-X"
    assert m["y.pdf"] == "IDH-Y" and m["NOFILE"] == "NOFILE"
