"""Which poor-country exports boom? Signals known at the time, fitted on 1962+ history.

A boom: ten years on, the country's share of the world market has at least tripled (from a floor
of 0.01%) and exports are at least $100M a year higher, in constant dollars. Start and end are
three-year medians, so a one-year spike does not count.

The long history exists only in SITC codes, and converting recent trade to SITC splits some goods
at fixed rates (cars booked as trucks). So the model learns on SITC and today's ranking, and the
test of it, use HS headings. Signals are standardised within each classification.

A third of countries, chosen by a hash of the country code, are held back from every choice of
signal or rule. `held_back` marks them.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

SHARE_FLOOR = 1e-4
CASE = ["iso3", "code", "year"]
SIGNALS = [
    # the product
    "ln_world", "world_growth", "exporter_income", "concentration", "poor_share",
    "poor_share_change", "poor_booms", "incumbents_lost", "churn",
    # the country's position in it
    "ln_share", "relatedness", "group_share", "group_rca", "group_growth", "group_booms",
    "share_growth", "doubled", "import_cover", "regional_peers", "from_peak", "volatility",
    "years_exported",
]


@dataclass(frozen=True)
class Model:
    weights: np.ndarray  # intercept first, then one weight per signal, in SIGNALS order

    def score(self, d: pl.DataFrame) -> np.ndarray:
        return design(d) @ self.weights


def held_back(iso3: str) -> bool:
    return int(hashlib.sha256(f"esf-holdout-{iso3}".encode()).hexdigest(), 16) % 3 == 0


def _lag(d: pl.DataFrame, years: int, **cols: str) -> pl.DataFrame:
    """Columns as they stood `years` before each row's year."""
    return d.select("iso3", "code", pl.col("year") + years, **{k: pl.col(v)
                                                               for k, v in cols.items()})


def _median(*cols: str) -> pl.Expr:
    return pl.concat_list(cols).list.median()


def _is_boom(share_end: str, share_start: str, gain: pl.Expr, min_gain: float) -> pl.Expr:
    base = pl.max_horizontal(share_start, pl.lit(SHARE_FLOOR))
    return (pl.col(share_end) >= 3 * base) & (gain >= min_gain)


