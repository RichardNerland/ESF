# Product Requirements Document: Africa Export Boom Tree-Search & Slippage DB

> Source: Richard's PRD, posted 2026-12-13 (v1.0). Revised 2026-12-16 (v1.1) after discussion
> with Richard; v1.0 is in git history. For what is built so far and how, see the README and the
> "Implementation status" note at the end.

**Version:** 1.1

**What changed in v1.1**
* The ranking question is now three screens: **big TAM**, **plausible**, **additional** (section 1.1
  and section 5.1). The GiveWell / GiveDirectly-equivalent donation figure stays as a summary
  output of the BOTEC, not the main sorting key.
* The report corpus (Layer 2) is first of all a **price and parameter reality check** on the big
  databases: do the prices and yields that firms actually see match what FAOSTAT and Comtrade
  imply? (section 3.2, section 3.3).
* **DataMint is dropped.** PDF extraction runs in this repo: one Claude sub-agent per report reads
  the PDF text layer and returns cited values, which are machine-checked against the page
  (section 3.2).
* Layer 2 also collects **additionality evidence**: who already does this, where, at what scale
  (section 3.2, section 5.1).

**Target Implementation Team:** Antigravity / Claude Code

**Core Objective:** Replace ad-hoc, LLM-memory-dependent venture ideation with a deterministic ETL pipeline, structured database, and human-in-the-loop (HITL) feedback system that systematically searches for high-impact African industrial, non-food, and novel value-add export booms—and measures paper-to-reality slippage over time.

---

## 1. Problem Statement & System Goals

### 1.1 The question every branch must answer (v1.1)

We are looking for export industries that we could start in an African country, where:

1. **Big TAM.** The world market for the upgraded product is large, and a realistic share of it
   is worth a lot relative to the local economy. A branch that is plausible and additional but
   small is not what we are looking for.
2. **Plausible.** The unit economics work at the prices, yields, costs and frictions that firms
   in the region actually face: feedstock exists within reach, the conversion yield and capex are
   in line with real plants, and there is a comparator country that did it.
3. **Additional.** It is not already happening or about to happen without us. Us starting it
   should change whether, or how soon, the industry exists (the BOTEC's `speedup_years` and
   `attribution_haircut`). Signs that it is not additional: the country already exports the
   upgraded product at scale, several processors already operate, or DFIs and commercial
   investors are already funding it.

The reference for the additionality bar is CGD's work on subsidies to private firms
("To Create More and Better Jobs, Developing Economies Need More and Better Firms", Álvaro S.
González, CGD, 2026-12-10): 21 of 29 recent World Bank private-sector operations it reviewed
failed at least one additionality test. We hold our own branches to a similar test: what does
our involvement add that the market would not do anyway? Firms are also the unit that matters
for jobs, since much of a worker's earnings depends on the employer.

The GiveWell / GiveDirectly-equivalent donation value from the Fellows Ventures BOTEC remains a
summary output (acceptance criterion 3), computed from the same three screens.

Current export-opportunity discovery relies on manual research and rough top-down back-of-the-envelope calculations (BOTECs) with uncalibrated assumptions (e.g., flat 70% domestic value-add, 50% wage distribution, 2.0x spillover).

This system will:

1. **Automate Macro Discovery (Layer 1):** Ingest structured global production, trade, and tariff datasets to generate a comprehensive tree of `(Country × Feedstock × Upgraded Product)` opportunities.
2. **Ground Operational Assumptions (Layer 2):** Extract firm-level unit economics, capex, and friction benchmarks from unstructured impact-investor, DFI, and commodity-board reports into a citation-backed relational store.
3. **Institutionalize the Feedback Loop (Layer 3):** Allow hired domain experts and field fellows to override automated estimates with ground-truth data, logging **paper-to-reality slippage** so priors improve across adjacent branches.

---

## 2. Recommended Technical Architecture

Keep the stack lightweight, reproducible, and git-friendly for a small team:

* **ETL & Data Processing:** Python 3.12+, `Polars` (for fast transformation of bulk CSV/Parquet trade data), `Pydantic` (strict schema validation for LLM-extracted PDF benchmarks).
* **Storage:**
  * **Analytical / Macro Store:** `DuckDB` backed by partitioned `Parquet` files in S3 (or local object storage) for bulk FAOSTAT/Comtrade time series.
  * **Operational / HITL Store:** `PostgreSQL` (with `pgvector` for semantic search over extracted report chunks) for venture nodes, BOTEC parameters, and append-only human markups.
