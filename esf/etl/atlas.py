"""Harvard Growth Lab Atlas of Economic Complexity -> Parquet.

Source: the Atlas GraphQL API (https://atlas.hks.harvard.edu/api/graphql), documented at
https://github.com/harvard-growth-lab/api-docs/blob/main/atlas.md. Public, no key, rate
limited to 120 requests/minute. Cite the Atlas and its underlying data when publishing.

Tables written (joinable on iso3, and on hs4 / hs6):

- atlas_products              product_id -> HS code, level, name, natural-resource / green flags
- atlas_country_year          every country: ECI, GDP per capita, total exports/imports
- atlas_country_product_year  in-scope African countries x product x year, one row per
                              product_level: exports and world market share at both levels;
                              RCA, distance, COG and normalized PCI are only published at the
                              4-digit level (they come back null at 6 digits, checked 2026-12).

The API returns ids as strings ("country-404", "product-HS92-5000") but takes the integer
part as arguments; both are mapped through the lookup queries rather than assumed.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

COUNTRY_YEAR_FIELDS = ["year", "eci", "gdppc", "population", "exportValue", "importValue"]
CPY_FIELDS = ["productId", "year", "exportValue", "exportRca", "globalMarketShare", "distance",
              "cog", "normalizedPci"]

Fetch = Callable[[str], dict]


class AtlasError(RuntimeError):
    pass


def atlas_int(value: str | int) -> int:
    """'country-404' -> 404, 'product-HS92-5000' -> 5000, 404 -> 404."""
    return int(str(value).rsplit("-", 1)[-1])


def _camel_to_snake(name: str) -> str:
    out = "".join("_" + c.lower() if c.isupper() else c for c in name)
    return out.lstrip("_")


def batched(items: list, size: int) -> Iterable[list]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


def make_fetch(url: str, cache: Path, *, refresh: bool, pause_s: float) -> Fetch:
    """Return fetch(query) -> GraphQL `data`, with on-disk caching and polite pacing."""

    def fetch(query: str) -> dict:
        payload, cached = http.post_json_cached(url, cache, json_body={"query": query},
                                                refresh=refresh)
        body = payload["body"]
        if body.get("errors"):
            raise AtlasError(f"Atlas GraphQL errors: {body['errors'][:3]}")
        if not cached:
            time.sleep(pause_s)
        return body["data"]

    return fetch


# --- queries ---------------------------------------------------------------------------

def countries_query() -> str:
    return "{ locationCountry { countryId iso3Code nameEn } }"


def products_query(product_class: str, level: int) -> str:
    root = {"HS92": "productHs92", "HS12": "productHs12", "SITC": "productSitc"}[product_class]
    return (f"{{ {root}(productLevel: {level}) "
            "{ productId code nameEn productLevel naturalResource greenProduct } }")


def country_year_query(country_ids: list[int], year_min: int, year_max: int) -> str:
    """One aliased sub-query per country, so a batch costs a single request."""
    fields = " ".join(COUNTRY_YEAR_FIELDS)
    parts = [f"c{cid}: countryYear(countryId: {cid}, yearMin: {year_min}, yearMax: {year_max})"
             f" {{ {fields} }}" for cid in country_ids]
    return "{ " + " ".join(parts) + " }"


def cpy_query(country_id: int, product_class: str, level: int, year_min: int,
              year_max: int) -> str:
    fields = " ".join(CPY_FIELDS)
    return (f"{{ c{country_id}: countryProductYear(countryId: {country_id}, "
            f"productClass: {product_class}, productLevel: {level}, "
            f"yearMin: {year_min}, yearMax: {year_max}) {{ {fields} }} }}")


# --- parsers (pure, unit tested) --------------------------------------------------------

def parse_countries(data: dict) -> pl.DataFrame:
    rows = [{"atlas_country_id": atlas_int(r["countryId"]), "iso3": r.get("iso3Code"),
             "atlas_name": r.get("nameEn")} for r in data["locationCountry"]]
    return pl.DataFrame(rows, schema={"atlas_country_id": pl.Int64, "iso3": pl.Utf8,
                                      "atlas_name": pl.Utf8}).filter(pl.col("iso3").is_not_null())


def parse_products(data: dict, product_class: str) -> pl.DataFrame:
    rows = next(iter(data.values()))
    df = pl.DataFrame(
        [{"product_id": atlas_int(r["productId"]), "code": str(r["code"]), "name": r.get("nameEn"),
          "product_level": r.get("productLevel"), "natural_resource": r.get("naturalResource"),
          "green_product": r.get("greenProduct")} for r in rows],
        schema={"product_id": pl.Int64, "code": pl.Utf8, "name": pl.Utf8,
                "product_level": pl.Int32, "natural_resource": pl.Boolean,
                "green_product": pl.Boolean},
    )
    df = df.with_columns(pl.lit(product_class).alias("product_class"))
    if product_class.startswith("HS"):
        code = pl.col("code")
        return df.with_columns(
            pl.when(pl.col("product_level") == 4).then(code.str.zfill(4)).alias("hs4"),
            pl.when(pl.col("product_level") == 6).then(code.str.zfill(6)).alias("hs6"),
        )
    return df.with_columns(pl.lit(None, dtype=pl.Utf8).alias("hs4"),
                           pl.lit(None, dtype=pl.Utf8).alias("hs6"))


def _alias_rows(data: dict) -> Iterable[tuple[int, dict]]:
    for alias, rows in data.items():
        cid = int(alias.lstrip("c"))
        for r in rows or []:
            yield cid, r


def parse_country_year(data: dict) -> pl.DataFrame:
    rows = [{"atlas_country_id": cid, **{_camel_to_snake(k): r.get(k)
                                         for k in COUNTRY_YEAR_FIELDS}}
            for cid, r in _alias_rows(data)]
    schema = {"atlas_country_id": pl.Int64, "year": pl.Int32, "eci": pl.Float64,
              "gdppc": pl.Float64, "population": pl.Float64, "export_value": pl.Float64,
              "import_value": pl.Float64}
    return pl.DataFrame(rows, schema=schema)


def parse_cpy(data: dict) -> pl.DataFrame:
    rows = []
    for cid, r in _alias_rows(data):
        row = {"atlas_country_id": cid, **{_camel_to_snake(k): r.get(k) for k in CPY_FIELDS}}
        row["product_id"] = atlas_int(row["product_id"])
        rows.append(row)
    schema = {"atlas_country_id": pl.Int64, "product_id": pl.Int64, "year": pl.Int32,
              "export_value": pl.Float64, "export_rca": pl.Float64,
              "global_market_share": pl.Float64, "distance": pl.Float64, "cog": pl.Float64,
              "normalized_pci": pl.Float64}
    return pl.DataFrame(rows, schema=schema)


# --- run --------------------------------------------------------------------------------

def _write(df: pl.DataFrame, table: str) -> Path:
    dest = paths().parquet / table / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("%s -> %s (%d rows)", table, dest, df.height)
    return dest


def run(africa_iso3: list[str], *, refresh: bool = False,
        fetch: Fetch | None = None) -> dict[str, Path]:
    cfg = settings()["atlas"]
    pc = cfg["product_class"]
    levels = [int(lv) for lv in cfg["product_levels"]]
    y0, y1 = int(cfg["year_min"]), int(cfg["year_max"])
    fetch = fetch or make_fetch(cfg["api_url"], paths().raw / "atlas", refresh=refresh,
                                pause_s=float(cfg.get("request_pause_s", 0.6)))

    countries = parse_countries(fetch(countries_query()))
    products = pl.concat([parse_products(fetch(products_query(pc, lv)), pc) for lv in levels])

    cy_parts = [parse_country_year(fetch(country_year_query(ids, y0, y1)))
                for ids in batched(countries["atlas_country_id"].to_list(),
                                   int(cfg.get("country_batch_size", 25)))]
    country_year = pl.concat(cy_parts) if cy_parts else parse_country_year({})
    country_year = country_year.join(countries, on="atlas_country_id", how="left")

    in_scope = countries.filter(pl.col("iso3").is_in(africa_iso3))
    missing = sorted(set(africa_iso3) - set(in_scope["iso3"]))
    if missing:
        log.warning("Atlas has no country id for: %s", ", ".join(missing))
    cpy_parts = [parse_cpy(fetch(cpy_query(cid, pc, lv, y0, y1)))
                 for cid in in_scope["atlas_country_id"].to_list() for lv in levels]
    cpy = pl.concat(cpy_parts) if cpy_parts else parse_cpy({})
    cpy = (cpy.join(countries.select("atlas_country_id", "iso3"), on="atlas_country_id",
                    how="left")
              .join(products.select("product_id", "product_level", "code", "hs4", "hs6"),
                    on="product_id", how="left")
              .with_columns(pl.lit(pc).alias("product_class")))
    unmatched = cpy.filter(pl.col("code").is_null()).height
    if unmatched:
        log.warning("atlas_country_product_year: %d rows with unknown product_id", unmatched)

    return {
        "atlas_products": _write(products, "atlas_products"),
        "atlas_country_year": _write(country_year, "atlas_country_year"),
        "atlas_country_product_year": _write(cpy, "atlas_country_product_year"),
    }
