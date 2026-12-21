"""Check live plans against the backtest (PRD section 9.5, applied forward).

A plan names a country, the HS92 codes of the product it wants to export (target) and of the raw
material (raw), and the chain (`family`, a name from seeds/backtest_chains.csv) whose history it
should be judged against. For the latest year of trade data, the plan gets the same four a-priori
screens the backtest calibrated, computed on its own 6-digit codes rather than the whole chain:

- feedstock: the country holds >= feedstock_share_min of world exports of the raw codes;
- nascent:   it holds a share of the target codes in [nascent_min, share_min);
- peers:     other countries in its region hold >= peer_share_min of the target codes;
- related:   its Atlas relatedness to the target's 4-digit codes is in the top quarter.

Each screen is shown with the chain's historical lift (growth definition, +10 years), and the
plan with the chain's boom rate for its exact combination of screens. The chain's attempts log
for the country (failures, claimed vs confirmed stages, conflicting outcomes) is attached.

Plans are private: they are read from data/plans.yaml (gitignored), never from the repo. A plan
with kind `non_trade` (for example carbon removal) has no trade screens; it gets the attempts and
the checklist only.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import yaml

from esf.backtest.all_products import CHAIN_LABELS
from esf.backtest.attempts import FAILED
from esf.backtest.screens import SCREENS, combo_key

REQUIRED = ("id", "name", "kind", "country", "family")


def load_plans(path: Path) -> dict:
    """data/plans.yaml -> {"plans": [...], "lessons": [...], "as_of": ...}; bad plans fail."""
    doc = yaml.safe_load(path.read_text())
    for p in doc["plans"]:
        missing = [k for k in REQUIRED if not p.get(k)]
        if missing:
            raise ValueError(f"plan {p.get('id')!r} lacks {missing}")
        if p["family"] not in CHAIN_LABELS:
            raise ValueError(f"plan {p['id']}: family {p['family']!r} is not a chain in "
                             "seeds/backtest_chains.csv")
        if p["kind"] not in ("trade", "non_trade"):
            raise ValueError(f"plan {p['id']}: kind must be trade or non_trade")
        if p["kind"] == "trade" and not (p.get("target_hs92") and p.get("raw_hs92")):
            raise ValueError(f"plan {p['id']}: a trade plan needs target_hs92 and raw_hs92")
        for code in p.get("target_hs92", []) + p.get("raw_hs92", []):
            if len(str(code)) != 6:
                raise ValueError(f"plan {p['id']}: HS92 codes must have 6 digits, got {code!r}")
    return doc


def code_series(cpy6: pl.DataFrame, codes: list[str]) -> pl.DataFrame:
    """iso3 x year exports summed over codes, with world share (cpy6: country_iso3_code,
    product_hs92_code, year, export_value)."""
    return (cpy6.filter(pl.col("product_hs92_code").is_in(codes))
                .group_by(pl.col("country_iso3_code").alias("iso3"), "year")
                .agg(pl.col("export_value").sum())
                .with_columns((pl.col("export_value") / pl.col("export_value").sum().over("year"))
                              .alias("world_share")))


def plan_screens(plan: dict, cpy6: pl.DataFrame, h4: pl.DataFrame, region_of: dict[str, str],
                 cfg: dict) -> dict:
    """One trade plan -> screen inputs and flags at the latest year, plus its share history."""
    iso3 = plan["country"]
    tgt, raw = code_series(cpy6, plan["target_hs92"]), code_series(cpy6, plan["raw_hs92"])
    year = int(tgt["year"].max())

    def share(df: pl.DataFrame, y: int, who: str) -> float:
        v = df.filter((pl.col("iso3") == who) & (pl.col("year") == y))["world_share"]
        return float(v[0]) if v.len() else 0.0

    region = region_of.get(iso3, "unknown")
    peers = tgt.filter((pl.col("year") == year) & (pl.col("iso3") != iso3)
                       & (pl.col("iso3").replace_strict(region_of, default="unknown") == region))
    hs4 = sorted({c[:4] for c in plan["target_hs92"]})
    rel = (h4.filter(pl.col("product_hs92_code").is_in(hs4) & (pl.col("year") == year)
                     & pl.col("distance").is_not_null())
             .group_by("country_iso3_code").agg((1 - pl.col("distance").mean()).alias("r"))
             .with_columns((pl.col("r").rank("average") / pl.len()).alias("pct")))
    pct = rel.filter(pl.col("country_iso3_code") == iso3)["pct"]
    inputs = {
        "year": year, "region": region,
        "target_share": share(tgt, year, iso3), "raw_share": share(raw, year, iso3),
        "peer_share": float(peers["world_share"].sum()),
        "related_pct": float(pct[0]) if pct.len() else None,
    }
    flags = {
        "feedstock": inputs["raw_share"] >= cfg["feedstock_share_min"],
        "nascent": cfg["nascent_min"] <= inputs["target_share"] < cfg["share_min"],
        "peers": inputs["peer_share"] >= cfg["peer_share_min"],
        "related": (inputs["related_pct"] or 0.0) >= cfg["related_pct_min"],
    }
    mine = lambda df: (df.filter(pl.col("iso3") == iso3).sort("year")
                         .select("year", "export_value", "world_share").to_dicts())
    years = sorted(tgt["year"].unique().to_list())
    fill = lambda rows: [dict({"year": y, "export_value": 0, "world_share": 0.0},
                              **{k: v for r in rows if r["year"] == y for k, v in r.items()})
                         for y in years]
    return {**inputs, "flags": flags, "n_screens": sum(flags.values()),
            "already_big": inputs["target_share"] >= cfg["share_min"],
            "target_series": fill(mine(tgt)), "raw_series": fill(mine(raw))}


def family_evidence(family: str, calibration: pl.DataFrame, definition: str = "growth",
                    horizon: int = 10) -> dict:
    """The chain's historical lift per screen and boom rate by number of screens passed."""
    cal = calibration.filter((pl.col("family") == family) & (pl.col("definition") == definition)
                             & (pl.col("horizon") == horizon))
    pick = lambda screen, value: cal.filter((pl.col("screen") == screen)
                                            & (pl.col("value") == value)).to_dicts()
    lifts = {s: (pick(s, "True") or [{}])[0] for s in SCREENS}
    by_n = {int(r["value"]): r for r in cal.filter(pl.col("screen") == "n_screens").to_dicts()}
    return {"definition": definition, "horizon": horizon,
            "lift": {s: r.get("lift") for s, r in lifts.items()},
            "rate_if_passed": {s: r.get("boom_rate") for s, r in lifts.items()},
            "n_if_passed": {s: r.get("n_country_years") for s, r in lifts.items()},
            "base_rate": next((r["base_rate"] for r in lifts.values() if r), None),
            "rate_by_n_screens": {k: v["boom_rate"] for k, v in by_n.items()},
            "n_by_n_screens": {k: v["n_country_years"] for k, v in by_n.items()}}


