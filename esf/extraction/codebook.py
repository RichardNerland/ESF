"""Render seeds/benchmark_codebook.yaml as a DataMint codebook.

DataMint's format: a `#` title, a short header, then one `##` section per field, each with a
`**Question:**` line. A `###` heading is merged into the field above it, so none are used.
DataMint answers each field once per document, so each question asks for EVERY matching value
in the document, one per line, in a fixed pipe-separated layout that the loader splits back
into one row per value (with its page and verbatim quote).
"""

from __future__ import annotations

from pathlib import Path

from esf.config import paths
from esf.extraction.schema import codebook

ANSWER_LAYOUT = "value | page | country_iso3 | commodity | conversion_process | data_year | scale_note | \"verbatim quote\""

HEADER = f"""# ESF operational benchmarks codebook

Each document is an impact-investor, DFI or agribusiness case report. Each field below asks for
one kind of operational number. Answer with EVERY value of that kind in the document, one per
line, in this layout:

`{ANSWER_LAYOUT}`

- **value**: the number only, converted to the field's unit (no currency signs or commas).
- **page**: PDF page number (1 = first page of the file, not the printed page label).
- **country_iso3**: ISO-3 code of the country the number describes; MULTI if regional/global.
- **commodity**: feedstock or product, in plain words (e.g. cashew, macadamia, maize).
- **conversion_process**: processing step it applies to (e.g. shelling, milling); blank if farm-level.
- **data_year**: year the number refers to (not the publication year); blank if not stated.
- **scale_note**: plant size, farm size or sample size the number refers to, verbatim if given.
- **verbatim quote**: the exact sentence or table row the number comes from, in double quotes.

Leave a slot blank rather than guess. If the document has no such value, answer NONE.
A value without a page and a verbatim quote is discarded.
"""


def render(cb: dict | None = None) -> str:
    cb = cb or codebook()
    lines = [HEADER]
    for name, spec in cb["variables"].items():
        lines += [
            f"## {name}",
            "",
            (f"**Question:** {spec['definition']} List every such value in the document, "
             f"with value in {spec['unit']}, one per line as: {ANSWER_LAYOUT}. "
             "Answer NONE if there is none."),
            "",
            f"- Include: {spec['include']}",
            f"- Exclude: {spec['exclude']}",
            f"- Edge cases: {spec['edge_cases']}",
            "",
        ]
    return "\n".join(lines)


def write() -> Path:
    dest = paths().outputs / "datamint_codebook.md"
    dest.write_text(render())
    return dest
