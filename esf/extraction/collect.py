"""Collect report PDFs from publishers' WordPress media libraries.

Gatsby Africa (www.gatsbyafrica.org.uk) runs WordPress, so its whole PDF library is listed by
the public REST endpoint /wp-json/wp/v2/media?mime_type=application/pdf, which pages with
X-WP-Total / X-WP-TotalPages. We read every page, drop administrative files (job packs, RFPs,
expressions of interest, ...), download the rest politely through esf.http (robots.txt allows
it; pacing in config api_limits) and register each file with its SHA-256.

PDFs land in data/raw/reports/<source>/ (gitignored; the repo is public).
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

REGISTRY_SCHEMA = {
    "doc_id": pl.Utf8, "title": pl.Utf8, "publisher": pl.Utf8, "category": pl.Utf8,
    "pub_year": pl.Utf8, "url": pl.Utf8, "local_file": pl.Utf8, "sha256": pl.Utf8,
    "pages": pl.Int64, "status": pl.Utf8, "notes": pl.Utf8,
}
# `priority` (bool) is added after collection: the shortlist to run through datamint first.


def list_wp_media(base_url: str, cache: Path, refresh: bool = False) -> list[dict]:
    """Every PDF in a WordPress media library.

    Pages are walked up to X-WP-TotalPages. Do NOT stop at a short page: WordPress drops
    items the anonymous user can't see after paging, so page 1 of 3 can hold 99 rows, not
    100. The rows collected are then checked against X-WP-Total.
    """
    items: list[dict] = []
    page, total_pages, total = 1, 1, None
    url = f"{base_url}/wp-json/wp/v2/media"
    while page <= total_pages:
        params = {"mime_type": "application/pdf", "per_page": 100, "page": page,
                  "orderby": "id", "order": "asc", "_fields": "id,date,title,source_url"}
        payload, _ = http.get_json_cached(url, cache, params=params, refresh=refresh,
                                          keep_headers=("X-WP-Total", "X-WP-TotalPages"))
        items.extend(payload["body"] or [])
        total_pages = int(payload["headers"]["x-wp-totalpages"] or 1)
        total = int(payload["headers"]["x-wp-total"] or 0)
        page += 1
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise RuntimeError("duplicate media ids across pages; library changed mid-listing")
    if total is not None and len(items) != total:
        # Hidden items are counted in X-WP-Total but never returned; report the gap.
        log.warning("%s: X-WP-Total says %d PDFs, %d were returned across %d pages",
                    base_url, total, len(items), total_pages)
    return items


def is_report(url: str, exclude: list[str]) -> bool:
    name = url.rsplit("/", 1)[-1].lower()
    return not any(re.search(pat, name) for pat in exclude)


def doc_id_for(prefix: str, url: str) -> str:
    stem = url.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return f"{prefix}-{re.sub(r'[^a-z0-9]+', '-', stem.lower()).strip('-')}"[:80]


ADMIN_MARKERS = re.compile(
    r"candidate pack|job description|person specification|how to apply|closing date for"
    r"|request for proposals?|terms of reference|expression of interest|invitation to tender"
    r"|vacancy|recruitment pack|scope of work and deliverables",
    re.IGNORECASE)


def inspect_pdf(pdf: Path) -> tuple[int | None, str]:
    """(page count, status): 'collected', 'excluded_admin' (job pack / RFP / ToR by its
    first pages), 'no_text' (scanned, needs OCR) or 'unreadable'."""
    try:
        import pymupdf
        with pymupdf.open(pdf) as doc:
            head = " ".join(doc[i].get_text() for i in range(min(2, doc.page_count)))
            n = doc.page_count
    except Exception:  # noqa: BLE001 - a broken PDF is recorded, not fatal
        return None, "unreadable"
    if len(head.strip()) < 50:
        return n, "no_text"
    if ADMIN_MARKERS.search(head):
        return n, "excluded_admin"
    return n, "collected"


def collect(source: str, refresh: bool = False) -> pl.DataFrame:
    cfg = settings()["report_sources"][source]
    raw = paths().raw
    items = list_wp_media(cfg["base_url"], raw / "report_listings" / source, refresh)
    keep = [i for i in items if is_report(i["source_url"], cfg["exclude_patterns"])]
    log.info("%s: %d PDFs listed, %d look like reports", source, len(items), len(keep))
    out_dir = raw / "reports" / source
    rows, seen = [], set()
    for item in keep:
        url = item["source_url"]
        doc_id = doc_id_for(cfg["doc_prefix"], url)
        if doc_id in seen:  # same file name re-uploaded in another month
            doc_id = f"{doc_id}-{item['id']}"
        seen.add(doc_id)
        dest = out_dir / f"{doc_id}.pdf"
        http.download(url, dest, refresh=refresh)
        n_pages, status = inspect_pdf(dest)
        rows.append({
            "doc_id": doc_id,
            "title": re.sub(r"<[^>]+>", "", (item.get("title") or {}).get("rendered", "")),
            "publisher": cfg["publisher"],
            "category": cfg["category"],
            "pub_year": item["date"][:4],
            "url": url,
            "local_file": f"{source}/{dest.name}",
            "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
            "pages": n_pages,
            "status": status,
            "notes": None,
        })
    df = pl.DataFrame(rows, schema=REGISTRY_SCHEMA)
    # The same file is often re-uploaded under a new name; keep the first, mark the rest.
    first = df.group_by("sha256", maintain_order=True).agg(pl.col("doc_id").first()
                                                           .alias("_first"))
    df = df.join(first, on="sha256").with_columns(
        pl.when((pl.col("doc_id") != pl.col("_first")) & (pl.col("status") == "collected"))
        .then(pl.lit("duplicate")).otherwise(pl.col("status")).alias("status"),
        pl.when(pl.col("doc_id") != pl.col("_first"))
        .then(pl.concat_str(pl.lit("same file as "), pl.col("_first")))
        .otherwise(pl.col("notes")).alias("notes"),
    ).drop("_first")
    # Shortlist for extraction: reports whose names match the configured value-chain topics.
    pats = "|".join(cfg.get("priority_patterns", [])) or "$^"
    df = df.with_columns(
        ((pl.col("status") == "collected") & pl.col("doc_id").str.to_lowercase()
         .str.contains(pats)).alias("priority"))
    dest = paths().parquet / "report_collection" / f"source={source}" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(dest)
    counts = dict(df.group_by("status").len().iter_rows())
    log.info("%s: %d PDFs downloaded to %s; by status %s", source, df.height, out_dir, counts)
    return df
