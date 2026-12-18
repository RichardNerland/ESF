# Agent runbook: unattended work sessions

How an agent (Claude Code) works on this repo without Richard watching, for example overnight.
Read `docs/PRD.md` (v1.2) first: the goal is to find branches that have a **big TAM**, are
**plausible** and are **additional** (PRD section 1.1).

## Rules

- **Branches and PRs only.** Richard has authorized pushing branches and opening PRs on
  `RichardNerland/ESF` without asking (2026-12-16). Each task below gets its own branch
  `claude/<topic>` and its own PR against `main`. Never merge, never push to `main`, never force-push a branch someone else
  opened. Stack a PR on another one only when it truly depends on it, and say so in its body.
- **The repo is public.** Never commit PDFs, extracted CSVs with verbatim quotes, `.env`, or
  anything under `data/`. Committed outputs are code, seeds, docs and summary tables without
  quotes.
- **APIs:** read `.claude/skills/esf-data-apis/SKILL.md` before any pull. Keys only from `.env`.
  A quota stop (exit code 3) ends that task for the session: record it and move on.
- **Publishers' sites:** download only public PDFs, one request at a time, at least 2 s apart,
  and respect robots.txt. Don't fill in forms, log in, or go around paywalls.
- **Checks:** `make test` and `make lint` pass before every push. New logic gets tests (see the
  user's CLAUDE.md: deterministic, little mocking).
- **Don't guess numbers.** A value without a page and a verbatim quote is not recorded. If a
  source can't be read (image-only, redacted), list it as unread.
- **Stuck:** after two failed attempts at the same thing, write it down in the progress log and
  move to the next task.
- **Progress log:** keep `~/Downloads/ESF_overnight_log.md` (outside the repo) up to date: what
  was done, PR links, numbers, open questions for Richard. It is the morning report.

## Extraction method (replaces DataMint)

- One sub-agent per report. The brief lives in `tools/extraction/extract_brief.md`, the
  codebook and conventions in `seeds/benchmark_codebook.yaml` and
  `tools/extraction/codebook_conventions.md`.
- The agent reads `pdftotext` output (plain and `-layout`), returns CSV rows with
  `field, value, page, quote, confidence, basis, borrower, country_iso3, commodity,
  conversion_process, data_year, scale_note, note`, and lists image-only or chart-only pages it
  could not read.
- Then `tools/extraction/verify_quotes.py <pdf> <csv>` checks every quote against its page.
  Failures are fixed or dropped before merging into `data/raw/agent_extraction/`.
- Load with `uv run esf benchmarks` and read `benchmark_rejects`.
- Run sub-agents in batches of at most 10 in parallel. Budget is not the constraint: the full
  99-report IDH run used about 3% of the usage allowance, so extract every relevant report
  rather than sampling.

## Task queue (in order)

Each task: the goal, then what counts as done.

1. **Retire DataMint and move the extraction tools into the repo.**
   Remove the `datamint` config, the DataMint codebook renderer and README sections (keep the
   generic loader). Add `tools/extraction/` (brief, conventions, quote verifier).
   *Done:* PR open, tests green, README describes the sub-agent method.

2. **Normalize the extracted context.** Map free-text `commodity` to `dim_product_crosswalk`
   product ids and `conversion_process` to `conversion_templates` ids, through a reviewed seed
   (`seeds/benchmark_aliases.csv`). Unmapped values stay unmapped, listed.
   *Done:* PR open; share of the 916 accepted values mapped to a product, and to a template.

3. **Price reconciliation (PRD section 3.3).** Run the macro ETL locally (`make etl-macro`),
   then build `price_reconciliation`: report farmgate, processor and FOB prices against FAOSTAT
   producer prices and Comtrade unit values, by country, product, year ± 1.
   *Done:* PR open with the module and tests, plus a committed summary
   `reports/price_reconciliation_summary.csv` (by commodity and region: n, median ratio,
   share outside 0.5x–2x, observed vs modelled). Short written findings in the log.

4. **Additionality evidence v0 (PRD section 5.1).** For the top 100 branches: current exports
   of the upgraded product (already computed), plus a codebook extension for named operators
   (firm, country, product, capacity, start year) so reports can feed it. Score low / medium /
   high from what exists, with evidence listed.
   *Done:* PR open; additionality column on the top-100 output with evidence counts.

5. **Second corpus, aimed at the gaps.** Collect and extract reports that cover processing
   capex, energy, labour share, domestic value-add and named operators: Gatsby forestry and
   agro-processing (collector in PR #6), AfDB SAPZ feasibility studies, AgDevCo impact
   reports, Malaysia MTIB rubberwood, cashew/CNSL and coconut activated carbon reports.
   At least 15–20 reports; more if good sources turn up.
   *Done:* registry rows added (PR), values loaded locally, counts per field before/after in the
   log.

6. **Keep PRs mergeable.** Rebase our open PRs on `main` when it moves; resolve conflicts with
   PR #6 in `load_documents()`.

7. **Backtest pilot: long trade histories (PRD section 9.8 step 1).** Export values by
   country × product × year for all countries, HS92 1995+ and SITC rev. 2 1962+, for the pilot
   families (nuts, fruit, wood and furniture) at least. Prefer the Growth Lab bulk files when
   the API would need thousands of calls (see the esf-data-apis skill).
   *Done:* PR with the loader and tests; row counts and year coverage in the log.

8. **Backtest pilot: DFI portfolios and evaluation ratings (section 9.9).** Loaders for the
   public portfolio sources (DFC, IFC disclosures, BII, FMO, Proparco, DEG, Norfund, IATI where
   that is the route) and for ex-post ratings (IEG and the regional banks' evaluation offices).
   Keep raw rows; classify each deal to a product family and template with a reviewed mapping.
   *Done:* PR; deals per source, per family and per region; share with an outcome rating.

9. **Backtest pilot: the attempts log (section 9.1).** Build `attempts` and `episodes` from DFI
   deals, the feasibility studies and named operators already extracted, and a targeted search
   for agency registers and case studies in the pilot families across Africa, Asia and Latin
   America (one sub-agent per source, as for reports). Tag every source ex-ante / during /
   ex-post and flag success-sampled attempts.
   *Done:* PR with schema, builder and tests; counts by family × region × stage × source type.

10. **Backtest pilot: outcomes and the frozen backtest (sections 9.2–9.4).** Boom definition in
    config, outcomes at +5/+10 years, point-in-time screens, capture–recapture and detection
    weights, calibration tables.
    *Done:* PR; calibration summary with and without the survivorship correction committed
    under `reports/`; findings in the log.

11. **Backtest pilot: guidebook and site (sections 9.5, 9.7).** First guidebook entries with
    evidence, and a static Atlas-style site generated from DuckDB for the pilot families.
    *Done:* PR with the generator; the site builds locally; entries listed in the log.

## Morning report

At the end, the progress log has: PRs opened (links), what each changes, test status, key
numbers (values per field, reconciliation findings, additionality counts), what failed or was
skipped and why, and decisions that need Richard.
