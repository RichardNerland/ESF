import polars as pl
import pytest

from esf.config import settings
from esf.etl import atlas_history

PAYLOAD = {"data": {"latestVersion": {
    "versionNumber": 18, "versionMinorNumber": 0,
    "files": [
        {"dataFile": {"id": 13685110, "filename": "hs92_country_product_year_4.tab",
                      "originalFileName": "hs92_country_product_year_4.csv",
                      "filesize": 1, "originalFileSize": 451749132}},
        {"dataFile": {"id": 13438093, "filename": "product_hs92.csv", "filesize": 837108}},
    ]}}}


def test_dataset_files_maps_original_and_ingested_names():
    version, files = atlas_history.dataset_files(PAYLOAD)
    assert version == "18.0"
    assert files["hs92_country_product_year_4.csv"] == {
        "id": 13685110, "size": 451749132, "filename": "hs92_country_product_year_4.tab"}
    assert files["product_hs92.csv"]["size"] == 837108


def test_resolve_builds_manifest_and_fails_on_missing_file():
    cfg = {"datasets": {"hs92": "doi:X"},
           "files": {"t4": {"dataset": "hs92", "file": "hs92_country_product_year_4.csv"}}}
    calls = []

    def fetch(doi):
        calls.append(doi)
        return PAYLOAD

    m = atlas_history.resolve(cfg, fetch)
    assert m["t4"] == {"doi": "doi:X", "version": "18.0",
                       "file": "hs92_country_product_year_4.csv", "id": 13685110,
                       "size": 451749132}
    cfg["files"]["t6"] = {"dataset": "hs92", "file": "hs92_country_product_year_6.csv"}
    with pytest.raises(RuntimeError, match="not in Dataverse dataset"):
        atlas_history.resolve(cfg, fetch)


def test_to_parquet_keeps_leading_zeros_in_codes(tmp_path):
    csv = tmp_path / "x.csv"
    csv.write_text("country_id,country_iso3_code,product_id,product_hs92_code,year,export_value\n"
                   "404,KEN,712,0801,1995,1000\n704,VNM,5266,080130,2024,4500000000\n")
    dest = tmp_path / "out" / "data.parquet"
    assert atlas_history.to_parquet(csv, dest) == 2
    df = pl.read_parquet(dest)
    assert df["product_hs92_code"].to_list() == ["0801", "080130"]
    assert df.schema["export_value"] == pl.Int64


def test_config_lists_the_backtest_tables():
    files = settings()["atlas_history"]["files"]
    assert {"atlas_hist_hs92_4", "atlas_hist_hs92_6", "atlas_hist_sitc_4",
            "atlas_hist_hs12_6", "atlas_hist_product_hs12"} <= set(files)


def test_up_to_date_needs_same_file_version_and_a_parquet():
    new = {"doi": "doi:X", "version": "18.0", "id": 7, "file": "f.csv", "size": 1}
    old = {**new, "rows": 10}
    assert atlas_history.up_to_date(new, old, parquet_exists=True)
    assert not atlas_history.up_to_date(new, old, parquet_exists=False)
    assert not atlas_history.up_to_date(new, None, parquet_exists=True)
    assert not atlas_history.up_to_date(new, {**old, "version": "17.0"}, parquet_exists=True)
    assert not atlas_history.up_to_date(new, {k: v for k, v in old.items() if k != "rows"}, True)