* **Unstructured Extraction:** Document parsing (`PyMuPDF` / `Marker` / `LlamaParse`) + structured LLM extraction with mandatory source provenance (`doc_id`, `page_number`, `verbatim_quote`).
* **Interface:** FastAPI backend + lightweight web UI (Next.js or Streamlit/Retool for v1) for browsing the Top 100 / Tree Search, inspecting BOTECs, and submitting expert/fellow markups.

---

## 3. Data Sources & ETL Specifications

### 3.1 Layer 1: Structured Macro Feeds (Automated Scheduled ETL)

| Source | Endpoint / Package | Key Indicators to Ingest | Refresh Cadence |
| --- | --- | --- | --- |
| **FAOSTAT** | Bulk Download API (`https://bulks-faostat.fao.org/production`) or `faostat` PyPI v2.0.1 | Crop/livestock production (tonnes), area harvested, yield, forestry production, producer prices across all 54 African countries. | Quarterly |
| **UN Comtrade** | v1 API (`https://comtradeapi.un.org/public/v1` via `comtradeapicall==1.4.0`; requires subscription key for bulk) | Bilateral & global exports/imports at **HS6** granularity (value USD, net weight kg, derived unit value $/MT). | Quarterly |
| **WTO Timeseries** | WTO API Portal (`https://apiportal.wto.org/`) | Bound, applied MFN, and preferential tariffs (EU, US, China, AfCFTA) + non-tariff measures by HS6. | Semi-Annual |
| **World Bank WDI** | World Bank REST API | `NY.GDP.PCAP.CD` (Per Capita GDP), electricity access/cost, logistics performance index (LPI). | Annual |

**Entity Resolution Requirement:** Build a canonical `dim_geography` table mapping `ISO-3` ↔ `UN M49` (Comtrade) ↔ `FAO Area Code`, and a `dim_product_crosswalk` table mapping `FAO Item Codes` ↔ `HS6 Codes` ↔ `Custom Niche-Split IDs` (for products lumped into generic HS6 buckets, e.g., freeze-dried lychee or cocoa-log carbon burial).

### 3.2 Layer 2: Unstructured Operational Corpus (Document ETL)

Build an ingestion pipeline that watches an S3 bucket / Drive folder of PDFs and extracts structured operational benchmarks:

* **Impact Investor & Agribusiness Benchmarks:** IDH Farmfit Intelligence (SDM case studies), Gatsby Africa (forestry/agro-processing playbooks), AgDevCo (annual impact/portfolio reports), CASA (FCDO/TechnoServe briefs), Aceli Africa (agri-SME lending/NPL benchmarks), CSAF / ISF Advisors.
* **Government & DFI Blueprints:** AfDB Special Agro-Industrial Processing Zones (SAPZ) feasibility studies, BII/IFC project disclosures.
* **Comparator Boom Playbooks:** Malaysia MTIB (rubberwood), Brazil Embrapa/APEX, Vietnam/India cashew/CNSL reports, Sri Lanka/Philippines coconut activated carbon reports.

**Purpose (v1.1).** The corpus is not mainly for filling BOTEC cells one by one. It answers two
questions the big databases cannot:

1. **Are the database prices the relevant prices?** Farmgate prices, processor prices, FOB prices
   and conversion yields quoted by real firms are compared with FAOSTAT producer prices and
   Comtrade unit values for the same country, product and year (section 3.3). Large, systematic
   gaps change the TAM and plausibility screens.
2. **What do real operations look like?** Plant capex, working capital, losses, energy, labour
   share and domestic value-add share from real ventures, and who already operates where (for
   the additionality screen).

