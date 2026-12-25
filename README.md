# ESF: Africa export-boom tree search & slippage DB

A deterministic pipeline that searches for high-impact African industrial, non-food and novel
value-add export booms, `(country × feedstock × upgraded product)`, and, in later phases,
tracks how far "paper" estimates slip once experts and field fellows check them.

This repo currently implements **Phase 1: macro ETL and the DuckDB core**.

## Quick start

```bash
make etl-macro          # needs uv (https://docs.astral.sh/uv/) and Python 3.12+
duckdb data/esf.duckdb "select * from v_paper_boom_top limit 20"
```

`make etl-macro` downloads, normalizes and ranks with no manual steps. Raw downloads are
cached under `data/raw/`, so a rerun is offline and reproducible; `make refresh` ignores the
cache (use it for the quarterly refresh). The top 100 ranked branches are also written to
`reports/paper_boom_top100.csv`, which is committed so ranking changes show up in diffs.

Optional keys go in `.env` (see `.env.example`); nothing else needs configuring:

| Variable | Effect when set | Without it |
| --- | --- | --- |
| `COMTRADE_API_KEY` | Full pull of every HS6 code: every reporter's exports plus mirror imports from the 54 African states (~330 calls for 2 years, ~45 min, resumable from cache) | Public preview endpoint, crosswalk HS6 codes only (500 rows and one year per call) |
| `WTO_API_KEY` | MFN tariffs for every economy, plus the lowest preferential tariff African exporters get in the EU, US, China, UK, Japan and India | WTO step is skipped with a warning |

## What Phase 1 builds

| Table (Parquet + DuckDB view) | Source | Notes |
| --- | --- | --- |
| `fao_production` | FAOSTAT bulk: QCL crops/livestock, FO forestry, PP producer prices | All countries (world totals needed), years ≥ 2000 |
| `comtrade_hs6` | UN Comtrade v1 | Reported exports to World + mirror imports from the 54 African states. Every HS6 with a key (~2M rows for 2022–23), crosswalk codes without |
| `wdi` | World Bank API | GDP per capita, GDP, population, electricity access, LPI, exports |
| `wto_tariffs` | WTO Timeseries API | `HS_A_0010` MFN and `HS_P_0070` lowest preferential duty by HS6, 2015 on; needs `WTO_API_KEY`. Non-ad-valorem duties come back empty |
| `atlas_products`, `atlas_country_year`, `atlas_country_product_year` | Harvard Growth Lab Atlas of Economic Complexity GraphQL API (public, no key) | Country ECI and GDP per capita for all countries; for the 54 African states, exports and world market share per HS12 product at 6 digits, plus RCA, distance, COG and normalized PCI at 4 digits (the Atlas only publishes those at 4 digits). 2015–2024. Needs `atlas.hks.harvard.edu` on the network allowlist; the step is skipped with a warning inside `etl-macro` if it can't be reached. View `v_africa_atlas_complexity` joins it to `dim_geography`. |
| `dim_geography` | UN M49 page + Comtrade reporters + FAOSTAT area codes + `seeds/african_countries.csv` | ISO-3 ↔ M49 ↔ Comtrade code ↔ FAO area code. Comtrade codes differ from M49 for a few countries (USA 842, FRA 251, IND 699). |
| `dim_product_crosswalk` | `seeds/product_crosswalk.csv` | FAO item ↔ HS6 ↔ niche-split ids, Pydantic-validated and checked against the Comtrade HS and FAOSTAT item lists |
| `conversion_templates` | `seeds/conversion_templates.csv` | Feedstock → process → target product, with yield and comparator country |
| `paper_boom_candidates` | computed | One row per African country × template, with prune reasons, a stable `node_id` and the interim score |

### Interim paper-boom score

Phase 3 will swap this for the Fellows Ventures BOTEC math. Until then
(`esf/rankings/paper_boom.py`):

```
potential_usd    = feedstock_t × processing_share × yield × world unit value ($/t)
capped_usd       = min(potential_usd, market_capture_cap × world exports of target HS6)
headroom_usd     = max(0, capped_usd − current exports of target HS6)
paper_boom_score = headroom_usd / GDP per capita
```

The score is "how many average local annual incomes the untapped export headroom is worth".
Tariff columns (`mfn_eu_pct`, `mfn_usa_pct`, `mfn_chn_pct`, `best_pref_major_markets_pct`) are
shown alongside it but don't enter the score yet.

Pruning (config in `config/pipeline.yaml`): feedstock below a minimum tonnage, current share of
world exports of the target product of 2% or more (as in the PRD), target unit value below a
value-density floor, or missing GDP / market data. Pruned rows are kept, with their reasons.

Current exports use the country's own Comtrade report when one exists. Otherwise they use the
mirror: what other countries report importing from it, scaled from CIF to FOB.

### Assumptions that are guesses

