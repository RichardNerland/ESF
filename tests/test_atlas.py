import re

import polars as pl

from esf.etl import atlas

COUNTRIES = {"locationCountry": [
    {"countryId": "country-404", "iso3Code": "KEN", "nameEn": "Kenya"},
    {"countryId": "country-231", "iso3Code": "ETH", "nameEn": "Ethiopia"},
    {"countryId": "country-840", "iso3Code": "USA", "nameEn": "United States"},
]}
PRODUCTS = {"productHs92": [
    {"productId": "product-HS92-1", "code": "090111", "nameEn": "Coffee, not roasted", "productLevel": 6,
     "naturalResource": False, "greenProduct": False},
    {"productId": "product-HS92-2", "code": "90121", "nameEn": "Coffee, roasted", "productLevel": 6,
     "naturalResource": False, "greenProduct": None},
]}


def _cy(cid, year):
    return {"year": year, "eci": -0.5, "gdppc": 2000.0, "population": 5e7,
            "exportValue": 1e9, "importValue": 2e9}


def _cpy(pid, year, value):
    return {"productId": f"product-HS92-{pid}", "year": year, "exportValue": value, "exportRca": 3.2,
            "globalMarketShare": 0.01, "distance": 0.8, "cog": 0.1, "normalizedPci": 0.4}


def fake_fetch_factory(calls):
    def fetch(query):
        calls.append(query)
        if "locationCountry" in query:
            return COUNTRIES
        if "productHs92" in query:
            return PRODUCTS
        if "countryYear(" in query and "countryProductYear" not in query:
            return {f"c{a}": [_cy(int(a), 2022)] for a in re.findall(r"c(\d+): ", query)}
        if "countryProductYear" in query:
            cid = query.split("countryId: ")[1].split(",")[0]
            return {f"c{cid}": [_cpy(1, 2022, 5e8), _cpy(2, 2022, 1e6), _cpy(99, 2022, 1.0)]}
        raise AssertionError(query)
    return fetch


def test_queries_are_aliased_and_parameterised():
    q = atlas.country_year_query([404, 231], 2015, 2023)
    assert "c404: countryYear(countryId: 404, yearMin: 2015, yearMax: 2023)" in q
    assert "c231:" in q and "eci" in q
    q = atlas.cpy_query(404, "HS92", 6, 2015, 2023)
    assert "productClass: HS92, productLevel: 6" in q and "exportRca" in q


def test_parse_products_zero_pads_hs6():
    df = atlas.parse_products(PRODUCTS, "HS92")
    assert df["hs6"].to_list() == ["090111", "090121"]
    sitc = atlas.parse_products({"productSitc": PRODUCTS["productHs92"]}, "SITC")
    assert sitc["hs6"].null_count() == 2


def test_run_writes_tables_for_african_scope_only(monkeypatch):
    monkeypatch.setattr(atlas, "settings", lambda: {"atlas": {
        "api_url": "x", "product_class": "HS92", "product_levels": [6], "year_min": 2022,
        "year_max": 2022, "country_batch_size": 2}})
    calls = []
    out = atlas.run(["KEN", "ETH", "SDN"], fetch=fake_fetch_factory(calls))
    cy = pl.read_parquet(out["atlas_country_year"])
    assert sorted(cy["iso3"].to_list()) == ["ETH", "KEN", "USA"]
    assert sum("countryYear(" in c for c in calls) == 2  # 3 countries in batches of 2
    cpy = pl.read_parquet(out["atlas_country_product_year"])
    assert set(cpy["iso3"]) == {"KEN", "ETH"}  # USA not in scope; SDN unknown to Atlas
    assert cpy.filter(pl.col("product_id") == 1)["hs6"].to_list() == ["090111"] * 2
    assert cpy.filter(pl.col("product_id") == 99)["code"].null_count() == 2


def test_graphql_errors_raise(monkeypatch, tmp_path):
    monkeypatch.setattr(atlas.http, "post_json_cached",
                        lambda *a, **k: ({"body": {"errors": [{"message": "bad"}]}}, True))
    fetch = atlas.make_fetch("x", tmp_path, refresh=False, pause_s=0)
    try:
        fetch("{ q }")
    except atlas.AtlasError as exc:
        assert "bad" in str(exc)
    else:
        raise AssertionError("expected AtlasError")


def test_warehouse_view_joins_atlas_to_geography():
    import duckdb

    from esf import warehouse
    from esf.config import paths

    def write(df, table):
        dest = paths().parquet / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)

    write(pl.DataFrame({"iso3": ["KEN", "USA"], "short_name": ["Kenya", "USA"],
                        "is_africa_in_scope": [True, False]}), "dim_geography")
    write(pl.DataFrame({"product_id": [1], "name": ["Coffee"]}), "atlas_products")
    write(pl.DataFrame({
        "iso3": ["KEN", "USA"], "product_id": [1, 1], "product_class": ["HS12"] * 2,
        "product_level": [4, 4], "code": ["0901"] * 2, "hs4": ["0901"] * 2, "hs6": [None, None],
        "year": [2023, 2023], "export_value": [1.0, 2.0], "export_rca": [3.0, 0.1],
        "global_market_share": [0.1, 0.2], "distance": [0.5, 0.6], "cog": [0.0, 0.0],
        "normalized_pci": [-1.0, -1.0]}, schema_overrides={"hs6": pl.Utf8}),
        "atlas_country_product_year")
    db = warehouse.build()
    rows = duckdb.connect(str(db)).execute(
        "select iso3, product, export_rca from v_africa_atlas_complexity").fetchall()
    assert rows == [("KEN", "Coffee", 3.0)]
