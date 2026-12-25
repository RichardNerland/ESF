"""History questions: a small export line in a poor country, and how big it is 5, 10 or 20 years later.

Country names and years are hidden, because the model has read about the past. Training lines resolve by the end of 2004; the test
starts from 2003 and 2013. Lines are sampled by their size at the start, never by what happened next; `weight` undoes the sampling.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from .questions import EXPORTS, Question, money, sig

FIRST, LAST = 1962, 2024
HUBS = ("BEL", "NLD", "LUX", "HKG", "SGP", "ARE", "PAN")
POOR, MIN_PEOPLE, SMALL, BIG = 8_000, 5e5, 5e6, 50e6
OUT2 = {"12", "27", "28", "32", "33", "34", "35", "68", "91", "93", "94", "95", "96", "97", "XX", "ZZ"}  # tobacco, minerals, fuels, metals, gold, arms
OUT3 = {"245", "246", "247", "667", "792", "793", "896"}  # raw logs, gems, aircraft, ships, art
BANDS = (0.0, 5e4, 2.5e5, 1e6, SMALL)
LEVELS = (1e6, 5e6, 10e6, 50e6, 250e6)
TRAIN = [(y, h) for h in (5, 10, 20) for y in range(1972, 2004 - h, 2)]  # the last outcome window is 2003-04
TEST = {"test_2003_20y": (2003, 20), "test_2013_10y": (2013, 10)}


def industry(code: str) -> str | None:
    if code[:2] in OUT2 or code[0] == "9" or code[:3] in OUT3:
        return None
    return "84" if code[:2] == "84" else code[:3]


@dataclass
class Trade:
    iso: np.ndarray
    ind: np.ndarray
    x: np.ndarray  # country x industry x year, constant 2023 dollars
    imports: np.ndarray
    total: np.ndarray
    gdp: np.ndarray  # country x year, real income a person
    people: np.ndarray
    region: dict[str, str]
    name: dict[str, str]

    def mean2(self, a: np.ndarray, y: int) -> np.ndarray:
        assert FIRST <= y < LAST
        return a[..., y - FIRST:y - FIRST + 2].mean(-1)

    def broken(self, y: int, end: int) -> np.ndarray:
        """Countries whose reporting jumped between y and end, such as the ex-Soviet states."""
        n = (self.x[..., max(y - FIRST - 1, 0):end - FIRST + 2] >= 2.5e5).sum(1)
        return (n[:, 1:] > 1.8 * n[:, :-1] + 15).any(1)


def load(parquet: Path) -> Trade:
    read = lambda name: pl.read_parquet(parquet / name / "data.parquet")
    price = dict(read("us_deflator").select("year", "price").iter_rows())
    f = {y: price[2023] / price[y] for y in range(FIRST, LAST + 1)}
    t = (pl.scan_parquet(parquet / "atlas_hist_sitc_4/data.parquet")
         .select(iso="country_iso3_code", code="product_sitc_code", year="year", x="export_value", m="import_value")
         .filter(pl.col("code").str.contains(r"^\d{4}$"), ~pl.col("iso").is_in(HUBS)).collect())
    t = t.with_columns(ind=pl.col("code").replace_strict({c: industry(c) for c in t["code"].unique()}, return_dtype=pl.String),
                       f=pl.col("year").replace_strict(f, return_dtype=pl.Float64))
    total = t.group_by("iso", "year").agg(x=(pl.col("x") * pl.col("f")).sum())
    t = t.filter(pl.col("ind").is_not_null()).group_by("iso", "ind", "year").agg(x=(pl.col("x") * pl.col("f")).sum(), m=(pl.col("m") * pl.col("f")).sum())
    iso, ind = np.array(sorted(t["iso"].unique())), np.array(sorted(t["ind"].unique()))
    x, m = (np.zeros((len(iso), len(ind), LAST - FIRST + 1)) for _ in range(2))
    at = np.searchsorted(iso, t["iso"].to_numpy()), np.searchsorted(ind, t["ind"].to_numpy()), t["year"].to_numpy() - FIRST
    x[at], m[at] = t["x"].fill_null(0).to_numpy(), t["m"].fill_null(0).to_numpy()

    def grid(d: pl.DataFrame, column: str) -> np.ndarray:
        a = np.zeros((len(iso), LAST - FIRST + 1))
        a[np.searchsorted(iso, d["iso"].to_numpy()), d["year"].to_numpy() - FIRST] = d[column].fill_null(0).to_numpy()
        return a

    total = total.filter(pl.col("iso").is_in(iso.tolist()))
    md = read("maddison").rename({"iso3": "iso"}).filter(pl.col("iso").is_in(iso.tolist()), pl.col("year").is_between(FIRST, LAST))
    names = (read("atlas_hist_product_sitc").filter(pl.col("product_level") == 4).select(code="product_sitc_code", name="product_name_short")
             .join(read("atlas_hist_sitc_world_4").filter(pl.col("year") == 2023).select(code="product_sitc_code", v="export_value"), on="code", how="left")
             .sort("v", descending=True, nulls_last=True))
    name: dict[str, list[str]] = {}
    for c, n in names.select("code", "name").iter_rows():
        if industry(c):
            name.setdefault(industry(c), []).append(n)
    region = dict(read("dim_geography").select("iso3", pl.coalesce("intermediate_region_name", "subregion_name")).iter_rows())
    return Trade(iso, ind, x, m, grid(total, "x"), grid(md, "gdp_pc_real"), grid(md, "population"), region,
                 {k: "clothing, all kinds" if k == "84" else "; ".join(v[:3]) for k, v in name.items()})


def cohort(t: Trade, base: int, years: int) -> pl.DataFrame:
    """Every small line in every poor country at the start, with its later size. The later size is the worse of two years."""
    v, end = t.mean2(t.x, base), base + years
    at = min(base, 2022) - FIRST  # Maddison stops in 2022
    poor = (t.gdp[:, at] > 0) & (t.gdp[:, at] < POOR) & (t.people[:, at] >= MIN_PEOPLE) & (t.iso != "CHN") & (t.mean2(t.total, base) > 0) & ~t.broken(base, end)
    later = t.x[..., end - FIRST:end - FIRST + 2].min(-1)
    c, p = np.nonzero(poor[:, None] & (v < SMALL))
    band = np.searchsorted(BANDS, v[c, p], side="right") - 1
    return pl.DataFrame({"c": c, "p": p, "band": band, "base": base, "years": years, "later": later[c, p]})


def sample(d: pl.DataFrame, n: int, seed: int) -> pl.DataFrame:
    """Equal numbers from each size band. weight = real lines each sampled line stands for."""
    parts = []
    for (_,), g in sorted(d.group_by("band"), key=lambda kv: kv[0]):
        k = min(len(g), n // (len(BANDS) - 1))
        parts.append(g.sort("c", "p", "base", "years").sample(k, seed=seed).with_columns(weight=pl.lit(len(g) / k)))
    return pl.concat(parts)


def question(t: Trade, r: dict, split: str) -> Question:
    c, p, y, h = r["c"], r["p"], r["base"], r["years"]
    past = t.x[c, p, y - FIRST - 9:y - FIRST + 2]
    now, old, world, world_old = (float(a) for a in (t.mean2(t.x, y)[c, p], t.mean2(t.x, y - 9)[c, p], t.mean2(t.x, y)[:, p].sum(), t.mean2(t.x, y - 9)[:, p].sum()))
    at = min(y, 2022) - FIRST
    gdp, gdp_old, people, total = float(t.gdp[c, at]), float(t.gdp[c, max(at - 9, 0)]), float(t.people[c, at]), float(t.mean2(t.total, y)[c])
    buys, others = float(t.mean2(t.imports, y)[c, p]), int((t.mean2(t.x, y)[:, p] >= BIG).sum())
    region = t.region.get(t.iso[c]) or "unknown region"
    grew = f"{100 * ((gdp / gdp_old) ** (1 / 9) - 1):.0f}% a year" if gdp_old > 0 else "unknown"
    prompt = (
        f"Forecast the yearly exports of one product group from one poor country, {h} years after the last figure below. "
        "The country and the years are hidden on purpose. All money is in constant 2023 dollars.\n\n"
        f"Product group: {t.name[t.ind[p]]}\nRegion: {region}\n"
        f"Income a person, real 2011 dollars: {sig(gdp):g} (growth over nine years: {grew})\nPeople: {sig(people, 1) / 1e6:g} million\n"
        f"The country's total goods exports a year: {money(total)}\n"
        f"Exports of this group in each of the last 11 years, oldest first: {', '.join(money(float(a)) for a in past)}\n"
        f"The country's imports of this group a year: {money(buys)}\n"
        f"World exports of this group a year: {money(world)}, against {money(world_old)} nine years earlier\n"
        f"Countries exporting $50M or more of it a year: {others}\n\n"
        f"The number to forecast: exports of this group {h} years after the last two years shown, taking the lower of two years in a row.")
    lg = np.log1p
    features = {"now": lg(now), "growth": lg(now) - lg(old), "world": lg(world), "world_growth": lg(world) - lg(world_old), "gdp": np.log(gdp),
                "gdp_growth": np.log(gdp / gdp_old) if gdp_old > 0 else 0.0, "people": np.log(people), "total": lg(total), "imports": lg(buys), "others": others, "years": h}
    return Question(id=f"x-{split}-{t.iso[c]}-{t.ind[p]}-{y}-{h}", family=EXPORTS, group=f"{h}y-band{r['band']}", cluster=str(t.iso[c]), prompt=prompt, levels=LEVELS,
                    labels=tuple(money(a) for a in LEVELS), value=float(r["later"]), weight=float(r["weight"]), features={k: round(float(a), 4) for k, a in features.items()})


def build(parquet: Path, n_train: int, n_test: int, seed: int = 0) -> dict[str, list[Question]]:
    t = load(parquet)
    assert max(y + h + 1 for y, h in TRAIN) <= 2004
    sets = {"train": sample(pl.concat([cohort(t, y, h) for y, h in TRAIN]), n_train, seed)}
    sets |= {k: sample(cohort(t, *v), n_test, seed) for k, v in TEST.items()}
    return {f"{EXPORTS}_{k}": [question(t, r, k) for r in d.iter_rows(named=True)] for k, d in sets.items()}
