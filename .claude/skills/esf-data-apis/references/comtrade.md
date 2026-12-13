# UN Comtrade (comtradeapi.un.org)

Loader: `esf/etl/comtrade.py`. Measured 2026-12-13.

## Endpoints
- **Public preview** (no key): `GET /public/v1/preview/C/A/HS`
  - At most **500 rows** per call, and **one period** per call (error otherwise).
  - Undocumented rate limit; 429s appeared at about 1 call/s.
- **Data API** (key): `GET /data/v1/get/C/A/HS`, with the key sent in the
  `Ocp-Apim-Subscription-Key` header.
  - Free key: **100,000 rows per call** (premium: 250k), up to 12 periods per call.
  - Response headers: `x-ratelimit-limit: 1` (per second) and `x-ratelimit-operation-limit: 60`.
  - Daily quota: about **500 calls/day** on a free key. When exhausted, the API returns 403
    "Out of call volume quota. Quota will be replenished in HH:MM:SS".
  - Config: `api_limits.comtradeapi.un.org` uses `min_interval_s: 1.1` and `daily_budget: 480`.
- Reference lists (no key): `/files/v1/app/reference/Reporters.json` and `HS.json`.

## Truncation is silent
`count` in the body equals the rows returned, not the rows that matched. So a call returning
exactly the cap (500 preview, 100k keyed) **must be treated as truncated**. `row_cap()`
returns the cap, and the fetchers split:

| Query | Split order |
| --- | --- |
| reported (reporter exports to World) | years → HS code list |
| mirror (imports from African partners) | years → partner list → importer list (all-HS6 mode) |

At the smallest split, a full page raises `Truncated`.

## Keep rows small
Always send `motCode=0&customsCode=C00&partner2Code=0` (`TOTALS_ONLY`). Without them, big
exporters return one row per transport mode and customs procedure. Germany, France and the UK
each blew past 100k rows for a single year because of that.

## Codes and gotchas
- Reporter codes are Comtrade's own, and differ from M49 for: USA 842, France 251,
  India 699, Switzerland 757, Norway 579. Join on ISO3 via `dim_geography`.
- Expired historical codes (Sudan 736, Ethiopia 230) and groups (EU 97, ASEAN 975) are in
  Reporters.json. Filter `is_current` and `is_group`.
- `cmdCode=AG6` returns every HS6 line. The loader drops any non-6-digit codes.
- `maxRecords` is always sent as 250000 (`REQUEST_MAX_RECORDS`) so cache keys stay stable. The
  server applies its own cap.
- Many African states report late or never. Mirror data (partner = African country) fills the
  gap; scale CIF to FOB with `paper_boom.mirror_cif_to_fob`.

## Cost of a full pull (scope `auto` with a key, 2 years)
- 220 reporters × 1 call, plus 54 African partners × 2 years, plus splits: about 330 calls and about 45 minutes.
- This fits one day's free quota. If it stops, rerun tomorrow; the cache resumes it.
