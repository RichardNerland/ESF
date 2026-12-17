"""Pydantic models for Phase 2 benchmarks. Uncited numbers are rejected (PRD 3.2).

A benchmark record is one value of one codebook variable, extracted from one page of one
document, with the verbatim quote that supports it.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from esf.config import SEEDS_DIR

UNIT_BOUNDS: dict[str, tuple[float, float]] = {
    # Sanity bounds per canonical unit; values outside are rejected as likely unit errors.
    "share_0_1": (0.0, 1.0),
    "ratio": (0.0, 5.0),
    "usd": (0.0, 5e9),
    "usd_per_t": (0.0, 1e6),
    "usd_per_t_per_year": (0.0, 1e6),
    "kwh_per_t": (0.0, 1e5),
    "days": (0.0, 730.0),
    "months": (0.0, 120.0),
    "jobs_per_1000_t_per_year": (0.0, 1e5),
    "usd_per_t_km": (0.0, 10.0),
}


@lru_cache
def codebook() -> dict:
    return yaml.safe_load((SEEDS_DIR / "benchmark_codebook.yaml").read_text())


def variable_names() -> set[str]:
    return set(codebook()["variables"])


def _digits(text: str) -> set[str]:
    """Numbers appearing in text, normalised (commas and spaces in thousands removed)."""
    cleaned = re.sub(r"(?<=\d)[,\s](?=\d{3}\b)", "", text)
    return {m.rstrip("0").rstrip(".") or "0" for m in re.findall(r"\d+(?:\.\d+)?", cleaned)}


class BenchmarkRecord(BaseModel):
    source_doc_id: str = Field(min_length=1)
    page_num: int = Field(ge=1)
    verbatim_quote: str = Field(min_length=8)
    parameter_name: str
    value: float
    unit: str
    extraction_confidence: float = Field(ge=0.0, le=1.0)
    extractor: Literal["datamint", "manual", "agent"] = "datamint"
    basis: Literal["observed", "modelled", "scenario"] | None = None
    borrower: str | None = None
    extraction_run: str | None = None
    country_iso3: str | None = None
    commodity: str | None = None
    conversion_process: str | None = None
    data_year: int | None = Field(default=None, ge=1950, le=2100)
    data_period: str | None = None   # original multi-year text, e.g. "2015-2016"; data_year = start
    scale_note: str | None = None
    extractor_reasoning: str | None = None

    @field_validator("verbatim_quote")
    @classmethod
    def _quote(cls, v: str) -> str:
        v = " ".join(v.split())
        if not re.search(r"\d", v):
            raise ValueError("verbatim_quote contains no number; it cannot support a value")
        return v

    @field_validator("country_iso3")
    @classmethod
    def _iso3(cls, v: str | None) -> str | None:
        if v and not re.fullmatch(r"[A-Z]{3}|MULTI", v):
            raise ValueError(f"country_iso3 must be ISO-3 or MULTI, got {v!r}")
        return v

    @model_validator(mode="after")
    def _against_codebook(self) -> BenchmarkRecord:
        spec = codebook()["variables"].get(self.parameter_name)
        if spec is None:
            raise ValueError(f"unknown parameter {self.parameter_name!r} (not in codebook)")
        if self.unit != spec["unit"]:
            raise ValueError(f"{self.parameter_name}: unit must be {spec['unit']}, got {self.unit}")
        lo, hi = UNIT_BOUNDS[self.unit]
        if not lo <= self.value <= hi:
            raise ValueError(f"{self.parameter_name}: {self.value} outside [{lo}, {hi}] for "
                             f"{self.unit} (unit error?)")
        return self

    @property
    def number_in_quote(self) -> bool:
        """Soft check: does the quote contain the value (or its percent form)?"""
        nums = _digits(self.verbatim_quote)
        candidates = {self.value, self.value * 100, self.value / 1000, self.value / 1e6}
        return any(f"{c:.6f}".rstrip("0").rstrip(".") in nums for c in candidates)