def signals(trade: pl.DataFrame, incomes: pl.DataFrame, region: dict[str, str]) -> pl.DataFrame:
    """One row per (iso3, code, year) with every signal, and `boom` where ten years have passed.

    trade: iso3, code, year, v, m (constant dollars), distance. incomes: iso3, year, y (share of US).
    """
    d = trade.join(incomes, on=["iso3", "year"], how="left").with_columns(
        g=pl.col("code").str.slice(0, 2),
        r=pl.col("iso3").replace_strict(region, default=None),
        world=pl.col("v").sum().over("code", "year"),
        relatedness=1 - (pl.col("distance").rank("average") - 1).over("code", "year")
        / pl.len().over("code", "year"),
    ).filter(pl.col("world") > 0).with_columns(s=pl.col("v") / pl.col("world"))

    past = d.filter(pl.col("v") > 0)
    s5 = past.join(_lag(past, 5, s5="s"), on=CASE, how="full", coalesce=True).with_columns(
        pl.col("s", "s5").fill_null(0)).with_columns(change=pl.col("s") - pl.col("s5"))
    moves = s5.group_by("code", "year").agg(
        incumbents_lost=-pl.col("change").filter((pl.col("change") < 0)
                                                 & (pl.col("s5") >= 0.03)).sum(),
        churn=pl.col("change").abs().sum() / 2)

    boomed = past.join(_lag(past, 10, s10="s"), on=CASE, how="left").with_columns(
        pl.col("s10").fill_null(0)).with_columns(
        boomed=_is_boom("s", "s10", pl.col("v"), 2e7))
    group_booms = boomed.group_by("iso3", "g", "year").agg(
        group_booms=pl.col("boomed").sum().cast(pl.Float64).log1p())
    poor_booms = boomed.filter(pl.col("y") < 0.3).group_by("code", "year").agg(
        poor_booms=pl.col("boomed").sum().cast(pl.Float64).log1p())

    product = d.group_by("code", "year").agg(
        ln_world=pl.col("world").first().log(),
        concentration=(pl.col("s") ** 2).sum(),
        exporter_income=(pl.col("s") * pl.col("y")).sum()
        / pl.col("s").filter(pl.col("y").is_not_null()).sum(),
        poor_share=pl.col("s").filter(pl.col("y") < 0.3).sum())
    product = product.join(
        product.select("code", pl.col("year") + 5, w5="ln_world"), on=["code", "year"], how="left"
    ).join(product.select("code", pl.col("year") + 10, p10="poor_share"), on=["code", "year"],
           how="left").with_columns(world_growth=pl.col("ln_world") - pl.col("w5"),
                                    poor_share_change=pl.col("poor_share") - pl.col("p10"))

    group = d.group_by("iso3", "g", "year").agg(gv=pl.col("v").sum()).with_columns(
        gs=pl.col("gv") / pl.col("gv").sum().over("g", "year"))
    group = group.join(group.select("iso3", "g", pl.col("year") + 5, gs5="gs"),
                       on=["iso3", "g", "year"], how="left").with_columns(
        group_growth=(pl.col("gs") / pl.max_horizontal("gs5", pl.lit(1e-7))).log().clip(-3, 3))

    history = pl.concat([_lag(past, k, sp="s") for k in range(1, 11)]).group_by(CASE).agg(
        peak=pl.col("sp").max(), years_exported=pl.len(), volatility=pl.col("sp").log().std())

    out = d.filter(pl.col("v") > 0).with_columns(
        regional_peers=pl.max_horizontal(
            pl.col("s").sum().over("r", "code", "year") - pl.col("s"), pl.lit(1e-4)).log(),
        group_share=((pl.col("v").sum().over("iso3", "g", "year") - pl.col("v"))
                     / (pl.col("v").sum().over("g", "year") - pl.col("world"))
                     .clip(1.0) + 1e-7).log(),
        import_cover=(pl.col("v") / (pl.col("m").fill_null(0) + 1e5)).log())
    for extra, on in ((product, ["code", "year"]), (moves, ["code", "year"]),
                      (poor_booms, ["code", "year"]), (group, ["iso3", "g", "year"]),
                      (group_booms, ["iso3", "g", "year"]), (history, CASE)):
        out = out.join(extra, on=on, how="left")
    for k in (1, 2, 3, 5, -9, -10, -11):
        name = f"m{k}" if k > 0 else f"p{-k}"
        out = out.join(_lag(past, k, **{f"v_{name}": "v", f"s_{name}": "s"}), on=CASE, how="left")
    out = out.with_columns(pl.col("^[vs]_[mp][0-9]+$").fill_null(0),
                           pl.col("group_booms", "poor_booms", "years_exported").fill_null(0))
    out = out.with_columns(
        ln_share=pl.col("s").log(),
        group_rca=pl.col("group_share") - pl.col("s").log(),
        share_growth=(pl.col("s") / pl.max_horizontal("s_m5", pl.lit(1e-6))).log().clip(-3, 3),
        doubled=((pl.col("s") >= 2 * pl.col("s_m5")) & (pl.col("s_m5") > 0)
                 & (pl.col("s") < 5e-3)).cast(pl.Float64),
        from_peak=(pl.col("s") / pl.max_horizontal("peak", "s")).log(),
        lowest4=pl.min_horizontal("v", "v_m1", "v_m2", "v_m3"),
        v_start=_median("v", "v_m1", "v_m2"), s_start=_median("s", "s_m1", "s_m2"),
        v_end=_median("v_p9", "v_p10", "v_p11"), s_end=_median("s_p9", "s_p10", "s_p11"))
    known = pl.col("year") <= pl.col("year").max() - 11
    return out.with_columns(boom=pl.when(known).then(
        _is_boom("s_end", "s_start", pl.col("v_end") - pl.col("v_start"), 100e6)))


def design(d: pl.DataFrame) -> np.ndarray:
    """Signals standardised within `d`, gaps set to the median, plus an intercept."""
    x = d.select(pl.col(SIGNALS).cast(pl.Float64).fill_nan(None)).with_columns(
        pl.all().fill_null(pl.all().median())).with_columns(pl.all().fill_null(0)).to_numpy()
    z = np.clip((x - x.mean(0)) / (x.std(0) + 1e-9), -4, 4)
    return np.column_stack([np.ones(len(z)), z])


