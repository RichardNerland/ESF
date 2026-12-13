.PHONY: setup etl-macro faostat dims comtrade wdi wto atlas rank warehouse refresh test lint clean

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

## Same as etl-macro but ignores cached downloads (scheduled quarterly refresh).
refresh: setup
	$(ESF) etl-macro --refresh

test:
	$(UV) run pytest -q

lint:
	$(UV) run ruff check esf tests

clean:
	rm -rf data/parquet data/esf.duckdb data/outputs
