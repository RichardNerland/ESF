"""Farm price questions: hide what farmers were paid for one crop in one country, given the price of the same crop in other countries.

Official UN figures (FAOSTAT producer prices). Close to the farm price questions in costs.py, with far more of them. Whole countries go to
training or test. A country and crop that a costs test question asks about is left out, since that report may quote the same figure.
"""
from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Iterable
from pathlib import Path
from statistics import median

import polars as pl

from .costs import MIN_PEERS, MULTIPLES, PEERS, PLAIN, words
from .costs import is_test as test_report
from .questions import FARM_PRICES, Question, sig

NEAR_YEARS, YEARS_EACH, SAME_REGION = 3, 2, 6


def is_test(iso: str) -> bool:
    return int(hashlib.sha256(f"farm price {iso}".encode()).hexdigest(), 16) % 5 == 0


def load(parquet: Path) -> pl.DataFrame:
    geo = pl.read_parquet(parquet / "dim_geography/data.parquet").filter(pl.col("fao_area_code").is_not_null()).select("iso3", "fao_area_code", region="region_name")
    d = pl.read_parquet(parquet / "fao_production/dataset=PP/data.parquet").filter(pl.col("flag") == "A", pl.col("value") > 0)
    return d.join(geo, on="fao_area_code").unique(["iso3", "item", "year"], keep="first", maintain_order=True).select("iso3", "region", "item", "year", "value").sort("item", "iso3", "year")


def blocked(costs_test: Iterable[tuple[str | None, str | None]]) -> set[tuple[str, str]]:
    """Country and word pairs that the costs test asks about."""
    return {(iso, w) for iso, commodity in costs_test if iso for w in words({"commodity": commodity})}


def question(r: dict, others: list[dict], rng: random.Random, split: str) -> Question | None:
    """others: the same crop in training countries."""
    near: dict[str, dict] = {}
    for b in others:
        gap = abs(b["year"] - r["year"])
        if b["iso3"] == r["iso3"] or gap > NEAR_YEARS or b["value"] == r["value"]:
            continue
        if b["iso3"] not in near or gap < abs(near[b["iso3"]]["year"] - r["year"]):
            near[b["iso3"]] = b
    pool = list(near.values())
    rng.shuffle(pool)
    region = [b for b in pool if b["region"] == r["region"]][:SAME_REGION]
    peers = region + [b for b in pool if b not in region][:PEERS - len(region)]
    if len(peers) < MIN_PEERS:
        return None
    middle = median(b["value"] for b in peers)
    levels = tuple(sig(middle * m) for m in MULTIPLES)
    if len(set(levels)) < len(levels):
        return None
    lines = "\n".join(f"- {sig(b['value'], 3):g} ({b['item']}; {b['iso3']}; {b['year']}; observed)" for b in peers)
    prompt = (f"Estimate one number for a business plan: {PLAIN['farmgate_price_usd_per_t']}.\n\nWhat it is for: {r['item']}; {r['iso3']}; {r['year']}; observed\n\n"
              f"The same kind of number from other countries, same region first:\n{lines}\n\nCountries differ in quality, season and policy, so say how unsure you are.")
    logs, close = [math.log(b["value"] / middle) for b in peers], [math.log(b["value"] / middle) for b in region]
    mean = sum(logs) / len(logs)
    features = {"middle": math.log(middle), "spread": math.sqrt(sum((a - mean) ** 2 for a in logs) / len(logs)), "offset": mean, "region": float(len(region)),
                "region_offset": sum(close) / len(close) if close else 0.0, "year": float(r["year"])}
    return Question(id=f"p-{split}-{r['iso3']}-{r['item']}-{r['year']}", family=FARM_PRICES, group="all", cluster=r["iso3"], prompt=prompt, levels=levels, labels=tuple(f"{a:g}" for a in levels),
                    value=r["value"], features={k: round(v, 4) for k, v in features.items()})


def from_rows(rows: list[dict], shut: set[tuple[str, str]], seed: int = 0) -> dict[str, list[Question]]:
    rng = random.Random(seed)
    lines: dict[tuple[str, str], list[dict]] = {}
    pool: dict[str, list[dict]] = {}
    for r in rows:
        lines.setdefault((r["item"], r["iso3"]), []).append(r)
        if not is_test(r["iso3"]):
            pool.setdefault(r["item"], []).append(r)
    out: dict[str, list[Question]] = {"train": [], "test": []}
    for (item, iso), series in lines.items():
        split = "test" if is_test(iso) else "train"
        if split == "train" and any((iso, w) in shut for w in words({"commodity": item})):
            continue
        for r in rng.sample(series, min(YEARS_EACH, len(series))):
            q = question(r, pool.get(item, []), rng, split)
            if q:
                out[split].append(q)
    return {f"{FARM_PRICES}_{k}": v for k, v in out.items()}


def build(parquet: Path) -> dict[str, list[Question]]:
    d = pl.read_parquet(parquet / "extracted_benchmarks/data.parquet").filter(pl.col("parameter_name") == "farmgate_price_usd_per_t")
    asked = [(iso, c) for doc, iso, c in d.select("source_doc_id", "country_iso3", "commodity").iter_rows() if test_report(doc)]
    return from_rows(load(parquet).to_dicts(), blocked(asked))
