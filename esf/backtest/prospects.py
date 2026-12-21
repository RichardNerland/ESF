"""Prospects: which African export products to look at next (PRD section 1.1).

A long list from trade data, by three screens, for every African country x HS92 heading:
- plausible:  the country has exported it steadily (>= min_value_usd in each of the last four
              years) and is not mainly passing on imports;
- big TAM:    the world market is >= min_world_usd and reaching the target share would add at
              least min_headroom_usd a year;
- additional: under 1% of world exports, and its share has not already doubled in five years.
Headings a new venture could not start, or that we would not (mines, basic metals, cars,
tobacco...) are left out by seeds/prospect_exclusions.csv, with the reason for each.

What passes is ordered by headroom / GDP per person: how many average local incomes the extra
exports are worth (the PRD's score). `history` asks how the same rule would have done: lists as
of 2009-2014, scored ten years on. The screens give a field where about one in fifteen takes off
within ten years; the order inside it does no better than chance (nor did a logistic model on
share, trend, relatedness, peers and size). So the long list is a starting point for desk review,
not the answer. The reviewed 25 and their wording come only from data/prospects.yaml
(gitignored: the repository is public).
"""

from __future__ import annotations

import logging
from pathlib import Path

import polars as pl
import yaml

from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

HORIZON = 10


def panel(h4: pl.DataFrame, gdp: pl.DataFrame, africa: list[str],
          region_of: dict[str, str]) -> pl.DataFrame:
    """h4: iso3, hs4, year, value, imports, distance -> one row per country x heading x year with
    shares, the last-four-years minimum, five-year-ago share, and the outcome ten years on.
    Years a country does not report a heading count as zero exports."""
    keys = ["iso3", "hs4", "year"]
    d = h4.with_columns(
        pl.col("value").sum().over("hs4", "year").alias("world"),
        pl.col("value").sum().over("iso3", "year").alias("total"),
        ((-pl.col("distance")).rank("average").over("hs4", "year")
         / pl.col("distance").count().over("hs4", "year")).alias("related_pct"),
        pl.col("iso3").replace_strict(region_of, default="unknown").alias("region"),
        pl.col("iso3").is_in(africa).alias("africa"),
    ).filter(pl.col("world") > 0).with_columns(share=pl.col("value") / pl.col("world"))
    d = d.with_columns(peers=pl.col("share").sum().over("region", "hs4", "year") - pl.col("share"))

    def at(offset: int, name: str) -> pl.DataFrame:
        return d.select("iso3", "hs4", (pl.col("year") - offset).alias("year"),
                        pl.col("value").alias(f"value_{name}"),
                        pl.col("share").alias(f"share_{name}"))

    last = d["year"].max()
    for offset, name in ((-1, "l1"), (-2, "l2"), (-3, "l3"), (-5, "l5"), (HORIZON, "fwd")):
        d = d.join(at(offset, name), on=keys, how="left").with_columns(
            pl.col(f"value_{name}", f"share_{name}").fill_null(0))
    known = pl.col("year") + HORIZON <= last
    return d.join(gdp, on=["iso3", "year"], how="left").with_columns(
        min_value=pl.min_horizontal("value", "value_l1", "value_l2", "value_l3"),
        **{c: pl.when(known).then(pl.col(c)) for c in ("value_fwd", "share_fwd")})


def took_off(cfg: dict) -> pl.Expr:
    """Ten years on: at least twice the share, and at least min_headroom_usd more a year."""
    return ((pl.col("share_fwd") >= 2 * pl.max_horizontal("share", pl.lit(cfg["share_floor"])))
            & (pl.col("value_fwd") - pl.col("value") >= cfg["min_headroom_usd"]))


def candidates(d: pl.DataFrame, year: int, cfg: dict, excluded: list[str]) -> pl.DataFrame:
    """African country x heading rows in `year` that pass the three screens, best score first."""
    target = pl.min_horizontal(
        pl.max_horizontal(cfg["target_multiple"] * pl.col("share"), pl.lit(cfg["target_min"])),
        pl.lit(cfg["share_max"]))
    machinery = pl.col("hs4").str.slice(0, 2).is_in(["84", "85", "87", "90"])
    import_ratio = pl.when(machinery).then(cfg["export_import_min_machinery"]).otherwise(
        cfg["export_import_min"])
    out_of_scope = pl.any_horizontal(pl.lit(False), *(pl.col("hs4").str.starts_with(p)
                                                      for p in excluded))
    return (d.filter((pl.col("year") == year) & pl.col("africa") & pl.col("gdp_pc").is_not_null())
             .filter(~out_of_scope)
             .filter((pl.col("min_value") >= cfg["min_value_usd"])
                     & (pl.col("value") >= import_ratio * pl.col("imports"))
                     & (pl.col("world") >= cfg["min_world_usd"])
                     & (pl.col("share") < cfg["share_max"])
                     & (pl.col("share") <= cfg["max_recent_growth"] * pl.max_horizontal(
                         "share_l5", pl.lit(cfg["share_floor"]))))
             .with_columns(target_share=target)
             .with_columns(headroom=pl.col("target_share") * pl.col("world") - pl.col("value"))
             .filter(pl.col("headroom") >= cfg["min_headroom_usd"])
             .with_columns(score=pl.col("headroom") / pl.col("gdp_pc"))
             .sort("score", "iso3", "hs4", descending=[True, False, False]))


def pick(ranked: pl.DataFrame, n: int, per_country: int, per_heading: int) -> pl.DataFrame:
    """The first n rows, taking at most per_country and per_heading of each."""
    seen_c: dict[str, int] = {}
    seen_h: dict[str, int] = {}
    keep = []
    for i, (c, h) in enumerate(ranked.select("iso3", "hs4").iter_rows()):
        if seen_c.get(c, 0) < per_country and seen_h.get(h, 0) < per_heading:
            keep.append(i)
            seen_c[c] = seen_c.get(c, 0) + 1
            seen_h[h] = seen_h.get(h, 0) + 1
        if len(keep) == n:
            break
    return ranked[keep]