**Extraction method (v1.1, replaces DataMint).** Extraction runs in this repo, with no external
service: one Claude sub-agent per report reads the PDF text layer (`pdftotext`, plain and
`-layout`) against the codebook (`seeds/benchmark_codebook.yaml` plus its "Conventions"), and
returns one row per value. Every quote is then machine-checked against its page. Image-only
pages and unlabelled charts are listed for a later visual pass, not guessed. The first run
covered all 99 public IDH Farmfit SDM case reports (1,052 values, PR #7).

**Extraction Rule:** Every extracted numeric parameter (e.g., *farmer payout share*, *kiln capex*, *working capital days*, *post-harvest loss %*) MUST store `source_doc_id`, `page_num`, `extraction_confidence`, and `verbatim_quote`. Uncited numbers are rejected by Pydantic validation.

### 3.3 Price reconciliation (v1.1)

A table `price_reconciliation`, one row per extracted price, joined on country, product
(through `dim_product_crosswalk`) and year (± 1 year):

* the report value (farmgate, processor or FOB price in USD/t), with its citation;
* the FAOSTAT producer price for the same item, country and year (PP domain);
* the Comtrade export unit value for the matching HS6 (own report or mirror);
* the ratio of the report value to each database value, and a flag when it is outside a
  configurable band (default 0.5x to 2x).

Summaries by commodity and region say which database prices are usable as-is, which need a
correction factor, and which need replacing. Report values that are modelled or scenario
(`basis`) are kept but summarized separately from observed ones.

---

## 4. Core Database Schema

### 4.1 `venture_nodes` (The Tree-Search Unit of Analysis)

Represents a specific branch in the export-boom search tree:

* `node_id` (UUID, PK)
* `country_iso3` (TEXT)
* `feedstock_id` (FK → `dim_product_crosswalk` — e.g., *Replanted Rubber Trees*, *Cashew Shells*)
* `conversion_process` (TEXT — e.g., *Kiln-dried sawn timber*, *CNSL extraction*, *TSB biomass burial*)
* `target_hs6_or_niche_id` (FK → `dim_product_crosswalk`)
* `comparator_country_iso3` (TEXT — e.g., `MYS` for Côte d'Ivoire rubberwood)
* `status` (ENUM: `auto_generated`, `pruned`, `under_review`, `active_fellow_venture`, `killed`)
* `paper_boom_score` (FLOAT)
* `reality_adjusted_score` (FLOAT)

### 4.2 `botec_parameters` (Current Effective Model Inputs)

Combines the existing Fellows Ventures Impact BOTEC with the 7 operational screening inputs:

| Group | Fields |
| --- | --- |
| **Macro & Welfare (Existing BOTEC)** | `annual_exports_usd`, `gdp_per_capita_usd`, `speedup_years`, `domestic_va_share`, `attribution_haircut`, `additional_haircut`, `wage_dist_multiplier`, `industrial_spillover_multiplier`, `gw_equiv_donation_usd`, `gd_equiv_donation_usd` |
| **Operational Screening (New 7 Inputs)** | `feedstock_tonnes_100km_radius`, `value_density_usd_per_mt`, `mes_capex_usd`, `energy_kwh_per_mt`, `working_capital_days`, `cert_compliance_cost_usd`, `cert_time_months`, `stepping_stone_hs6_list` (JSONB) |
| **Provenance** | `value_source` (ENUM: `macro_etl`, `pdf_benchmark`, `expert_markup`, `fellow_field_data`), `source_ref_id` |

### 4.3 `human_markups` (Append-Only Audit & Slippage Log)

Never overwrite raw ETL values. All human feedback is stored as versioned overrides:

* `markup_id` (UUID, PK)
* `node_id` (FK → `venture_nodes`)
* `parameter_name` (TEXT — exact column in `botec_parameters`)
* `prior_value` (FLOAT / JSONB)
* `override_value` (FLOAT / JSONB)
* `slippage_delta_pct` (GENERATED COLUMN: `(override_value - prior_value) / prior_value`)
* `author_id` (TEXT) & `author_role` (ENUM: `internal_team`, `hired_domain_expert`, `field_fellow`)
* `confidence_tier` (ENUM: `low_estimate`, `industry_benchmark`, `verified_quote_or_invoice`)
* `rationale_notes` (TEXT)
* `evidence_attachment_url` (TEXT — e.g., local freight quote, factory P&L)
* `created_at` (TIMESTAMP)

---

## 5. Tree-Search & Pruning Engine

### 5.1 The three screens per branch (v1.1)

Each `venture_node` carries, with sources:

* **TAM:** world import value of the target HS6 or niche product (Comtrade), its growth, the
  realistic capture value (current capped-headroom logic), and that value relative to the
  country's GDP and GDP per capita.
* **Plausibility:** feedstock base, conversion yield, capex per tonne of capacity, working
  capital, value density against inland freight, and the price check from section 3.3. Each
  input shows whether it comes from the database, a report benchmark or a markup.
* **Additionality:** current exports of the upgraded product from the country (own and mirror),
  number of known processors or exporters in the country, recent DFI or investor deals in the
  same value chain, and comparator-country entry history. Scored low / medium / high, with the
  evidence listed.

Ranking sorts by TAM within branches that pass plausibility and are not low on additionality.

Implement a deterministic Python scoring module (`engine/tree_search.py`) that runs nightly or on-demand:

1. **Candidate Generation:** Cross-join African countries with high raw feedstock output (FAOSTAT/USGS) against known industrial/non-food/novel conversion pathways (`conversion_templates` table).
2. **Automated Pruning Rules (Configurable):**
   * *Feedstock Threshold:* Country must hold a meaningful raw feedstock base (or regional cluster) and `< 2%` global export share in the upgraded HS6 product.
   * *Value-Density Filter:* Flag branches where upgraded FOB unit value is too low relative to inland freight distance to the nearest port.
3. **Niche-Split Workflow:** Provide an API endpoint (`POST /nodes/split`) allowing analysts to spin a custom sub-product out of a generic HS6 bucket (e.g., splitting *Cocoa-log TSB Carbon Credits* out of raw cocoa) while inheriting country-level macro priors.

---

## 6. Human-in-the-Loop (HITL) Feedback Loop

To ensure the database gets smarter as experts and fellows contribute:

1. **Resolution Hierarchy (Effective Value View):** A materialized view `v_effective_botec` resolves each parameter in strict priority order:
   `fellow_field_data (verified)` > `hired_domain_expert` > `internal_team` > `pdf_benchmark` > `macro_etl`.
2. **Slippage Propagation (Prior Updating):**
   * Track average `slippage_delta_pct` grouped by `(region, conversion_process, parameter_name)`.
   * Example: If three fellows in West Africa log that actual `working_capital_days` for tree-crop aggregation is 45% higher than IDH/Aceli PDF benchmarks, the system flags a **Suggested Prior Adjustment** for all unreviewed West African tree-crop nodes (requiring one-click human approval before applying).
3. **Expert Review Queue:** Auto-generate a prioritized queue of high-`paper_boom_score` / low-`confidence_tier` nodes to assign to hired domain experts, maximizing information gain per consulting dollar.

---

## 7. Phased Delivery Roadmap

* **Phase 1 — Macro ETL & DuckDB Core (Week 1–2):** Build automated ingestion scripts for FAOSTAT Bulk, UN Comtrade v1, WTO, and World Bank WDI; build `dim_geography` and `dim_product_crosswalk`; output clean Parquet tables and baseline "Paper Boom" rankings.
* **Phase 2 — Unstructured Report ETL (Week 3):** Build the PDF ingestion + Pydantic structured extraction pipeline with citation provenance; seed with 15–20 initial reports (IDH Farmfit, Gatsby Forestry, AgDevCo, Aceli, 2–3 AfDB SAPZ studies, Malaysia MTIB). *v1.1:* in-repo sub-agent extraction instead of DataMint; add the price reconciliation (section 3.3) and additionality evidence; prioritize sources that cover processing capex, energy, labour share and domestic value-add, which the IDH corpus barely covers.
* **Phase 3 — Tree-Search Engine & BOTEC Calculator (Week 4):** Implement the `venture_nodes` generator, pruning rules, and automated BOTEC calculator matching the exact math of the `20261203 Fellows ventures impact BOTEC` spreadsheet plus the 7 operational inputs.
* **Phase 4 — HITL Markup API, UI & Slippage Analytics (Week 5–6):** Build the `human_markups` append-only table, `v_effective_botec` resolution view, a clean review UI for experts/fellows to log overrides and upload field quotes, and a slippage dashboard showing paper vs. reality deltas.

---

## 8. Acceptance Criteria for Engineering Handoff

* [ ] Running `make etl-macro` reproducibly pulls and normalizes FAOSTAT + Comtrade HS6 data into DuckDB/Parquet with zero manual steps.
* [ ] Every PDF-extracted benchmark in Postgres links to an exact `doc_id`, `page_number`, and `verbatim_quote`.
* [ ] Exporting any `venture_node` reproduces the exact GiveWell / GiveDirectly equivalent donation math from the Fellows Ventures BOTEC alongside the 7 operational screening metrics.
* [ ] Submitting a human markup via API/UI updates `v_effective_botec` immediately without mutating the underlying ETL baseline, and computes `slippage_delta_pct`.

---

## Implementation status (as of 2026-12-17)

Not part of the original PRD; kept short so other agents know where things stand.

* **Phase 1:** done (PRs #1, #3, #4; Growth Lab Atlas loader in #2). `make etl-macro`. API limits and
  pagination rules: `.claude/skills/esf-data-apis/`.
* **Phase 2:** schema, codebook and loader merged (#5). DataMint is dropped (v1.1): extraction
  runs through Claude sub-agents, and the loader reads their CSV from
  `data/raw/agent_extraction/` (#7). The first corpus, 99 IDH Farmfit SDM case reports, gave
  1,052 values (916 accepted by the loader). The Gatsby PDF collector is in #6. PDFs are never
  committed (the repo is public). Price reconciliation and additionality evidence: not started.
* **Phase 3:** not started. It needs the `20261203 Fellows ventures impact BOTEC` spreadsheet,
  which is not in the repo.
* **Phase 4:** not started.
