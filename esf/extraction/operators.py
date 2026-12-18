"""Known operators: processing firms named in reports, for the additionality screen.

Input: data/raw/agent_operators/*.csv, written by extraction sub-agents next to their
benchmark CSV, with columns
    filename, operator, country_iso3, template_id, commodity, conversion_process,
    capacity_t_per_year, start_year, page, quote
template_id is one of seeds/conversion_templates.csv (blank if the firm matches none).
A row needs an operator name, a country, a page and a verbatim quote; anything else is
rejected with a reason (known_operator_rejects). `filename` is resolved to a doc_id through
report_documents.local_file.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import polars as pl

from esf.config import SEEDS_DIR, paths

log = logging.getLogger(__name__)

COLUMNS = ["filename", "operator", "country_iso3", "template_id", "commodity",
           "conversion_process", "capacity_t_per_year", "start_year", "page", "quote"]


def read_inputs(src: Path) -> pl.DataFrame:
    frames = [pl.read_csv(f, infer_schema=False).with_columns(pl.lit(f.name).alias("source_file"))
              for f in sorted(src.glob("*.csv"))]
    if not frames:
        return pl.DataFrame(schema={c: pl.Utf8 for c in [*COLUMNS, "source_file"]})
    df = pl.concat(frames, how="diagonal")
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"operator CSVs missing columns {missing}")
    return df


def _num(text: str | None) -> float | None:
    return float(re.sub(r"[,\s]", "", text)) if text and text.strip() else None


def validate(raw: pl.DataFrame, file_to_doc: dict[str, str],
             templates: set[str]) -> tuple[pl.DataFrame, pl.DataFrame]:
    good, bad = [], []
    for r in raw.iter_rows(named=True):
        rec = {k: (r.get(k) or "").strip() or None for k in COLUMNS}
        rec["source_file"] = r.get("source_file")
        reasons = []
        if not rec["operator"]:
            reasons.append("no operator name")
        if not rec["country_iso3"] or not re.fullmatch(r"[A-Z]{3}", rec["country_iso3"]):
            reasons.append(f"country_iso3 must be ISO-3, got {rec['country_iso3']!r}")
        if rec["template_id"] and rec["template_id"] not in templates:
            reasons.append(f"unknown template_id {rec['template_id']!r}")
        if not rec["page"] or not rec["page"].isdigit() or int(rec["page"]) < 1:
            reasons.append(f"bad page {rec['page']!r}")
        if not rec["quote"] or len(rec["quote"]) < 8:
            reasons.append("no verbatim quote")
        doc = file_to_doc.get(rec["filename"] or "", rec["filename"])
        if doc not in file_to_doc.values():
            reasons.append(f"document {rec['filename']!r} not in report_documents")
        try:
            cap, start = _num(rec["capacity_t_per_year"]), _num(rec["start_year"])
        except ValueError as exc:
            reasons.append(f"not a number: {exc}")
            cap = start = None
        if reasons:
            bad.append({**rec, "reject_reason": "; ".join(reasons)})
            continue
        good.append({"source_doc_id": doc, "page_num": int(rec["page"]),
                     "operator": rec["operator"], "iso3": rec["country_iso3"],
                     "template_id": rec["template_id"], "commodity": rec["commodity"],
                     "conversion_process": rec["conversion_process"],
                     "capacity_t_per_year": cap, "start_year": int(start) if start else None,
                     "verbatim_quote": " ".join(rec["quote"].split()),
                     "source_file": rec["source_file"]})
    good_schema = {"source_doc_id": pl.Utf8, "page_num": pl.Int64, "operator": pl.Utf8,
                   "iso3": pl.Utf8, "template_id": pl.Utf8, "commodity": pl.Utf8,
                   "conversion_process": pl.Utf8, "capacity_t_per_year": pl.Float64,
                   "start_year": pl.Int64, "verbatim_quote": pl.Utf8, "source_file": pl.Utf8}
    bad_schema = {**{c: pl.Utf8 for c in COLUMNS}, "source_file": pl.Utf8,
                  "reject_reason": pl.Utf8}
    return pl.DataFrame(good, schema=good_schema), pl.DataFrame(bad, schema=bad_schema)


def file_to_doc_map(docs: pl.DataFrame) -> dict[str, str]:
    """local_file, its bare file name (agents name the PDF without the subfolder) and the
    doc_id itself, each -> doc_id."""
    out = {}
    for r in docs.iter_rows(named=True):
        if r["local_file"]:
            out[r["local_file"]] = r["doc_id"]
            out[r["local_file"].rsplit("/", 1)[-1]] = r["doc_id"]
    out.update({d: d for d in docs["doc_id"]})
    return out


def run() -> dict[str, Path]:
    p = paths()
    src = p.raw / "agent_operators"
    src.mkdir(parents=True, exist_ok=True)
    docs = pl.read_csv(SEEDS_DIR / "report_documents.csv", infer_schema=False)
    file_to_doc = file_to_doc_map(docs)
    templates = set(pl.read_csv(SEEDS_DIR / "conversion_templates.csv")["template_id"])
    good, bad = validate(read_inputs(src), file_to_doc, templates)
    out = {}
    for table, df in (("known_operators", good), ("known_operator_rejects", bad)):
        dest = p.parquet / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    log.info("known operators: %d accepted, %d rejected", good.height, bad.height)
    return out
