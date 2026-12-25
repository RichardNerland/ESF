"""Missing-number questions: hide one cost, price or yield from a report and estimate it from the same figure in other reports.

Whole reports go to either training or test. A report's own other figures are never shown.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median

import polars as pl

from .questions import COSTS, Question, sig

PLAIN = {
    "farmgate_price_usd_per_t": "price paid to the farmer, dollars a tonne", "fob_price_usd_per_t": "export price at the port, dollars a tonne",
    "processing_yield_t_per_t": "tonnes of product from one tonne of raw material", "sme_lending_rate": "yearly interest rate on loans to small firms, as a share",
    "post_harvest_loss_share": "share of the crop lost after harvest", "mes_capex_usd": "cost of building a plant, dollars",
    "labour_share_of_costs": "labour as a share of costs", "working_capital_days": "days of working capital", "sme_npl_share": "share of small-firm loans in default",
    "energy_kwh_per_mt": "electricity use, kWh a tonne", "farmer_payout_share": "farmer's share of the export price", "jobs_per_1000_t": "jobs for each 1,000 tonnes a year",
    "capex_usd_per_t_capacity": "building cost for each tonne of yearly capacity, dollars",
}
MULTIPLES, PEERS, MIN_PEERS, PER_REPORT = (0.25, 0.5, 1.0, 2.0, 4.0), 12, 4, 3
BY_PRODUCT = {"farmgate_price_usd_per_t", "fob_price_usd_per_t", "processing_yield_t_per_t", "energy_kwh_per_mt", "jobs_per_1000_t", "capex_usd_per_t_capacity"}  # meaningless without a like product
VAGUE = {"and", "the", "raw", "fresh", "dried", "processed", "products", "product", "whole", "organic", "conventional", "grade", "other", "from", "with", "seed"}


def is_test(doc: str) -> bool:
    return int(hashlib.sha256(doc.encode()).hexdigest(), 16) % 4 == 0


def words(r: dict) -> set[str]:
    return {w.removesuffix("s") for w in re.findall(r"[a-z]{3,}", (r["commodity"] or "").lower()) if w.removesuffix("s") not in VAGUE and w not in VAGUE}


def likeness(a: dict, b: dict) -> float:
    """4 to 8 for a like product, then up to 3 for the same process and country."""
    x, y = words(a), words(b)
    product = 4 + 4 * len(x & y) / len(x | y) if x & y else 0
    return product + sum(w for k, w in (("conversion_process", 2), ("country_iso3", 1)) if a[k] and a[k] == b[k])


def few_from_each(rows: list[dict]) -> list[dict]:
    seen: Counter[str] = Counter()
    out = []
    for r in rows:
        if seen[r["source_doc_id"]] < PER_REPORT:
            seen[r["source_doc_id"]] += 1
            out.append(r)
    return out


def describe(r: dict) -> str:
    return "; ".join(str(x) for x in (r["commodity"] or "product not stated", r["conversion_process"], r["country_iso3"] or "country not stated", r["data_year"], r["basis"]) if x)


def question(r: dict, pool: list[dict], n: int) -> Question | None:
    same = lambda b: b["value"] == r["value"] and (likeness(r, b) >= 4 or not words(r))  # the same figure quoted twice would give the answer away
    peers = [b for b in pool if b["source_doc_id"] != r["source_doc_id"] and b["parameter_name"] == r["parameter_name"] and b["unit"] == r["unit"] and not same(b)]
    peers = few_from_each(sorted(peers, key=lambda b: (-likeness(r, b), b["source_doc_id"], b["row"])))[:PEERS]
    if len(peers) < MIN_PEERS or (r["parameter_name"] in BY_PRODUCT and likeness(r, peers[0]) < 4):
        return None
    close = [b["value"] for b in peers if likeness(r, b) >= 4]
    middle = median(close or [b["value"] for b in peers])
    top = 1.0 if r["unit"] in ("share_0_1", "ratio") else math.inf
    levels = tuple(a for a in (sig(middle * m) for m in MULTIPLES) if a < top)
    if len(set(levels)) < 3:
        return None
    logs = [math.log(b["value"]) for b in peers]
    mean = sum(logs) / len(logs)
    prompt = (f"Estimate one number for a business plan: {PLAIN[r['parameter_name']]}.\n\nWhat it is for: {describe(r)}\n\n"
              "The same kind of number from other reports, closest match first:\n" + "\n".join(f"- {sig(b['value'], 3):g} ({describe(b)})" for b in peers)
              + "\n\nReports differ in place, year and quality, so say how unsure you are.")
    return Question(id=f"c-{n}", family=COSTS, group=r["parameter_name"], cluster=r["source_doc_id"], prompt=prompt, levels=levels, labels=tuple(f"{a:g}" for a in levels), value=r["value"],
                    features={"close": float(len(close)), "spread": round(math.sqrt(sum((a - mean) ** 2 for a in logs) / len(logs)), 4), "middle": round(math.log(middle), 4),
                              "offset": round(mean - math.log(middle), 4), "parameter": float(sorted(PLAIN).index(r["parameter_name"]))})


def build(parquet: Path) -> dict[str, list[Question]]:
    d = (pl.read_parquet(parquet / "extracted_benchmarks/data.parquet").with_row_index("row")
         .filter(pl.col("basis") != "scenario", pl.col("parameter_name").is_in(list(PLAIN)), pl.col("value") > 0))
    rows = d.select("row", "source_doc_id", "parameter_name", "unit", "value", "commodity", "conversion_process", "country_iso3", "data_year", "basis").to_dicts()
    train = [r for r in rows if not is_test(r["source_doc_id"])]
    out: dict[str, list[Question]] = {f"{COSTS}_train": [], f"{COSTS}_test": []}
    for r in rows:
        q = question(r, train, r["row"])  # test questions also see only training reports
        if q:
            out[f"{COSTS}_{'test' if is_test(r['source_doc_id']) else 'train'}"].append(q)
    return out
