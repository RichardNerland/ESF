"""Command line entry point: `esf <step>` or `esf etl-macro` for the whole Phase 1 run."""

from __future__ import annotations

import argparse
import logging
import sys

import polars as pl

from esf.config import paths

log = logging.getLogger("esf")


def _write(df: pl.DataFrame, table: str) -> None:
    dest = paths().parquet / table / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    log.info("%s -> %s (%d rows)", table, dest, df.height)


def step_faostat(args) -> None:
    from esf.etl import faostat
    faostat.run(refresh=args.refresh)


def step_dims(args) -> None:
    from esf.dims import geography, product_crosswalk
    from esf.etl import faostat, references

    m49 = references.fetch_m49(refresh=args.refresh)
    reporters = references.fetch_comtrade_reporters(refresh=args.refresh)
    fao_areas = faostat.area_codes()
    geo = geography.build(m49, reporters, fao_areas)
    problems = geography.validate(geo)
    for p in problems:
        log.warning("dim_geography: %s", p)
    _write(geo, "dim_geography")

    products = product_crosswalk.load_products()
    templates = product_crosswalk.load_templates(products)
    hs_ref = references.fetch_comtrade_hs(refresh=args.refresh)
    fao_items_path = paths().parquet / "fao_items"
    fao_items = (pl.read_parquet(fao_items_path / "**" / "*.parquet", hive_partitioning=True)
                 if fao_items_path.exists() else None)
    for w in product_crosswalk.check_against_references(products, hs_ref, fao_items):
        log.warning("dim_product_crosswalk: %s", w)
    _write(products, "dim_product_crosswalk")
    _write(templates, "conversion_templates")


def step_comtrade(args) -> None:
    from esf.dims import product_crosswalk
    from esf.etl import comtrade

    geo = pl.read_parquet(paths().parquet / "dim_geography" / "data.parquet")
    products = pl.read_parquet(paths().parquet / "dim_product_crosswalk" / "data.parquet")
    partners = geo.filter("is_africa_in_scope")["comtrade_code"].drop_nulls().to_list()
    reporters = geo["comtrade_code"].drop_nulls().to_list()
    comtrade.run(product_crosswalk.all_hs6(products), partners, refresh=args.refresh,
                 reporter_codes=reporters)


def step_wdi(args) -> None:
    from esf.etl import wdi
    wdi.run(refresh=args.refresh)


def step_wto(args) -> None:
    from esf.dims import product_crosswalk
    from esf.etl import wto
    products = pl.read_parquet(paths().parquet / "dim_product_crosswalk" / "data.parquet")
    geo = pl.read_parquet(paths().parquet / "dim_geography" / "data.parquet")
    african = geo.filter("is_africa_in_scope")["iso3"].to_list()
    wto.run(product_crosswalk.all_hs6(products), refresh=args.refresh, african_iso3=african)


def step_atlas(args) -> None:
    from esf.etl import atlas
    geo = pl.read_parquet(paths().parquet / "dim_geography" / "data.parquet")
    try:
        atlas.run(geo.filter("is_africa_in_scope")["iso3"].to_list(), refresh=args.refresh)
    except Exception as exc:  # network/API drift should not sink the rest of the macro run
        if args.step == "atlas":
            raise
        log.warning("atlas step skipped: %s", exc)


def step_dfi(args) -> None:
    from esf.etl import dfi
    dfi.run(refresh=args.refresh)


def step_backtest_attempts(args) -> None:
    from esf.backtest import attempts
    attempts.run()


def step_atlas_history(args) -> None:
    from esf.etl import atlas_history
    atlas_history.run(refresh=args.refresh)


def step_long_run(args) -> None:
    from esf.etl import long_run
    long_run.run(refresh=args.refresh)


def step_booms(args) -> None:
    from esf.backtest import booms
    booms.run()


def step_prospects(args) -> None:
    from esf.backtest import prospects
    prospects.run()


