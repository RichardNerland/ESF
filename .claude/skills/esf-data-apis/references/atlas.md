# Harvard Growth Lab Atlas (atlas.hks.harvard.edu/api/graphql)

Loader: `esf/etl/atlas.py`. Public GraphQL, no key. Docs:
https://github.com/harvard-growth-lab/api-docs/blob/main/atlas.md

- Documented rate limit: **120 requests/minute**, enforced via `api_limits` with
  `min_interval_s: 0.55`. The Growth Lab monitors abuse and can block users. Bulk needs should
  use their data-downloads page instead.
- No pagination: a query returns everything it matches. Keep each query bounded (one country ×
  one product level × a year range) so responses stay manageable. A full African 4- and 6-digit
  pull is about 121 calls and 2.45M rows.
- Batch cheap lookups with GraphQL aliases (e.g. 25 `countryYear` sub-queries in one request).
- Ids come back as strings (`country-404`, `product-HS92-5000`), but arguments take the integer
  part. Map them through the lookup queries.
- RCA, distance, COG and PCI exist only at the 4-digit level; at 6 digits they come back null.
- Errors arrive as HTTP 200 with an `errors` array. The loader raises on them.
- Cite the Atlas when publishing.

## Bulk long histories (`esf atlas-history`, `esf/etl/atlas_history.py`)

For the backtest (PRD section 9): all countries × products × years, HS92 1995+ and SITC rev. 2
1962+. Doing this through the API would take about 1,400 requests (7,086 product queries), so
it uses the Growth Lab's Harvard Dataverse files instead (CC0; cite the Atlas and the DOI).

- Datasets: HS92 `doi:10.7910/DVN/T4CHWJ`, SITC `doi:10.7910/DVN/H8SFD2`, classifications
  `doi:10.7910/DVN/3BAL1O` (v18.0 in Dec 2026).
- File ids change with each version. The loader resolves them from
  `/api/datasets/:persistentId/` and writes `data/raw/atlas_history/manifest.json` (DOI,
  version, file id, size, rows). It downloads `/api/access/datafile/<id>?format=original`,
  which redirects to S3, and checks the size against Dataverse.
- Sizes: HS92 4-digit 452 MB, HS92 6-digit 1.0 GB, SITC 4-digit 547 MB. About 2 GB of CSV in
  total, kept under `data/raw/atlas_history/v<version>/`.
- Read product codes as text; the loader does this for leading zeros.
- 6-digit files have no RCA, distance, COG or PCI.
- SITC years include former countries (USSR, Yugoslavia), flagged in `location_country.former_country`.
- These are the Growth Lab's mirror-reconciled export values, not raw reporter data.
- For a few products only, the API's `countryProductYear(productClass, productLevel,
  productId, yearMin, yearMax)` with `countryId` omitted returns one product for all countries.
