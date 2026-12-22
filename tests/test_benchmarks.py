import polars as pl
import pytest
from pydantic import ValidationError

from esf.extraction import benchmarks, codebook
from esf.extraction.schema import BenchmarkRecord, variable_names

GOOD = {"source_doc_id": "ACELI-NPL", "page_num": 12, "parameter_name": "sme_npl_share",
        "verbatim_quote": "Portfolio NPLs averaged 7.5% across partner lenders in 2023.",
        "value": 0.075, "unit": "share_0_1", "extraction_confidence": 0.9}


def test_valid_record_and_number_check():
    rec = BenchmarkRecord(**GOOD)
    assert rec.number_in_quote


@pytest.mark.parametrize("change", [
    {"page_num": 0},
    {"verbatim_quote": ""},
    {"verbatim_quote": "no number in this sentence at all"},
    {"source_doc_id": ""},
    {"parameter_name": "made_up_variable"},
    {"unit": "usd"},
    {"value": 7.5},                      # share given as a percent -> out of bounds
    {"country_iso3": "Kenya"},
])
def test_uncited_or_malformed_records_are_rejected(change):
    with pytest.raises(ValidationError):
        BenchmarkRecord(**{**GOOD, **change})


def test_codebook_renders_every_variable():
    text = codebook.render()
    for name in variable_names():
        assert f"### {name}" in text
    assert "verbatim" in text
    assert "Never compute a ratio across different products" in text
    assert "**basis**" in text


def test_validate_splits_good_and_rejects_with_reasons():
    raw = pl.DataFrame({
        "source_doc_id": ["ACELI-NPL", "ACELI-NPL", "UNKNOWN-DOC"],
        "page_num": ["12", None, "3"],
        "verbatim_quote": [GOOD["verbatim_quote"]] * 3,
        "parameter_name": ["sme_npl_share"] * 3,
        "value": ["0.075", "0.075", "0.075"],
        "extractor": ["agent"] * 3,
        "source_file": ["x.csv"] * 3,
    })
    good, bad = benchmarks.validate(raw, {"ACELI-NPL"})
    assert good.height == 1 and good["unit"].item() == "share_0_1"
    assert bad.height == 2
    assert any("report_documents" in r for r in bad["reject_reason"])


def test_quote_verification_against_pdf(tmp_path):
    import pymupdf

    pdf = tmp_path / "r.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Introduction and methods.")
    doc.new_page().insert_text((72, 72), "Portfolio NPLs averaged 7.5% across partner lenders.")
    doc.save(pdf)
    assert benchmarks.pages_containing(pdf, "Portfolio NPLs averaged 7.5% across") == [2]

    good = pl.DataFrame([{**GOOD, "page_num": 1,
                          "verbatim_quote": "Portfolio NPLs averaged 7.5% across"}])
    docs = pl.DataFrame({"doc_id": ["ACELI-NPL"], "local_file": ["r.pdf"]})
    out = benchmarks.verify_quotes(good, docs, tmp_path)
    assert out["quote_on_stated_page"].item() is False
    assert out["quote_found_on_pages"].item().to_list() == [2]


def test_documents_seed_is_valid():
    docs = benchmarks.load_documents()
    assert docs["doc_id"].is_unique().all()


def test_run_end_to_end_with_mapped_export():
    from esf.config import paths

    export = paths().raw / "agent_extraction"
    export.mkdir(parents=True)
    pl.DataFrame({
        "filename": ["ACELI-NPL", "ACELI-NPL"],
        "page": ["12", "4"],
        "quote": [GOOD["verbatim_quote"], "Lending rates were high."],
        "field": ["sme_npl_share", "sme_lending_rate"],
        "value": ["0.075", "0.21"],
        "confidence": ["0.8", "0.6"],
    }).write_csv(export / "export.csv")
    out = benchmarks.run()
    good = pl.read_parquet(out["extracted_benchmarks"])
    bad = pl.read_parquet(out["benchmark_rejects"])
    assert good.height == 1 and good["extraction_confidence"].item() == 0.8
    assert bad.height == 1 and "no number" in bad["reject_reason"].item()


