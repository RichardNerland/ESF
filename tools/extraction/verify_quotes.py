"""Check each extracted value's quote against the cited page of its PDF.

usage: python3 -I tools/extraction/verify_quotes.py <pdf> <csv>
A quote passes if, whitespace-normalized, it appears on the cited page in either
pdftotext's plain or -layout output. Also reports quotes found on a different page.
"""
import csv
import re
import subprocess
import sys

OPERATOR_REQUIRED = ["filename", "operator", "country_iso3", "template_id", "commodity",
                     "conversion_process", "capacity_t_per_year", "start_year", "page", "quote"]
REQUIRED = ["filename", "field", "value", "page", "quote", "confidence", "basis", "borrower",
            "country_iso3", "commodity", "conversion_process", "data_year", "scale_note", "note"]


def pages(pdf: str, layout: bool) -> list[str]:
    args = ["pdftotext"] + (["-layout"] if layout else []) + [pdf, "-"]
    out = subprocess.run(args, capture_output=True, text=True, check=True).stdout
    return [norm(p) for p in out.split("\f")]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    pdf, path = sys.argv[1], sys.argv[2]
    plain, layout = pages(pdf, False), pages(pdf, True)
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    required = OPERATOR_REQUIRED if rows and "operator" in rows[0] else REQUIRED
    if rows:
        missing = [c for c in required if c not in rows[0]]
        assert not missing, f"{path}: missing columns {missing}"
    ok = wrong_page = absent = 0
    for r in rows:
        q, pg = norm(r["quote"]), int(r["page"])
        on_page = any(q in src[pg - 1] for src in (plain, layout) if 0 < pg <= len(src))
        if on_page:
            ok += 1
            continue
        hits = sorted({i + 1 for src in (plain, layout) for i, p in enumerate(src) if q and q in p})
        if hits:
            wrong_page += 1
            print(f"  WRONG PAGE  {r.get('field') or r.get('operator')} p{pg} -> found on {hits}: {q[:90]}")
        else:
            absent += 1
            print(f"  NOT FOUND   {r.get('field') or r.get('operator')} p{pg}: {q[:90]}")
    print(f"{path.rsplit('/', 1)[-1]}: {len(rows)} rows, {ok} verified, {wrong_page} wrong page, {absent} not found")


if __name__ == "__main__":
    main()
