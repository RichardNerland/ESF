"""Reference code lists: UN M49 (with ISO-3), Comtrade reporters and Comtrade HS list."""

from __future__ import annotations

import json
import logging
from html.parser import HTMLParser
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths

log = logging.getLogger(__name__)

M49_URL = "https://unstats.un.org/unsd/methodology/m49/overview/"
COMTRADE_REPORTERS_URL = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
COMTRADE_HS_URL = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"

M49_COLUMNS = [
    "global_code", "global_name", "region_code", "region_name", "subregion_code",
    "subregion_name", "intermediate_region_code", "intermediate_region_name", "name",
    "m49_code", "iso2", "iso3", "is_ldc", "is_lldc", "is_sids",
]


def ref_dir() -> Path:
    d = paths().raw / "reference"
    d.mkdir(parents=True, exist_ok=True)
    return d


class _M49TableParser(HTMLParser):
    """Pulls rows out of the English download table on the UNSD M49 overview page."""

    def __init__(self) -> None:
        super().__init__()
        self.in_table = False
        self.in_cell = False
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "table" and dict(attrs).get("id") == "downloadTableEN":
            self.in_table = True
        elif self.in_table and tag == "tr":
            self._row = []
        elif self.in_table and tag == "td" and self._row is not None:
            self.in_cell, self._cell = True, []

    def handle_endtag(self, tag):
        if not self.in_table:
            return
        if tag == "td" and self.in_cell:
            self._row.append("".join(self._cell).strip())
            self.in_cell = False
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self.in_table = False

    def handle_data(self, data):
        if self.in_cell:
            self._cell.append(data)


def parse_m49_html(html: str) -> pl.DataFrame:
    p = _M49TableParser()
    p.feed(html)
    rows = [r for r in p.rows if len(r) == len(M49_COLUMNS) and r[0] != "Global Code"]
    if not rows:
        raise ValueError("M49 table not found; UNSD page layout may have changed")
    df = pl.DataFrame(rows, schema=M49_COLUMNS, orient="row")
    return df.with_columns(
        pl.col("m49_code").cast(pl.Int32),
        *(pl.col(c).replace("", None) for c in ("iso2", "iso3", "intermediate_region_name")),
        *(pl.col(c).str.strip_chars().eq("x").alias(c) for c in ("is_ldc", "is_lldc", "is_sids")),
    ).select("m49_code", "iso3", "iso2", "name", "region_name", "subregion_name",
             "intermediate_region_name", "is_ldc", "is_lldc", "is_sids")


def fetch_m49(refresh: bool = False) -> pl.DataFrame:
    dest = http.download(M49_URL, ref_dir() / "m49_overview.html", refresh=refresh)
    return parse_m49_html(dest.read_text(encoding="utf-8"))


def parse_comtrade_reporters(payload: dict) -> pl.DataFrame:
    rows = [
        {
            "comtrade_code": int(r["reporterCode"]),
            "iso3": (r.get("reporterCodeIsoAlpha3") or "").strip() or None,
            "comtrade_name": r.get("reporterDesc"),
            "is_group": bool(r.get("isGroup")),
            "is_current": not r.get("entryExpiredDate"),
        }
        for r in payload["results"]
    ]
    return pl.DataFrame(rows)


def fetch_comtrade_reporters(refresh: bool = False) -> pl.DataFrame:
    dest = http.download(COMTRADE_REPORTERS_URL, ref_dir() / "comtrade_reporters.json",
                         refresh=refresh)
    return parse_comtrade_reporters(json.loads(dest.read_text(encoding="utf-8-sig")))


def fetch_comtrade_hs(refresh: bool = False) -> pl.DataFrame:
    dest = http.download(COMTRADE_HS_URL, ref_dir() / "comtrade_hs.json", refresh=refresh)
    res = json.loads(dest.read_text(encoding="utf-8-sig"))["results"]
    return pl.DataFrame(
        [{"hs_code": r["id"], "hs_text": r["text"], "aggr_level": r.get("aggrLevel")}
         for r in res]
    )
