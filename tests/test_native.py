import polars as pl
import pytest

from esf.extraction import benchmarks, native

TABLES = native.Tables(
    fx={("SEN", 2019): 585.9, ("SEN", 1969): 259.7, ("KEN", 2020): 106.5,
        ("AGO", 2019): 364.8, ("EMU", 2010): 0.755},
    currencies={"XOF": ("SEN", 0), "KES": ("KEN", 1966), "AOA": ("AGO", 1999),
                "EUR": ("EMU", 1999)},
    densities={"sawnwood_nonconiferous": 0.6},
)


def test_fcfa_price_per_kg_becomes_usd_per_t():
    value, why = native.convert(300.0, "XOF", "kg", 2019, None, TABLES)
    assert value == pytest.approx(300 / 585.9 * 1000)
    assert "WDI PA.NUS.FCRF SEN 2019" in why and "x1000" in why


def test_per_m3_divides_by_density_and_usd_needs_no_rate():
    value, why = native.convert(240.0, "USD", "m3", None, 0.6, TABLES)
    assert value == pytest.approx(400.0)
    assert "0.6 t/m3" in why


def test_total_in_local_currency_has_no_denominator():
    value, _ = native.convert(170_034_375.0, "XOF", None, 2019, None, TABLES)
    assert value == pytest.approx(170_034_375 / 585.9)


def test_old_cfa_years_use_that_years_rate():
    value, _ = native.convert(259.7, "XOF", None, 1969, None, TABLES)
    assert value == pytest.approx(1.0)


@pytest.mark.parametrize("args, message", [
    ((100.0, "AOA", None, 1990, None), "older unit"),          # pre-redenomination kwanza
    ((100.0, "EUR", None, 1995, None), "older unit"),          # no euro before 1999
    ((100.0, "KES", None, 2021, None), "no WDI"),               # year missing in WDI
    ((100.0, "XYZ", None, 2019, None), "not in seeds/currencies.csv"),
    ((100.0, "XOF", None, None, None), "needs data_year"),
    ((100.0, "USD", "m3", None, None), "needs density"),
    ((100.0, "USD", "bag", None, None), "native_per"),
])
def test_unconvertible_rows_fail_loudly(args, message):
    with pytest.raises(ValueError, match=message):
        native.convert(*args, TABLES)


def test_density_from_report_beats_wood_form_and_unknown_form_fails():
    assert native.density_for({"density_t_per_m3": "0.72", "wood_form": "x"}, TABLES) == 0.72
    assert native.density_for({"wood_form": "sawnwood_nonconiferous"}, TABLES) == 0.6
    assert native.density_for({}, TABLES) is None
    with pytest.raises(ValueError, match="wood_densities"):
        native.density_for({"wood_form": "balsa"}, TABLES)


def _row(**kw):
    base = {"source_doc_id": "D1", "page_num": "4", "parameter_name": "farmgate_price_usd_per_t",
            "verbatim_quote": "prix producteur 300 FCFA/kg", "value": None,
            "extraction_confidence": "0.6", "data_year": "2019", "basis": "observed"}
    return {**base, **kw}


def test_validate_fills_blank_value_from_native_fields_and_rejects_unconvertible():
    raw = pl.DataFrame([
        _row(native_value="300", native_currency="XOF", native_per="kg"),
        _row(native_value="300", native_currency="XOF", native_per="kg", data_year="1990",
             verbatim_quote="prix 300 kwanza/kg"),
        _row(),                                       # blank, nothing to convert: rejected
    ]).with_columns(pl.Series("native_currency", ["XOF", "AOA", None]))
    good, bad = benchmarks.validate(raw, {"D1"}, TABLES)
    assert good.height == 1 and bad.height == 2
    converted = good.filter(pl.col("converted_from").is_not_null()).row(0, named=True)
    assert converted["value"] == pytest.approx(300 / 585.9 * 1000)
    assert "XOF" in converted["extractor_reasoning"]
    assert "older unit" in bad["reject_reason"][0]


def test_seed_currencies_are_unique_and_map_to_iso3():
    cur = pl.read_csv(native.SEEDS_DIR / "currencies.csv", infer_schema=False)
    assert not cur["currency"].is_duplicated().any()
    assert cur["wdi_iso3"].str.len_chars().eq(3).all()