def history(d: pl.DataFrame, cfg: dict, excluded: list[str]) -> pl.DataFrame:
    """Per list year: take-offs in the pool, in the top 25, and expected from 25 at random."""
    rows = []
    for year in cfg["history_years"]:
        x = candidates(d, year, cfg, excluded).with_columns(y=took_off(cfg))
        top = pick(x, 25, cfg["per_country"], cfg["per_heading"])
        rows.append({"year": year, "pool": x.height, "pool_takeoffs": int(x["y"].sum()),
                     "pool_rate": x["y"].mean(), "top25_takeoffs": int(top["y"].sum()),
                     "expected_at_random": 25 * x["y"].mean()})
    return pl.DataFrame(rows)


def load() -> tuple[pl.DataFrame, dict, list[str]]:
    pq = paths().parquet
    geo = pl.read_parquet(pq / "dim_geography" / "*.parquet")
    h4 = (pl.scan_parquet(pq / "atlas_hist_hs92_4" / "data.parquet")
            .select(iso3="country_iso3_code", hs4="product_hs92_code", year="year",
                    value="export_value", imports="import_value", distance="distance")
            .filter(pl.col("hs4").str.contains(r"^\d{4}$") & (pl.col("hs4") != "9999")).collect())
    gdp = (pl.read_parquet(pq / "wdi" / "data.parquet")
             .filter(pl.col("indicator") == "gdp_per_capita_usd")
             .select("iso3", pl.col("year").cast(pl.Int64), pl.col("value").alias("gdp_pc")))
    d = panel(h4, gdp, geo.filter("is_africa_in_scope")["iso3"].to_list(),
              dict(geo.select("iso3", "region_name").iter_rows()))
    excluded = pl.read_csv(REPO_ROOT / "seeds" / "prospect_exclusions.csv",
                           schema_overrides={"prefix": pl.Utf8})["prefix"].to_list()
    return d, settings()["backtest"]["prospects"], excluded


def run() -> dict[str, Path]:
    d, cfg, excluded = load()
    pq, reports = paths().parquet, REPO_ROOT / "reports"
    names = (pl.read_parquet(pq / "atlas_hist_product_hs92" / "data.parquet")
               .filter(pl.col("product_level") == 4)
               .select(hs4="product_hs92_code", product="product_name_short").unique("hs4"))
    country = pl.read_parquet(pq / "dim_geography" / "*.parquet").select("iso3",
                                                                         country="short_name")
    ranked = candidates(d, d["year"].max(), cfg, excluded)
    longlist = (pick(ranked, cfg["longlist"], cfg["per_country"], cfg["per_heading"])
                .join(names, on="hs4", how="left", maintain_order="left")
                .join(country, on="iso3", how="left", maintain_order="left")
                .with_row_index("rank", offset=1)
                .select("rank", "iso3", "country", "hs4", "product", "year", "value", "imports",
                        "share", "share_l5", "world", "target_share", "headroom", "gdp_pc",
                        "related_pct", "peers", "score"))
    hist = history(d, cfg, excluded)
    out = {"longlist": reports / "prospects_longlist.csv",
           "history": reports / "prospects_history.csv"}
    longlist.write_csv(out["longlist"], float_precision=6)
    hist.write_csv(out["history"], float_precision=4)
    log.info("prospects: %d pass the screens, %d long-listed; past lists: %d take-offs in %d "
             "picks, %.1f expected at random", ranked.height, longlist.height,
             hist["top25_takeoffs"].sum(), 25 * hist.height, hist["expected_at_random"].sum())
    return out


SCORES = ["market", "plausible", "additional", "startable", "evidence"]


def best(longlist: pl.DataFrame, path: Path, cfg: dict) -> list[dict]:
    """The reviewed long list (data/prospects.yaml: one item per row, scores 0-2) with its trade
    figures, best first. `place` is 1..n for the chosen ones: 'keep' before 'maybe', then highest
    total score, then long-list rank; never a 'drop', at most best_per_country and best_per_heading of each."""
    items = {i["rank"]: i for i in yaml.safe_load(path.read_text())}
    rows = []
    for r in longlist.iter_rows(named=True):
        i = items.get(r["rank"])
        if i is None or (i["iso3"], i["hs4"]) != (r["iso3"], r["hs4"]):
            raise ValueError(f"no review of long-list row {r['rank']} {r['iso3']} {r['hs4']}")
        if set(i["scores"]) != set(SCORES) or not set(i["scores"].values()) <= {0, 1, 2}:
            raise ValueError(f"bad scores in review {r['rank']}: {i['scores']}")
        rows.append({**r, **{k: v for k, v in i.items() if k not in r}, "heading": r["product"],
                     "product": i["product"], "total": sum(i["scores"].values())})
    order = ["keep", "maybe", "drop"]
    rows.sort(key=lambda r: (order.index(r["verdict"]), -r["total"], r["rank"]))
    kept = pl.DataFrame([{"iso3": r["iso3"], "hs4": r["hs4"], "rank": r["rank"]}
                         for r in rows if r["verdict"] != "drop"],
                        schema={"iso3": pl.Utf8, "hs4": pl.Utf8, "rank": pl.Int64})
    chosen = pick(kept, cfg["best_n"], cfg["best_per_country"], cfg["best_per_heading"])
    place = {rank: n for n, rank in enumerate(chosen["rank"], start=1)}
    return [{**r, "place": place.get(r["rank"])} for r in rows]