def step_backtest_all(args) -> None:
    from esf.backtest import all_products
    all_products.run()


def step_backtest_site(args) -> None:
    from esf.backtest import site
    site.run()


def step_rank(args) -> None:
    from esf.rankings import paper_boom
    paper_boom.run()


def step_warehouse(args) -> None:
    from esf import warehouse
    warehouse.build()


def step_codebook(args) -> None:
    from esf.extraction import codebook
    log.info("codebook -> %s", codebook.write())


def step_operators(args) -> None:
    from esf.extraction import operators
    operators.run()


def step_additionality(args) -> None:
    from esf.rankings import additionality
    additionality.run()


def step_benchmarks(args) -> None:
    from esf.extraction import benchmarks
    benchmarks.run()


def step_comtrade_benchmarks(args) -> None:
    """Older Comtrade years for the HS6 codes report prices map to (benchmark_aliases)."""
    from esf.config import settings
    from esf.etl import comtrade

    geo = pl.read_parquet(paths().parquet / "dim_geography" / "data.parquet")
    partners = geo.filter("is_africa_in_scope")["comtrade_code"].drop_nulls().to_list()
    hs6 = sorted(pl.read_parquet(paths().parquet / "benchmark_aliases" / "data.parquet")["hs6"]
                 .drop_nulls().unique().to_list())
    years = settings()["price_reconciliation"]["comtrade_years"]
    comtrade.run_targeted(hs6, years, partners, "comtrade_benchmark_hs6", refresh=args.refresh)


def step_reconcile(args) -> None:
    from esf.extraction import reconcile
    reconcile.run()


def step_aliases(args) -> None:
    from esf.extraction import aliases
    df = aliases.load()
    _write(df, "benchmark_aliases")
    bench = paths().parquet / "extracted_benchmarks" / "data.parquet"
    if bench.exists():
        for form, n in aliases.coverage(pl.read_parquet(bench), df).iter_rows():
            log.info("benchmark commodities: %-12s %d", form, n)


def step_collect(args) -> None:
    from esf.config import settings
    from esf.extraction import collect
    for source in settings()["report_sources"]:
        collect.collect(source, refresh=args.refresh)


STEPS = {
    "faostat": step_faostat,
    "dims": step_dims,
    "comtrade": step_comtrade,
    "wdi": step_wdi,
    "wto": step_wto,
    "atlas": step_atlas,
    "dfi": step_dfi,
    "backtest-attempts": step_backtest_attempts,
    "atlas-history": step_atlas_history,
    "backtest-all": step_backtest_all,
    "long-run": step_long_run,
    "booms": step_booms,
    "prospects": step_prospects,
    "backtest-site": step_backtest_site,
    "rank": step_rank,
    "warehouse": step_warehouse,
    "codebook": step_codebook,
    "collect": step_collect,
    "benchmarks": step_benchmarks,
    "operators": step_operators,
    "additionality": step_additionality,
    "aliases": step_aliases,
    "comtrade-benchmarks": step_comtrade_benchmarks,
    "reconcile": step_reconcile,
}
MACRO_ORDER = [
    "faostat", "dims", "comtrade", "wdi", "wto", "atlas", "rank", "warehouse",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="esf")
    parser.add_argument("step", choices=[*STEPS, "etl-macro"])
    parser.add_argument("--refresh", action="store_true",
                        help="ignore cached raw downloads and fetch again")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from esf import http
    from esf.config import settings
    http.configure(settings().get("api_limits"), paths().raw / "_call_ledger")
    steps = MACRO_ORDER if args.step == "etl-macro" else [args.step]
    for name in steps:
        log.info("== %s", name)
        try:
            STEPS[name](args)
        except http.QuotaExceeded as exc:
            log.error("%s stopped: %s", name, exc)
            log.error("Everything fetched so far is cached; rerun the same command to resume.")
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
