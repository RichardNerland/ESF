import polars as pl
import pytest

from esf.extraction import aliases


def test_seed_is_valid():
    df = aliases.load()
    assert df.height > 100
    assert df["fao_item_code"].dtype == pl.Int64


@pytest.mark.parametrize("text, expected", [
    ("  Coffee  Cherry ", "coffee cherry"),
    ("Maize", "maize"),
    ("   ", None),
    (None, None),
])
def test_norm_commodity(text, expected):
    assert aliases.norm_commodity(text) == expected


def _seed(**over):
    row = {"commodity_text": "paddy rice", "fao_item_code": "27", "fao_item": "Rice",
           "price_form": "fao_basis", "hs6": "100610", "product_id": "", "notes": ""}
    return pl.DataFrame([{**row, **over}])


@pytest.mark.parametrize("over, fragment", [
    ({"commodity_text": "Paddy Rice"}, "not normalized"),
    ({"price_form": "guess"}, "unknown price_form"),
    ({"fao_item_code": ""}, "needs fao_item_code"),
    ({"price_form": "mixed"}, "must not map"),
    ({"hs6": "1006"}, "bad hs6"),
])
def test_validate_catches_bad_rows(over, fragment):
    assert any(fragment in p for p in aliases.validate(_seed(**over)))
    assert aliases.validate(_seed()) == []


def test_known_forms_in_seed():
    df = aliases.load()
    form = dict(zip(df["commodity_text"], df["price_form"]))
    assert form["coffee cherry"] == "other_form"      # FAOSTAT coffee is green
    assert form["paddy rice"] == "fao_basis"
    assert form["maize; soybean"] == "mixed"
    assert form["tilapia"] == "none"


def test_coverage_counts_each_form():
    bench = pl.DataFrame({"commodity": ["Paddy Rice", "coffee cherry", "unicorn", None]})
    seed = pl.concat([_seed(), _seed(commodity_text="coffee cherry", price_form="other_form")])
    cov = dict(aliases.coverage(bench, seed).iter_rows())
    assert cov == {"fao_basis": 1, "other_form": 1, "unaliased": 1, "no_commodity": 1}


def test_mapped_view_joins_on_normalized_text():
    import duckdb

    from esf import warehouse
    from esf.config import paths

    p = paths().parquet
    for name, df in {
        "extracted_benchmarks": pl.DataFrame({"commodity": [" Paddy  Rice", "x"], "value": [1.0, 2.0]}),
        "benchmark_aliases": _seed().with_columns(pl.col("fao_item_code").cast(pl.Int64)),
    }.items():
        (p / name).mkdir(parents=True)
        df.write_parquet(p / name / "data.parquet")
    db = warehouse.build()
    rows = duckdb.connect(str(db)).execute(
        "select commodity, fao_item_code, price_form from v_benchmarks_mapped order by value"
    ).fetchall()
    assert rows == [(" Paddy  Rice", 27, "fao_basis"), ("x", None, None)]
