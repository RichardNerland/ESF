# Report PDFs from WordPress media libraries (Gatsby Africa)

Loader: `esf/extraction/collect.py`, run with `uv run esf collect`. Sources live in
`config/pipeline.yaml` under `report_sources`.

## Gatsby Africa

- Site moved to `www.gatsbyafrica.org.uk`. Old `www.gatsby.org.uk/uploads/...` PDF links are 404.
- `robots.txt` allows `/wp-json/` and `/wp-content/uploads/`. Pacing: `api_limits` gives the host
  2 s between calls. No key, no daily quota.
- Listing: `GET /wp-json/wp/v2/media?mime_type=application/pdf&per_page=100&page=N&orderby=id&order=asc`.
  `per_page` max is 100.

## Pagination trap

- Walk pages up to the `X-WP-TotalPages` response header. **Never stop at a short page**:
  WordPress counts items the anonymous user can't see, then drops them after paging, so page 1
  can return 9x rows while more pages follow. Stopping early once gave 95 of 204 PDFs.
- `X-WP-Total` includes hidden items, so the returned count can be a few short (198 of 204 on
  2026-12-13). The loader logs the gap as a warning; that is expected, not a bug.
- Headers are kept in the cache entry (`get_json_cached(..., keep_headers=...)`); a cached page
  without them is refetched.
- Ordering by id makes paging stable; duplicate ids across pages raise (library changed mid-run).

## Filtering and registry

- Name filter `exclude_patterns` drops job packs, RFPs, EOIs, ToRs, posters.
- Content filter `ADMIN_MARKERS` (first two pages) marks what slipped through as `excluded_admin`.
  A few still slip (e.g. trainee packs): check before sending to extraction.
- `no_text` = scanned PDF, needs OCR. Same SHA-256 under another name = `duplicate`.
- `priority_patterns` flags the value-chain shortlist to extract first.
- PDFs go to `data/raw/reports/<source>/` (gitignored). Never commit PDFs: the repo is public and
  the reports are the publisher's copyright.
