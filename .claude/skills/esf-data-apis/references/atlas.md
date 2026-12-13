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
