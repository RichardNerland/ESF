"""Build data/esf.duckdb: one view per Parquet table, plus a few convenience views."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

from esf.config import paths

log = logging.getLogger(__name__)

TABLES = {
    "fao_production": "fao_production/**/*.parquet",
    "fao_items": "fao_items/**/*.parquet",
    "comtrade_hs6": "comtrade_hs6/*.parquet",
    "wdi": "wdi/*.parquet",
    "wto_tariffs": "wto_tariffs/*.parquet",
    "atlas_products": "atlas_products/*.parquet",
    "atlas_country_year": "atlas_country_year/*.parquet",
    "atlas_country_product_year": "atlas_country_product_year/*.parquet",
    "dim_geography": "dim_geography/*.parquet",
    "dim_product_crosswalk": "dim_product_crosswalk/*.parquet",
    "conversion_templates": "conversion_templates/*.parquet",
    "paper_boom_candidates": "paper_boom_candidates/*.parquet",
    "report_documents": "report_documents/*.parquet",
    "extracted_benchmarks": "extracted_benchmarks/*.parquet",
    "benchmark_rejects": "benchmark_rejects/*.parquet",
    "known_operators": "known_operators/*.parquet",
    "known_operator_rejects": "known_operator_rejects/*.parquet",
    "branch_additionality": "branch_additionality/*.parquet",
    "benchmark_aliases": "benchmark_aliases/*.parquet",
    "price_reconciliation": "price_reconciliation/*.parquet",
}

EXTRA_VIEWS = {
    "v_africa_production": """
        SELECT g.iso3, g.short_name, f.dataset, f.item_code, f.item, f.element, f.year,
               f.unit, f.value
        FROM fao_production f JOIN dim_geography g USING (fao_area_code)
        WHERE g.is_africa_in_scope
    """,
    "v_africa_atlas_complexity": """
        SELECT g.iso3, g.short_name, a.product_class, a.product_level, a.code, a.hs4, a.hs6,
               p.name AS product,
               a.year, a.export_value, a.export_rca, a.global_market_share, a.distance,
               a.cog, a.normalized_pci
        FROM atlas_country_product_year a
        JOIN dim_geography g USING (iso3)
        LEFT JOIN atlas_products p USING (product_id)
        WHERE g.is_africa_in_scope
    """,
    "v_benchmarks_mapped": """
        SELECT b.*, a.fao_item_code, a.fao_item, a.price_form, a.hs6 AS commodity_hs6,
               a.product_id AS commodity_product_id
        FROM extracted_benchmarks b
        LEFT JOIN benchmark_aliases a
          ON a.commodity_text = lower(regexp_replace(trim(b.commodity), '\\s+', ' ', 'g'))
    """,
    "v_paper_boom_top": """
        SELECT * FROM paper_boom_candidates WHERE rank IS NOT NULL ORDER BY rank
    """,
}


def build(db_path: Path | None = None) -> Path:
    p = paths()
    db_path = db_path or p.duckdb
    con = duckdb.connect(str(db_path))
    try:
        built = []
        for name, glob in TABLES.items():
            pattern = p.parquet / glob
            if not list(p.parquet.glob(glob)):
                log.warning("warehouse: no files for %s, skipping", name)
                continue
            hive = "true" if "**" in glob else "false"
            con.execute(
                f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM "
                f"read_parquet('{pattern.as_posix()}', hive_partitioning={hive})"
            )
            built.append(name)
        for name, sql in EXTRA_VIEWS.items():
            try:
                con.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
                built.append(name)
            except duckdb.Error as exc:
                log.warning("warehouse: view %s not built (%s)", name, exc)
        log.info("DuckDB %s: %s", db_path, ", ".join(built))
    finally:
        con.close()
    return db_path