def fit(d: pl.DataFrame, ridge: float = 50.0) -> Model:
    """Ridge logistic regression of `boom` on the signals."""
    x, y = design(d), d["boom"].to_numpy().astype(float)
    assert 0 < y.mean() < 1, "need booms and non-booms to learn from"
    penalty = ridge * np.eye(x.shape[1])
    penalty[0, 0] = 0
    w = np.zeros(x.shape[1])
    w[0] = np.log(y.mean() / (1 - y.mean()))
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(x @ w, -30, 30)))
        step = np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + penalty,
                               x.T @ (y - p) - penalty @ w)
        w += step
        if np.abs(step).max() < 1e-6:
            return Model(w)
    raise RuntimeError("logistic fit did not converge")


def pick(d: pl.DataFrame, score: np.ndarray, n: int, per_country: int, per_code: int
         ) -> pl.DataFrame:
    """The `n` best rows, at most `per_country` per country and `per_code` per product."""
    countries: dict[str, int] = {}
    codes: dict[str, int] = {}
    keep: list[int] = []
    iso3, code = d["iso3"].to_list(), d["code"].to_list()
    for i in np.argsort(-score, kind="stable").tolist():
        if countries.get(iso3[i], 0) < per_country and codes.get(code[i], 0) < per_code:
            countries[iso3[i]] = countries.get(iso3[i], 0) + 1
            codes[code[i]] = codes.get(code[i], 0) + 1
            keep.append(i)
            if len(keep) == n:
                break
    return d[keep]


def load(system: str) -> pl.DataFrame:
    """Signals for every poor-country export big enough to judge, in `sitc` or `hs` codes."""
    cfg, pq = settings()["backtest"]["booms"], paths().parquet
    src = cfg["systems"][system]
    geo = pl.read_parquet(pq / "dim_geography" / "*.parquet")
    real = pl.read_parquet(pq / "maddison" / "data.parquet")
    last = real.filter(pl.col("year") == real["year"].max())
    real = pl.concat([real, *(last.with_columns(year=pl.lit(last["year"][0] + k, pl.Int64))
                              for k in (1, 2))])  # hold incomes at their last known level
    incomes = real.join(real.filter(pl.col("iso3") == "USA").select("year", us="gdp_pc_real"),
                        on="year").select("iso3", "year", y=pl.col("gdp_pc_real") / pl.col("us"))
    skip = pl.any_horizontal(pl.col("code").str.starts_with(p) for p in src["exclude"])
    trade = (pl.scan_parquet(pq / src["table"] / "data.parquet")
               .select(iso3="country_iso3_code", code=src["code"],
                       year=pl.col("year").cast(pl.Int64),
                       v=pl.col("export_value").cast(pl.Float64).fill_null(0),
                       m=pl.col("import_value").cast(pl.Float64).fill_null(0), distance="distance")
               .filter((pl.col("code").str.len_chars() == 4) & ~skip).collect()
               .join(pl.read_parquet(pq / "us_deflator" / "data.parquet"), on="year")
               .with_columns(pl.col("v", "m") / pl.col("price")).drop("price"))
    reported = trade.filter(pl.col("v") > 0).group_by("iso3").agg(last_year=pl.col("year").max())
    machinery = pl.col("g").is_in(src["machinery"])
    return (signals(trade, incomes, dict(geo.select("iso3", "region_name").iter_rows()))
            .join(reported, on="iso3")
            .filter((pl.col("y") < cfg["income_max"]) & (pl.col("lowest4") >= cfg["min_usd"])
                    & (pl.col("s") < cfg["share_max"]) & (pl.col("world") >= cfg["min_world_usd"])
                    & ~pl.col("iso3").is_in(cfg["hubs"])
                    & (pl.col("year") >= pl.col("year").min() + 5))
            .with_columns(
                africa=pl.col("iso3").is_in(geo.filter("is_africa_in_scope")["iso3"].to_list()),
                held=pl.col("iso3").map_elements(held_back, return_dtype=pl.Boolean),
                # made there, not re-exported, and not already taking off
                screened=(pl.col("v") >= pl.col("m") * pl.when(machinery).then(1.0).otherwise(0.25))
                & (pl.col("s") <= 2 * pl.max_horizontal("s_m5", pl.lit(SHARE_FLOOR))),
                boom=pl.when(pl.col("last_year") >= pl.col("year") + 10).then("boom")))


