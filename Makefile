.PHONY: setup etl-macro etl-reports additionality codebook benchmarks faostat dims comtrade wdi wto atlas rank warehouse refresh test lint clean aliases reconcile

UV ?= uv
ESF = $(UV) run esf

setup:
	$(UV) sync

## Phase 1: pull and normalize FAOSTAT + Comtrade + WDI (+ WTO if keyed), build dims,
## rank paper booms and (re)build data/esf.duckdb. Raw downloads are cached in data/raw.
etl-macro: setup
	$(ESF) etl-macro

faostat dims comtrade wdi wto atlas rank warehouse: setup
	$(ESF) $@

## Phase 2: render the codebook, then load sub-agent extraction CSVs / manual benchmarks
## from data/raw/agent_extraction/ and seeds/manual_benchmarks.csv, validate provenance,
## rebuild DuckDB. Extraction itself: tools/extraction/extract_brief.md.
etl-reports: setup
	$(ESF) codebook
	$(ESF) benchmarks
	$(ESF) aliases
	$(ESF) warehouse

## Price reconciliation (needs etl-macro and etl-reports): report prices vs FAOSTAT and
## Comtrade; writes reports/price_reconciliation_summary.csv.
reconcile: setup
	$(ESF) comtrade-benchmarks
	$(ESF) reconcile
	$(ESF) warehouse

codebook benchmarks aliases: setup
	$(ESF) $@

## Additionality screen v0 (needs etl-macro; uses operators named in reports if loaded):
## writes reports/additionality_top100.csv.
additionality: setup
	$(ESF) operators
	$(ESF) additionality
	$(ESF) warehouse

## Same as etl-macro but ignores cached downloads (scheduled quarterly refresh).
refresh: setup
	$(ESF) etl-macro --refresh

test:
	$(UV) run pytest -q

lint:
	$(UV) run ruff check esf tests tools

clean:
	rm -rf data/parquet data/esf.duckdb data/outputs