def test_agent_extraction_export_resolves_file_names_and_keeps_basis():
    from esf.config import paths

    export = paths().raw / "agent_extraction"
    export.mkdir(parents=True)
    pl.DataFrame({
        "filename": ["160317-Case-report-ECOM-Tanzania-SHORT.pdf", "not-registered.pdf"],
        "field": ["processing_yield_t_per_t"] * 2,
        "value": ["0.2154"] * 2,
        "page": ["5"] * 2,
        "quote": ["estimated at 1,300 kg of cherries (280 kg parchment) on 0.8 ha."] * 2,
        "confidence": ["0.6"] * 2,
        "basis": ["observed"] * 2,
        "borrower": ["ECOM"] * 2,
        "source": ["full_v3"] * 2,
        "note": ["ratio implied"] * 2,
    }).write_csv(export / "esf_benchmarks_all.csv")
    out = benchmarks.run()
    good = pl.read_parquet(out["extracted_benchmarks"])
    bad = pl.read_parquet(out["benchmark_rejects"])
    row = good.row(0, named=True)
    assert good.height == 1
    assert row["source_doc_id"] == "IDH-SDM-160317-Case-report-ECOM-Tanzania-SHORT"
    assert (row["extractor"], row["basis"], row["borrower"], row["extraction_run"]) == (
        "agent", "observed", "ECOM", "full_v3")
    assert row["extractor_reasoning"] == "ratio implied"
    assert bad.height == 1 and "not-registered.pdf" in bad["reject_reason"].item()


def test_unknown_basis_is_rejected():
    with pytest.raises(ValidationError):
        BenchmarkRecord(**{**GOOD, "basis": "guessed"})


def test_every_registered_local_file_is_unique():
    docs = benchmarks.load_documents().filter(pl.col("local_file").is_not_null())
    assert docs["local_file"].is_unique().all()


@pytest.mark.parametrize("text, expected", [
    ("2015-2016", ("2015", "2015-2016")),
    ("2014/2015", ("2014", "2014/2015")),
    ("2019 – 2028", ("2019", "2019 – 2028")),
    ("2012", ("2012", None)),
    (None, (None, None)),
    ("2020-2015", ("2020-2015", None)),   # reversed: left as is, so it is rejected
    ("FY2019", ("FY2019", None)),
    ("2016/17", ("2016", "2016/17")),
    ("2001-02", ("2001", "2001-02")),
    ("2019/18", ("2019/18", None)),     # reversed short form: left as is
])
def test_split_period(text, expected):
    assert benchmarks.split_period(text) == expected


def test_year_range_loads_with_start_year_and_period():
    raw = pl.DataFrame({
        "source_doc_id": ["ACELI-NPL", "ACELI-NPL"], "page_num": ["12", "12"],
        "verbatim_quote": [GOOD["verbatim_quote"]] * 2,
        "parameter_name": ["sme_npl_share"] * 2, "value": ["0.075"] * 2,
        "data_year": ["2015-2016", "sometime"], "extractor": ["agent"] * 2,
        "source_file": ["x.csv"] * 2,
    })
    good, bad = benchmarks.validate(raw, {"ACELI-NPL"})
    assert good.select("data_year", "data_period").row(0) == (2015, "2015-2016")
    assert bad.height == 1 and bad["data_year"].item() == "sometime"


def test_resolve_doc_ids_matches_bare_file_name_of_subfolder_local_file():
    docs = pl.DataFrame({"doc_id": ["C2-X", "IDH-Y"],
                         "local_file": ["corpus2/C2-X.pdf", "y.pdf"]})
    raw = pl.DataFrame({"source_doc_id": ["C2-X.pdf", "corpus2/C2-X.pdf", "y.pdf", "z.pdf"]})
    out = benchmarks.resolve_doc_ids(raw, docs)["source_doc_id"].to_list()
    assert out == ["C2-X", "C2-X", "IDH-Y", "z.pdf"]