Each one is marked `GUESS` in `config/pipeline.yaml`, or `guess` in the seed CSVs:
`processing_share` 0.5, `market_capture_cap` 0.25, CIF→FOB 0.94, wood density 0.65 t/m³,
pruning thresholds, every template yield, and several HS mappings for lumpy buckets (shea
butter in 1515.90, CNSL, rubberwood sawn timber, freeze-dried lychee). Phase 2 benchmarks and
Phase 4 markups are meant to replace them.

### Known gaps

- Electricity cost is not in WDI; the inland distance to port for the value-density rule isn't sourced yet.
- Free Comtrade keys cap each call at 100k rows; oversized queries are split automatically, and
  the free tier's daily call quota (about 500) only just covers a cold full pull.
- The rubberwood templates use natural-rubber output as a proxy for replanting volumes.
- FAOSTAT does not split lychee out of "other tropical fruits"; the cocoa-log carbon-burial
  branch has no HS market and is kept as `needs_manual_market`.

## Layout

```
forecaster/              estimates uncertain prices and costs with Claude, with tests against Inkling and simple models (own README and environment)
config/pipeline.yaml     years, endpoints, scoring and pruning parameters
seeds/                   analyst-editable CSVs: African countries, product crosswalk, templates
esf/etl/                 faostat, comtrade, wdi, wto, references (M49, Comtrade code lists)
esf/dims/                dim_geography, dim_product_crosswalk (+ Pydantic validation)
esf/rankings/            Phase 1 paper-boom baseline
esf/warehouse.py         builds data/esf.duckdb views over Parquet
esf/engine/              Phase 3: tree search + BOTEC calculator (stub)
esf/extraction/          Phase 2: benchmark codebook, validation and loading
tools/extraction/        Phase 2: sub-agent extraction brief and quote checker
esf/api/                 Phase 4: FastAPI HITL markups + UI (stub)
db/postgres/             Phase 2-4 operational store migrations (stub)
reports/                 committed snapshot of the top-100 ranking
tests/                   offline unit tests (`make test`)
```

## Phase 2: report benchmarks

PDF extraction runs through Claude sub-agents, one per report, inside this repo (DataMint was
tried and dropped). The reports mainly serve as a reality check on database prices and as
evidence for the plausibility and additionality screens (`docs/PRD.md` v1.1).

- **Codebook:** `seeds/benchmark_codebook.yaml` lists the benchmark variables from the PRD,
  plus capex per tonne, yields, prices, jobs and lending rates, and the binding conventions for
  judgement calls. `make codebook` renders it to `data/outputs/codebook.md`.
- **Extraction:** give each sub-agent `tools/extraction/extract_brief.md` with one PDF. It
  reads the `pdftotext` text layer (plain and `-layout`), writes one CSV per report to
  `data/raw/agent_extraction/`, and checks every quote against its page with
  `tools/extraction/verify_quotes.py` before handing back. Image-only pages and unlabelled
  charts are listed, not guessed.
- **Collecting PDFs:** `uv run esf collect` pulls every PDF in Gatsby Africa's media library
  into `data/raw/reports/gatsby/` (gitignored), screens out job packs and RFPs, dedupes by
  SHA-256 and flags a value-chain shortlist (`priority`). The registry is the
  `report_collection` table and feeds `report_documents`.
- **Document registry:** `seeds/report_documents.csv` records each report's `doc_id`,
  publisher, URL and local PDF file name. Extraction CSVs may cite the file name; the loader
  resolves it to the `doc_id`.
- **Loading:** `make etl-reports`. It reads `data/raw/agent_extraction/*.csv` (columns mapped
  in `config/pipeline.yaml` → `agent_extraction.columns`) and team-entered values in
  `seeds/manual_benchmarks.csv`.
- **Validation:** `esf/extraction/schema.py` rejects any value that is missing a document,
  page number or verbatim quote containing a number. It also rejects values with the wrong
  unit, values outside the variable's sane range, and unknown documents. Rejected rows go to
  `benchmark_rejects` with the reason. A year range such as "2015-2016" loads as its start year,
  with the original text in `data_period`.
- **Quote check:** when the PDF is in `data/raw/reports/`, the loader also checks each quote
  against its stated page with PyMuPDF (`quote_on_stated_page`, `quote_found_on_pages`). Table
  rows can fail this check while passing `verify_quotes.py`, which also reads the `-layout` text.
- **Never committed:** PDFs and extraction CSVs (they carry verbatim quotes; the repo is public).
- **Postgres:** the matching tables are in `db/postgres/001_phase2_benchmarks.sql`.

## API limits

Each data API's rate limits, row caps, quotas and pagination rules are documented in
`.claude/skills/esf-data-apis/`. They are enforced in `esf/http.py`, using `api_limits` in
`config/pipeline.yaml`:
- Network calls are paced per host and counted against a daily budget.
- A call that hits a quota stops the run with exit code 3. Rerunning resumes from the cache.
- Any response that fills a page is split, or fails loudly, rather than leaving a silent gap.

## Individual steps

`uv run esf <step>`, where step is one of `faostat`, `dims`, `comtrade`, `wdi`, `wto`, `rank` or
`warehouse`. The order matters on a fresh checkout: `faostat` → `dims` → the rest. `etl-macro`
runs them in order.
