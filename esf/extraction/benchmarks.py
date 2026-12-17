"""Load datamint exports (and manual entries) into validated benchmark tables.

Inputs
- data/raw/datamint/*.csv: datamint exports, one row per extracted value (long format).
  Column names are mapped through config `datamint.columns`, so a change in datamint's
  export format is a config edit.
- data/raw/agent_extraction/*.csv: our own sub-agent extraction, mapped through config
  `agent_extraction.columns`.
- Any export may cite a document by its PDF file name instead of its doc_id; it is resolved
  through report_documents.local_file.
- seeds/manual_benchmarks.csv: benchmarks typed in by the team, same canonical columns.
- seeds/report_documents.csv: document registry (doc_id, publisher, url, local_file, ...).
- data/raw/reports/<local_file>: the PDFs, when available, to verify quotes against pages.

Outputs (Parquet + DuckDB views)
- report_documents
- extracted_benchmarks: rows that passed BenchmarkRecord validation, with
  quote_on_stated_page / quote_found_on_pages when the PDF is available.
- benchmark_rejects: every row that failed, with the reason. Nothing is dropped silently.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import polars as pl
from pydantic import ValidationError

from esf.config import SEEDS_DIR, paths, settings
from esf.extraction.schema import BenchmarkRecord, codebook

log = logging.getLogger(__name__)

CANONICAL = list(BenchmarkRecord.model_fields)

GOOD_SCHEMA = {
    "source_doc_id": pl.Utf8, "page_num": pl.Int64, "verbatim_quote": pl.Utf8,
    "parameter_name": pl.Utf8, "value": pl.Float64, "unit": pl.Utf8,
    "extraction_confidence": pl.Float64, "extractor": pl.Utf8, "country_iso3": pl.Utf8,
    "basis": pl.Utf8, "borrower": pl.Utf8, "extraction_run": pl.Utf8,
    "commodity": pl.Utf8, "conversion_process": pl.Utf8, "data_year": pl.Int64,
    "data_period": pl.Utf8,
    "scale_note": pl.Utf8, "extractor_reasoning": pl.Utf8, "number_in_quote": pl.Boolean,
    "source_file": pl.Utf8,
}
REJECT_SCHEMA = {**{k: pl.Utf8 for k in CANONICAL}, "source_file": pl.Utf8,
                 "reject_reason": pl.Utf8}


def load_documents() -> pl.DataFrame:
    docs = pl.read_csv(SEEDS_DIR / "report_documents.csv", infer_schema=False)
    if docs["doc_id"].is_duplicated().any():
        raise ValueError("duplicate doc_id in report_documents.csv")
    return docs


def read_exports(export_dir: Path, mapping: dict[str, str],
                 extractor: str = "datamint") -> pl.DataFrame:
    """All CSVs in export_dir, renamed to canonical columns, as strings."""
    frames = []
    for path in sorted(export_dir.glob("*.csv")):
        df = pl.read_csv(path, infer_schema=False)
        df = df.rename({src: dst for dst, src in mapping.items() if src in df.columns})
        frames.append(df.with_columns(pl.lit(path.name).alias("source_file"),
                                      pl.lit(extractor).alias("extractor")))
    return pl.concat(frames, how="diagonal") if frames else pl.DataFrame()


def read_manual() -> pl.DataFrame:
    path = SEEDS_DIR / "manual_benchmarks.csv"
    if not path.exists():
        return pl.DataFrame()
    return pl.read_csv(path, infer_schema=False).with_columns(
        pl.lit(path.name).alias("source_file"), pl.lit("manual").alias("extractor"))


def resolve_doc_ids(raw: pl.DataFrame, docs: pl.DataFrame) -> pl.DataFrame:
    """Replace a source_doc_id that is a registered local_file with that file's doc_id."""
    if raw.is_empty() or "source_doc_id" not in raw.columns:
        return raw
    by_file = {r["local_file"]: r["doc_id"] for r in docs.iter_rows(named=True)
               if r["local_file"]}
    return raw.with_columns(pl.col("source_doc_id").replace(by_file))


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _to_number(value: str | None) -> float | None:
    """'7.5%' -> 0.075 is NOT done here: the codebook asks for canonical units already."""
    if value is None:
        return None
    return float(re.sub(r"[,\s]", "", value))


def split_period(text: str | None) -> tuple[str | None, str | None]:
    """'2015-2016' or '2014/2015' -> ('2015', '2015-2016'): data_year is the start year and the
    original text is kept as data_period. Anything else passes through unchanged."""
    if text is None:
        return None, None
    m = re.fullmatch(r"(\d{4})\s*[-/\u2013]\s*(\d{4})", text)
    if m is None or int(m.group(1)) > int(m.group(2)):
        return text, None
    return m.group(1), text


