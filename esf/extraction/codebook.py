"""Render seeds/benchmark_codebook.yaml as the markdown codebook extraction sub-agents read.

See tools/extraction/extract_brief.md for how the codebook is used.
"""

from __future__ import annotations

from pathlib import Path

from esf.config import paths
from esf.extraction.schema import codebook

HEADER = """# ESF operational benchmarks codebook

Unit of analysis: one reported number for one variable below, on one page of one report.
If a page reports the same variable for several countries, products or years, record each one
separately.

For EVERY value, record:
- **page**: the PDF page number (1 = first page of the file, not the printed page label);
- **quote**: the exact sentence or table row the number comes from, copied verbatim;
- **confidence**: 0-1, how sure you are that the number matches the definition.

Leave a value blank rather than guess. A value without a page and a quote is discarded.
"""


def render(cb: dict | None = None) -> str:
    cb = cb or codebook()
    lines = [HEADER, "## Conventions that apply to every field\n"]
    lines += [f"- {rule}" for rule in cb["conventions"]]
    lines.append("\n## Context to record with every value\n")
    for name, text in cb["context"].items():
        lines.append(f"- **{name}**: {text}")
    lines.append("\n## Variables\n")
    for name, spec in cb["variables"].items():
        lines += [
            f"### {name}",
            f"- Type: number, in **{spec['unit']}**",
            f"- Definition: {spec['definition']}",
            f"- Include: {spec['include']}",
            f"- Exclude: {spec['exclude']}",
            f"- Edge cases: {spec['edge_cases']}",
            "",
        ]
    return "\n".join(lines)


def write() -> Path:
    dest = paths().outputs / "codebook.md"
    dest.write_text(render())
    return dest
