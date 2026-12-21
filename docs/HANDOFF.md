# Handoff: the data that never goes in this repo

This repo is public. Agent-made inputs contain verbatim quotes, firm names from searches, or private
plans, so they stay out of git (`data/` is gitignored). Without them, another machine can rebuild
the macro tables and the trade backtest, but not the attempts log, the report benchmarks or the
plan checks.

Every agent that **creates or changes** one of the files below must also publish it through the
private data repo (next section), so other machines can pull it.

## Where it goes: the private data repo

Private repo `RichardNerland/ESF-data`. It mirrors the paths under `data/` exactly, so a checkout
can be copied over `data/` as it is:

```
ESF-data/
  raw/agent_attempts/<family>[__<round>].csv
  raw/agent_extraction/<report file name without .pdf>.csv
  raw/agent_operators/<report file name without .pdf>.csv
  plans.yaml
  MANIFEST.md          one line per push: date, session, what changed, row counts
```

Rules:
- Only the files listed here. No PDFs (they are re-fetched from the URLs in
  `seeds/report_documents.csv`), no Parquet, no DuckDB, no `.env`, no API keys.
- Never overwrite a file another round wrote. Add a new `__<round>` file or a new report CSV.
- Commit message: `<what> (<n> files, <n> rows) from <session or machine>`.
- Push straight to `main` of ESF-data. It is a data drop, not code, so no PR is needed.

## Publishing (agent that made the data)

```bash
git clone https://github.com/RichardNerland/ESF-data.git ../ESF-data   # once
rsync -a data/raw/agent_attempts data/raw/agent_extraction data/raw/agent_operators ../ESF-data/raw/
cp data/plans.yaml ../ESF-data/plans.yaml 2>/dev/null || true
cd ../ESF-data && echo "- $(date -u +%F) <session>: <what changed>" >> MANIFEST.md
git add -A && git commit -m "<what> (<n> files) from <session>" && git push
```

Before pushing, the files must pass the checks in the next section.

## Pulling (any other machine)

```bash
git clone https://github.com/RichardNerland/ESF-data.git ../ESF-data || git -C ../ESF-data pull
rsync -a ../ESF-data/raw/ data/raw/
cp ../ESF-data/plans.yaml data/plans.yaml 2>/dev/null || true
uv run esf benchmarks && uv run esf backtest-attempts && uv run esf warehouse
```

## File formats

**`raw/agent_attempts/<family>[__<round>].csv`** (read by `esf backtest-attempts`). All text, one row
per source that documents an attempt. Required columns:
`company_or_program, country_iso3, start_year, stage_reached, ended, ended_year, source_url,
source_type, source_pub_year, timing, product, page`.
`ended` is one of: closed, sold, nationalised, never_built, discontinued, cancelled, or blank.
A file split by round (`nuts__round2.csv`) keeps earlier rounds intact.

**`raw/agent_extraction/<name>.csv`** (read by `esf benchmarks`). One CSV per report, written as
`tools/extraction/extract_brief.md` says:
`filename,field,value,page,quote,confidence,basis,borrower,country_iso3,commodity,conversion_process,data_year,scale_note,note`.
Every row must pass `tools/extraction/verify_quotes.py` against its PDF before it is published.
`filename` must match a `local_file` in the report registry.

**`raw/agent_operators/<name>.csv`**: named processing firms from the same reports (step 7 of the
extraction brief).

**`plans.yaml`** (read by the plan checks): live venture plans, with `id, name, kind, country,
family` per plan. These are private and must never appear in this public repo, in a PR or in a
committed report.

## Checks before publishing

- `uv run esf benchmarks` loads the extraction CSVs with no unexpected rejects. The reject reasons
  are in `benchmark_rejects`.
- `uv run esf backtest-attempts` runs and the survivorship report looks the same as before, or
  the change is explained in MANIFEST.md.
- No file holds a key, a password or an email address.
