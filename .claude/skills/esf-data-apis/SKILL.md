---
name: esf-data-apis
description: Rules for pulling data from FAOSTAT, UN Comtrade, WTO, World Bank WDI, the Growth Lab Atlas and UN M49 in the ESF pipeline (rate limits, row caps, quotas, pagination, keys). Use before adding or changing any loader in esf/etl/, before a large or new pull, or when a pull is slow, truncated, rate-limited or out of quota.
---

# ESF data APIs: pull everything, stay inside the rules

Every external API the pipeline uses has a limit that can silently cut data short. This skill
records what each API allows (measured, with dates) and how the code makes sure a pull is
either **complete** or **stops loudly and resumes**.

## The four rules every loader follows

1. **All network calls go through `esf/http.py`.** It enforces, per host, the pacing and daily
   call budget in `config/pipeline.yaml` → `api_limits`. Do not add `time.sleep` in loaders, and
   do not call `httpx` directly.
2. **Every response is cached under `data/raw/<source>/`**, keyed by URL + params (never by
   headers, so keys stay out of the cache). Cached calls cost nothing and never count against a
   budget. A run stopped by a quota is resumed by rerunning the same command. `--refresh`
   ignores the cache, so it spends quota again: use it deliberately.
3. **Never trust a page to be complete.** For each API, know how truncation shows up (a full
   page, a count mismatch, a missing `total`) and either split the query or raise. A silent
   short pull is a bug. Warnings are not enough when data is missing.
4. **Keys come only from the environment / gitignored `.env`.** The repo is public. Never print,
   log, commit, or put a key in params that get cached. Keys go in headers.

## How the code reacts

| Situation | Behaviour |
| --- | --- |
| 429, or 5xx | Retry, waiting `Retry-After` (or "try again in N seconds"), else exponential backoff |
| 403/429 whose body mentions "quota" | `QuotaExceeded`: stop immediately, CLI exits 3 with a resume hint |
| Our daily budget reached (`api_limits.<host>.daily_budget`) | `QuotaExceeded` before the call is made |
| Page full (row cap) | Split the query (years → codes/partners/reporters) and recurse |
| Still full at the smallest split | `Truncated` error, never a partial table |
| 400 for unknown codes (WTO) | Drop the named codes, log them, retry |

The call ledger is at `data/raw/_call_ledger/<host>-<UTC date>.count`. Check it before a big pull.

## Per-API references

Read the one you are touching:

- `references/comtrade.md`: UN Comtrade (preview vs keyed, 100k cap, 500 calls/day, splitting plan)
- `references/wto.md`: WTO Timeseries (silent `max` truncation, `/data_count`, code quirks)
- `references/worldbank.md`: WDI (pagination, `total` check, flaky host)
- `references/faostat.md`: FAOSTAT bulk zips (no pagination; format quirks)
- `references/atlas.md`: Growth Lab Atlas GraphQL (120 req/min, aliasing, 4- vs 6-digit)
- `references/reference-lists.md`: UN M49 page, Comtrade reporter/HS lists
- `references/wordpress-reports.md`: report PDFs from WordPress media libraries (Gatsby Africa)

## Before a large pull

1. Estimate calls: for Comtrade, about 1 per reporter, plus 2 per African partner-year for
   mirror. The full 2-year HS6 pull is about 330 calls, against a 480/day budget on a free key.
2. Check today's ledger. If the pull won't fit, run it anyway: it stops at the budget, and
   rerunning tomorrow resumes.
3. Run in the background and watch the log for `split`, `Truncated` or `QuotaExceeded`.
4. Afterwards, sanity-check row counts in DuckDB (`select count(*) ...`) against the last run.

## Adding a new API

1. Measure first: response headers (`x-ratelimit-*`, `Retry-After`), page or row caps, and
   whether a count/total endpoint or field exists. Write the findings and date into a new
   `references/<api>.md`.
2. Add the host to `api_limits` with a conservative `min_interval_s`, plus `daily_budget` if
   the API has one.
3. Use `http.get_json_cached` / `post_json_cached` / `download`.
4. Implement truncation detection and splitting. Write a unit test with a fake API that caps
   pages (see `tests/test_wto.py`, `tests/test_comtrade.py`).
5. Add the host to the cloud environment allowlist if a cloud session needs it.