def validate(raw: pl.DataFrame, known_docs: set[str]) -> tuple[pl.DataFrame, pl.DataFrame]:
    units = {k: v["unit"] for k, v in codebook()["variables"].items()}
    good, bad = [], []
    for row in raw.iter_rows(named=True):
        rec = {k: _clean(row.get(k)) for k in CANONICAL if k in row}
        rec["extractor"] = row.get("extractor", "datamint")
        rec["data_year"], period = split_period(rec.get("data_year"))
        rec["data_period"] = rec.get("data_period") or period
        if rec.get("parameter_name") in units and not rec.get("unit"):
            rec["unit"] = units[rec["parameter_name"]]
        if rec.get("extraction_confidence") is None:
            rec["extraction_confidence"] = settings()["datamint"]["default_confidence"]
        try:
            rec["value"] = _to_number(rec.get("value"))
            if rec.get("source_doc_id") not in known_docs:
                raise ValueError(f"source_doc_id {rec.get('source_doc_id')!r} not in "
                                 "report_documents.csv")
            model = BenchmarkRecord.model_validate(rec)
        except (ValidationError, ValueError, TypeError) as exc:
            msg = (" | ".join(e["msg"] for e in exc.errors()) if isinstance(exc, ValidationError)
                   else str(exc))
            bad.append({**{k: str(v) if v is not None else None for k, v in rec.items()},
                        "source_file": row.get("source_file"), "reject_reason": msg})
            continue
        good.append({**model.model_dump(), "number_in_quote": model.number_in_quote,
                     "source_file": row.get("source_file")})
    good_df = pl.DataFrame(good, schema=GOOD_SCHEMA)
    bad_df = pl.DataFrame(bad, schema=REJECT_SCHEMA)
    return good_df, bad_df


# --- quote verification against the PDF -------------------------------------------------------

def _norm(text: str) -> str:
    text = re.sub(r"-\s*\n\s*", "", text)          # de-hyphenate line breaks
    return re.sub(r"\W+", " ", text).lower().strip()


def pages_containing(pdf: Path, quote: str, min_chars: int = 40) -> list[int]:
    """1-based pages whose text contains the quote (normalised; first min_chars if long)."""
    import pymupdf

    needle = _norm(quote)
    needle = needle[: max(min_chars, len(needle) // 2)] if len(needle) > min_chars else needle
    with pymupdf.open(pdf) as doc:
        return [i + 1 for i, page in enumerate(doc) if needle in _norm(page.get_text())]


def verify_quotes(good: pl.DataFrame, docs: pl.DataFrame, pdf_dir: Path) -> pl.DataFrame:
    files = {r["doc_id"]: r["local_file"] for r in docs.iter_rows(named=True) if r["local_file"]}
    found, on_page = [], []
    for row in good.iter_rows(named=True):
        pdf = pdf_dir / files[row["source_doc_id"]] if row["source_doc_id"] in files else None
        if pdf is None or not pdf.exists():
            found.append(None)
            on_page.append(None)
            continue
        pages = pages_containing(pdf, row["verbatim_quote"])
        found.append(pages)
        on_page.append(row["page_num"] in pages)
    return good.with_columns(
        pl.Series("quote_found_on_pages", found, dtype=pl.List(pl.Int32)),
        pl.Series("quote_on_stated_page", on_page, dtype=pl.Boolean),
    )


def run() -> dict[str, Path]:
    cfg = settings()["datamint"]
    p = paths()
    export_dir = p.raw / "datamint"
    export_dir.mkdir(parents=True, exist_ok=True)
    pdf_dir = p.raw / "reports"

    docs = load_documents()
    agent_dir = p.raw / "agent_extraction"
    agent_dir.mkdir(parents=True, exist_ok=True)
    raw = pl.concat([read_exports(export_dir, cfg["columns"]),
                     read_exports(agent_dir, settings()["agent_extraction"]["columns"], "agent"),
                     read_manual()], how="diagonal")
    if raw.is_empty():
        log.warning("no exports in %s or %s and no seeds/manual_benchmarks.csv",
                    export_dir, agent_dir)
    raw = resolve_doc_ids(raw, docs)
    good, bad = validate(raw, set(docs["doc_id"]))
    good = verify_quotes(good, docs, pdf_dir)
    if not good.is_empty():
        n_off = good.filter(pl.col("quote_on_stated_page").not_()).height
        if n_off:
            log.warning("%d benchmark quotes were not found on their stated page", n_off)

    out = {}
    for table, df in (("report_documents", docs), ("extracted_benchmarks", good),
                      ("benchmark_rejects", bad)):
        dest = p.parquet / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    log.info("benchmarks: %d accepted, %d rejected", good.height, bad.height)
    return out
