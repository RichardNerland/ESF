"""Fresh questions: what the EU buys from a poor country in the next two months, from Eurostat's monthly customs data.

The test months, September and October 2026, came out after Inkling 2 Small's stated knowledge cutoff of 15 September 2026, so the model cannot
have seen them. `live` questions cover months nobody has published yet.
"""
from __future__ import annotations

import csv
import io
import time
from pathlib import Path

import httpx
import numpy as np
import polars as pl

from .questions import EU, Question, money

URL = "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/ds-045409/M.EU27_2020.{partners}.{products}.1.VALUE_IN_EUROS"
START, MULTIPLES, HISTORY = "2022-01", (0.25, 0.5, 1.0, 2.0, 4.0), 24
TRAIN = ("2024-01", "2024-04", "2024-07", "2024-10", "2025-01", "2025-04", "2025-07", "2025-10", "2026-01", "2026-04")  # first month of each pair
TEST, LIVE = "2026-09", "2026-11"
OUT = {"24", "25", "26", "27", "71", "72", "74", "75", "76", "78", "79", "80", "81", "88", "89", "93", "97", "98", "99"}
CHUNK = 12


def shift(month: str, k: int) -> str:
    n = int(month[:4]) * 12 + int(month[5:]) - 1 + k
    return f"{n // 12}-{n % 12 + 1:02d}"


def targets(parquet: Path, n_products: int = 240) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Poor countries (ISO2 -> ISO3, name) and the products they sell most, leaving out fuels, metals and gold."""
    read = lambda name: pl.read_parquet(parquet / name / "data.parquet")
    md = read("maddison").filter(pl.col("year") == 2022, pl.col("gdp_pc_real") < 8_000, pl.col("population") >= 5e5)
    geo = read("dim_geography").filter(pl.col("iso3").is_in(md["iso3"].to_list()), pl.col("iso2").is_not_null())
    places = {a: (b, c) for a, b, c in geo.select("iso2", "iso3", "short_name").sort("iso2").iter_rows()}
    t = (pl.scan_parquet(parquet / "atlas_hist_hs92_4/data.parquet")
         .filter(pl.col("year") == 2024, pl.col("country_iso3_code").is_in([b for b, _ in places.values()]), pl.col("product_hs92_code").str.contains(r"^\d{4}$"), ~pl.col("product_hs92_code").str.slice(0, 2).is_in(list(OUT)))
         .group_by("product_hs92_code").agg(n=(pl.col("export_value") >= 1e6).sum()).collect().sort("n", "product_hs92_code", descending=[True, False]).head(n_products))
    names = dict(read("atlas_hist_product_hs92").filter(pl.col("product_level") == 4).select("product_hs92_code", "product_name_short").iter_rows())
    return places, {c: names[c] for c in sorted(t["product_hs92_code"])}


def parse_csv(text: str) -> list[tuple[str, str, str, float]]:
    assert text.startswith("DATAFLOW,"), text[:300]  # a queued reply is XML
    return [(r["partner"], r["product"], r["TIME_PERIOD"], float(r["OBS_VALUE"])) for r in csv.DictReader(io.StringIO(text)) if r["OBS_VALUE"]]


def fetch(cache: Path, places: list[str], products: list[str]) -> pl.DataFrame:
    """Download once, one small file per dozen products. Delete the folder to refresh."""
    cache.mkdir(parents=True, exist_ok=True)
    rows = []
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        for i in range(0, len(products), CHUNK):
            part = products[i:i + CHUNK]
            path = cache / f"{part[0]}_{part[-1]}.csv"
            if not path.exists():
                r = client.get(URL.format(partners="+".join(places), products="+".join(part)), params={"startPeriod": START, "format": "SDMX-CSV"})
                r.raise_for_status()
                parse_csv(r.text)  # refuse to cache an error page
                path.write_text(r.text, encoding="utf-8")
                time.sleep(0.5)
            rows += parse_csv(path.read_text(encoding="utf-8"))
    return pl.DataFrame(rows, schema=["iso2", "hs4", "month", "eur"], orient="row")


def question(iso: str, country: str, hs4: str, product: str, v: dict[str, float], first: str, last_data: str, split: str) -> Question | None:
    """v holds every month with trade; a missing month up to last_data means no trade."""
    past = [v.get(shift(first, k), 0.0) for k in range(-1 - HISTORY, -1)]  # leaves a one-month gap, since customs data comes out late
    year_ago, recent = sum(v.get(shift(first, k), 0.0) for k in (-12, -11)), 2 * sum(past[-6:]) / 6
    if sum(past[-12:]) < 5e4:
        return None
    middle = max(year_ago, recent, 1_000.0)
    levels, second = tuple(middle * m for m in MULTIPLES), shift(first, 1)
    labels = tuple(money(a, "€") for a in levels)
    if len(set(labels)) < len(labels):
        return None
    prompt = (f"Forecast how much the EU will import of one product from {country} in {first} and {second} together, in euros.\n\nProduct: {product} (HS {hs4})\n"
              f"Monthly imports, {shift(first, -1 - HISTORY)} to {shift(first, -2)}, oldest first: {', '.join(money(a, '€') for a in past)}\n"
              f"The same two months a year earlier: {money(year_ago, '€')} in total\n\nThe number to forecast is the two-month total in Eurostat's customs data.")
    lg, a = np.log1p, np.array(past)
    features = {"middle": lg(middle), "year_ago": lg(year_ago) - lg(middle), "recent": lg(recent) - lg(middle), "last": lg(2 * a[-1]) - lg(middle), "trend": lg(a[-12:].sum()) - lg(a[:12].sum()),
                "zeros": float((a == 0).mean()), "spread": float(np.std(lg(a))), "month": float(first[5:]), "chapter": float(hs4[:2])}
    value = sum(v.get(m, 0.0) for m in (first, second)) if second <= last_data else None
    return Question(id=f"e-{split}-{iso}-{hs4}-{first}", family=EU, group="all", cluster=iso, prompt=prompt, levels=levels, labels=labels, value=value, features={k: round(float(x), 4) for k, x in features.items()})


def build(parquet: Path, cache: Path) -> dict[str, list[Question]]:
    places, products = targets(parquet)
    d = fetch(cache, list(places), list(products))
    last = d["month"].max()
    assert last >= shift(TEST, 1), f"Eurostat data stops at {last}"
    series: dict[tuple[str, str], dict[str, float]] = {}
    for iso2, hs4, month, eur in d.iter_rows():
        series.setdefault((iso2, hs4), {})[month] = eur
    out: dict[str, list[Question]] = {f"{EU}_{k}": [] for k in ("train", "test", "live")}
    for (iso2, hs4), v in sorted(series.items()):
        for split, months in (("train", TRAIN), ("test", (TEST,)), ("live", (LIVE,))):
            for m in months:
                q = question(*places[iso2], hs4, products[hs4], v, m, last, split)
                if q:
                    out[f"{EU}_{split}"].append(q)
    assert all(q.value is not None for k in ("train", "test") for q in out[f"{EU}_{k}"])
    return out
