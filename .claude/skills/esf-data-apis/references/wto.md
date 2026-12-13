# WTO Timeseries API (api.wto.org/timeseries/v1)

Loader: `esf/etl/wto.py`. Key: `WTO_API_KEY`, sent in the `Ocp-Apim-Subscription-Key` header.
Measured 2026-12-13.

## Truncation is silent
`/data` stops at `max` rows and says nothing; with `max=5` it returned exactly 5 rows and no
flag. So the loader:
1. calls `/data_count` with the same filters (without fmt/mode/max/lang) to get the true row count;
2. if the count is above `wto.max_rows_per_call` (1,000,000), splits years, then the product
   list, and recurses;
3. calls `/data` with `max=max_rows_per_call`, and raises `Truncated` unless it got exactly the count.

## Other behaviour
- `204 No Content` means no rows. Some payloads are **Latin-1**, not UTF-8 (e.g. "Côte"):
  `http.decode_json` handles both.
- An unknown product code fails the whole call with a 400: "The following Product codes have not
  been found in the Product classification of indicator [X]: 941000". Partner codes fail the
  same way ("Partner codes have not been found : [729]"). The loader drops the named codes and
  retries.
- `r` and `p` take 3-digit WTO economy codes or `all`. The EU is `918` (iso3A "EEC"). Most other
  codes equal M49, but map partners through `GET /reporters` (iso3A) rather than assuming M49:
  Sudan 729 is not a valid partner.
- `ps` takes a comma list of years, or `all`.
- No rate-limit headers are returned. `api_limits.api.wto.org.min_interval_s: 1.0` is a polite
  guess.

## Indicators verified against `GET /indicators`
| Code | Meaning | Dimensions |
| --- | --- | --- |
| `HS_A_0010` | MFN simple average ad valorem duty, HS6 | importer × product × year |
| `HS_P_0070` | Lowest preferential ad valorem duty, HS6 | importer × beneficiary partner × product × year |
| `TP_A_0010` etc. | Country-level averages | not HS6 |

Non-ad-valorem duties (e.g. the EU on cassava starch) come back empty, not 0.