def plan_attempts(plan: dict, attempts: pl.DataFrame) -> dict:
    """The attempts log for the plan's country and chain."""
    a = attempts.filter((pl.col("country_iso3") == plan["country"])
                        & (pl.col("family") == plan["family"]))
    rows = (a.sort("start_year", nulls_last=True)
             .select("company", "start_year", "stage_reached", "stage_confirmed", "stage_basis",
                     "ended", "ended_year", "outcome_conflict", "source_types").to_dicts())
    return {"n": a.height, "n_failed": int(a["ended"].is_in(FAILED).sum()),
            "n_claimed": int((a["stage_basis"] == "claimed").sum()),
            "n_conflict": int(a["outcome_conflict"].sum()), "rows": rows}


def combo_evidence(family: str, flags: dict[str, bool], combos: pl.DataFrame,
                   definition: str = "growth") -> dict:
    """Historical boom rate for the plan's exact combination of screens, in its chain."""
    key = combo_key(flags)
    r = combos.filter((pl.col("family") == family) & (pl.col("combo") == key)
                      & (pl.col("definition") == definition))
    if r.height == 0:
        return {"combo": key, "n_country_years": 0, "n_booms": 0, "boom_rate": None}
    return {"combo": key, **r.select("n_country_years", "n_booms", "boom_rate").row(0, named=True)}


def evaluate(plans_doc: dict, cpy6: pl.DataFrame, h4: pl.DataFrame, region_of: dict[str, str],
             cfg: dict, calibration: pl.DataFrame, combos: pl.DataFrame,
             attempts: pl.DataFrame) -> list[dict]:
    out = []
    for p in plans_doc["plans"]:
        ev = family_evidence(p["family"], calibration)
        res = {"plan": p, "attempts": plan_attempts(p, attempts), "evidence": ev,
               "evidence_big": family_evidence(p["family"], calibration, "big")}
        if p["kind"] == "trade":
            res["screens"] = plan_screens(p, cpy6, h4, region_of, cfg)
            res["combo"] = combo_evidence(p["family"], res["screens"]["flags"], combos)
        out.append(res)
    return out
