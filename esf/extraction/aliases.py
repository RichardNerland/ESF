"""Map the free-text `commodity` of extracted benchmarks to FAOSTAT items and HS6 codes.

seeds/benchmark_aliases.csv has one reviewed row per normalized commodity text. `price_form`
says whether a price for that text is in the same physical form as the FAOSTAT item's
producer price, which decides whether the two can be compared (price reconciliation, PRD 3.3):

- fao_basis:  same form (e.g. paddy rice vs FAOSTAT "Rice", which is paddy)
- other_form: same crop, different form (e.g. coffee cherry vs FAOSTAT green coffee)
- unclear:    the report does not say which form
- mixed:      several commodities, a conversion step, or not a commodity
- none:       no FAOSTAT crops/livestock item (fish, plantation timber)
"""

from __future__ import annotations

import re

import polars as pl

from esf.config import SEEDS_DIR

PRICE_FORMS = {"fao_basis", "other_form", "unclear", "mixed", "none"}


def norm_commodity(text: str | None) -> str | None:
    """Lower-case, trimmed, single-spaced: the join key between benchmarks and aliases."""
    if text is None:
        return None
    return re.sub(r"\s+", " ", text.strip().lower()) or None


def load() -> pl.DataFrame:
    df = pl.read_csv(SEEDS_DIR / "benchmark_aliases.csv", infer_schema=False)
    problems = validate(df)
    if problems:
        raise ValueError("benchmark_aliases.csv: " + "; ".join(problems))
    return df.with_columns(pl.col("fao_item_code").cast(pl.Int64))


def validate(df: pl.DataFrame) -> list[str]:
    problems = []
    if df["commodity_text"].is_duplicated().any():
        problems.append("duplicate commodity_text")
    bad_norm = [t for t in df["commodity_text"] if norm_commodity(t) != t]
    if bad_norm:
        problems.append(f"commodity_text not normalized: {bad_norm[:3]}")
    bad_form = set(df["price_form"]) - PRICE_FORMS
    if bad_form:
        problems.append(f"unknown price_form {sorted(bad_form)}")
    for row in df.iter_rows(named=True):
        has_item = bool(row["fao_item_code"])
        if row["price_form"] in {"fao_basis", "other_form", "unclear"} and not has_item:
            problems.append(f"{row['commodity_text']!r}: {row['price_form']} needs fao_item_code")
        if row["price_form"] in {"mixed", "none"} and has_item:
            problems.append(f"{row['commodity_text']!r}: {row['price_form']} must not map to an item")
        if row["hs6"] and not re.fullmatch(r"\d{6}", row["hs6"]):
            problems.append(f"{row['commodity_text']!r}: bad hs6 {row['hs6']!r}")
    return problems


def coverage(benchmarks: pl.DataFrame, aliases: pl.DataFrame) -> pl.DataFrame:
    """Benchmarks per price_form; 'unaliased' counts commodity texts missing from the seed."""
    keyed = benchmarks.with_columns(
        pl.col("commodity").map_elements(norm_commodity, return_dtype=pl.Utf8)
        .alias("commodity_text"))
    joined = keyed.join(aliases.select("commodity_text", "price_form"), on="commodity_text",
                        how="left")
    return (joined.with_columns(
        pl.when(pl.col("commodity_text").is_null()).then(pl.lit("no_commodity"))
        .when(pl.col("price_form").is_null()).then(pl.lit("unaliased"))
        .otherwise(pl.col("price_form")).alias("price_form"))
        .group_by("price_form").len().sort("len", descending=True))
