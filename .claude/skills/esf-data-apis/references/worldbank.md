# World Bank WDI (api.worldbank.org/v2)

Loader: `esf/etl/wdi.py`. No key. Measured 2026-12-13.

- `GET /v2/country/all/indicator/{code}?format=json&per_page=20000&page=N&date=Y0:Y1`.
- The body is `[meta, rows]`; `meta` has `page`, `pages`, `per_page` and `total`. The loader follows
  `pages` and **raises if the rows collected differ from `total`**.
- `country/all` includes aggregates (`WLD`, `AFE`, `SSF`, ...). They are kept in the Parquet;
  joins on `dim_geography.iso3` drop them.
- The host is **flaky**: some calls hang for 60s+ and then work minutes later. The retries and
  120s timeout in `esf.http` cover it. Don't lower the timeout.
- Pacing: `min_interval_s: 0.2`. No documented quota.
- Not in WDI: electricity tariffs (Doing Business was discontinued). Source that elsewhere.