def score_past(train: pl.DataFrame, everyone: pl.DataFrame, judged: pl.Expr, years: range, n: int,
               draws: int = 4000) -> dict:
    """Top-`n` lists of `judged` rows for past years against chance.

    Signals are standardised over `everyone`, as when ranking today. The range resamples whole
    countries."""
    booms: list[tuple[str, str]] = []
    by_country: dict[str, np.ndarray] = {}
    picks = 0
    for year in years:
        model = fit(train.filter(pl.col("boom").is_not_null() & (pl.col("year") <= year - 11)))
        now = everyone.filter((pl.col("year") == year) & pl.col("boom").is_not_null())
        pool = now.with_columns(z=pl.Series(model.score(now))).filter(
            pl.col("screened") & judged)
        if pool.height < n:
            continue
        top, chance = pick(pool, pool["z"].to_numpy(), n, 2, 2), pool["boom"].mean()
        picks += top.height
        booms += top.filter("boom").select("iso3", "code").rows()
        for iso3, boom in top.select("iso3", "boom").iter_rows():
            by_country[iso3] = by_country.get(iso3, np.zeros(2)) + (boom, chance)
    got = np.array(list(by_country.values()))
    rng = np.random.default_rng(0)
    sums = got[rng.integers(0, len(got), (draws, len(got)))].sum(axis=1)
    low, high = np.percentile(sums[:, 0] / sums[:, 1], [5, 95])
    return {"picks": picks, "booms": len(booms), "distinct_booms": len(set(booms)),
            "by_chance": got[:, 1].sum(), "times_chance": len(booms) / got[:, 1].sum(),
            "low90": low, "high90": high}


def run() -> dict[str, Path]:
    """Score the held-back countries, then rank today's African exports on customs codes."""
    cfg, reports = settings()["backtest"]["booms"], REPO_ROOT / "reports"
    sitc, hs = load("sitc"), load("hs")
    train = sitc.filter(~pl.col("held"))
    rows = []
    for name, d, first in (("sitc", sitc, 1980), ("hs", hs, 2000)):
        for scope, keep in (("africa", pl.col("africa")), ("all_poor", pl.lit(True))):
            rows.append({"codes": name, "countries": scope, "years": f"{first}-2013"}
                        | score_past(train, d, pl.col("held") & keep, range(first, 2014),
                                     cfg["test_n"]))
    names = (pl.read_parquet(paths().parquet / "atlas_hist_product_hs92" / "data.parquet")
               .filter(pl.col("product_level") == 4)
               .select(code="product_hs92_code", product="product_name_short").unique("code"))
    now = hs.filter(pl.col("year") == pl.col("year").max())
    model = fit(train.filter(pl.col("boom").is_not_null()))
    now = now.with_columns(z=pl.Series(model.score(now))).filter(pl.col("africa")).with_columns(
        percentile=100 * pl.col("z").rank() / pl.len()).filter("screened")
    split = pl.col("s") >= cfg["established_share"]
    lists = [pick(pool, pool["z"].to_numpy(), cfg["list_n"], 2, 2).with_columns(
                 list=pl.lit(label), rank=pl.int_range(1, cfg["list_n"] + 1))
             for label, pool in (("established", now.filter(split)),
                                 ("early", now.filter(~split & (pl.col("v") >= 2e6))))]
    out = {"heldback": reports / "booms_heldback_test.csv", "ranking": reports / "booms_ranking.csv"}
    pl.DataFrame(rows).write_csv(out["heldback"], float_precision=2)
    pl.concat(lists).join(names, on="code", how="left", maintain_order="left").select(
        "list", "rank", "iso3", hs4="code", product="product", percentile="percentile",
        exports_usd=pl.col("v").round(0), world_usd=pl.col("world").round(0), share="s",
        share_5y_ago="s_m5").write_csv(out["ranking"], float_precision=6)
    for r in rows:
        log.info("held back, %s, %s: %d booms in %d picks, %.1f by chance, %.1fx (%.1f-%.1f)",
                 r["countries"], r["codes"], r["booms"], r["picks"], r["by_chance"],
                 r["times_chance"], r["low90"], r["high90"])
    return out
