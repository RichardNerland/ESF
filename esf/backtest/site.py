"""The ESF evidence site (PRD section 9.7): backtest findings across all products and chains, the
attempts log, the scoping checklist, and checks of the team's current plans, in one static page.

Python assembles everything into data/site/data.json (summary tables, chain series, plans) and
data/site/attempts.json (the attempts log); data/site/index.html is the page template
(esf/backtest/site_template.html) that renders them. No build step and no dependencies.

Plans, lessons and their wording come only from data/plans.yaml (gitignored): the repository is
public, the plans are not. Without that file the site has no plans or lessons views.
Quotes are never shown: the site shows each attempt's source types, not its text.
"""

from __future__ import annotations

import html
import json
import logging
import math
import re
import shutil
from pathlib import Path

import polars as pl
import yaml

from esf.backtest import plans as P
from esf.backtest import prospects
from esf.backtest.all_products import CHAIN_LABELS
from esf.backtest.attempts import FAILED
from esf.backtest.screens import SCREENS
from esf.config import REPO_ROOT, paths, settings

log = logging.getLogger(__name__)

TEMPLATE = Path(__file__).with_name("site_template.html")
RAW_LIFT_MATTERS = 1.5    # ask for supply evidence where a raw base raised the odds this much
SCREEN_LABELS = {"feedstock": "Raw-material exporter", "nascent": "Already exports a little",
                 "peers": "Regional peers export it", "related": "Highly related (Atlas)"}


def md_to_html(md: str) -> str:
    """The small Markdown subset our docs use: #/## headings, '- ' bullets (with continuation
    lines), paragraphs, simple tables, **bold**, *italic* and `code`. Text is escaped first."""
    out, para, items, table = [], [], [], []

    def inline(t: str) -> str:
        t = html.escape(t, quote=False)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", t)

    def flush():
        if table:
            head, *body = [[inline(c.strip()) for c in r.strip("|").split("|")] for r in table
                           if not re.fullmatch(r"[|\s:-]+", r)]
            out.append('<div class="scroll"><table class="stack"><thead><tr>'
                       + "".join(f"<th>{c}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>"
                                 for r in body) + "</tbody></table></div>")
            table.clear()
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in md.splitlines():
        s = line.strip()
        if not s:
            flush()
        elif s.startswith("|"):
            if para or items:
                flush()
            table.append(s)
        elif s.startswith("## "):
            flush()
            out.append(f"<h3>{inline(s[3:])}</h3>")
        elif s.startswith("# "):
            flush()
        elif s.startswith("- "):
            if para:
                flush()
            items.append(s[2:])
        elif items and line.startswith("  "):
            items[-1] += " " + s
        else:
            para.append(s)
    flush()
    return "\n".join(out)


def plan_questions(res: dict, cfg: dict) -> list[dict]:
    """What the backtest says to check next for one plan: [{text, ref}] (ref = checklist
    section). General rules on the plan's screens, its chain's history and its attempts."""
    p, a, q = res["plan"], res["attempts"], []
    if p["kind"] == "non_trade":
        q.append({"text": "Not a traded good, so the trade screens do not apply. Test buyer "
                          "demand and verification directly, and name who has tried it before.",
                  "ref": 7})
    else:
        s = res["screens"]
        share, nmin = s["target_share"], cfg["nascent_min"]
        recent = [r["export_value"] for r in s["target_series"][-6:]]
        if s["flags"]["nascent"]:
            q.append({"text": "It already exports a little. Ask those exporters, and separately "
                              "their buyers and suppliers, what stops them exporting more.",
                      "ref": 5})
        elif share < nmin:
            q.append({"text": f"Exports are {share * 100:.3f}% of world trade in these codes, "
                              f"below the {nmin * 100:.2f}% where the nascent signal starts. "
                              "Find who exports today, and why not more.", "ref": 1})
        if recent and recent[0] > 0:
            q.append({"text": f"Exports in these codes went from ${recent[0] / 1e6:.1f}M to "
                              f"${recent[-1] / 1e6:.1f}M over the last five years. Check how "
                              "much of that is your product.", "ref": 1})
        raw, big = res["evidence"], res["evidence_big"]
        lift = raw["lift"]["feedstock"]
        if not s["flags"]["feedstock"] and lift is not None and lift >= RAW_LIFT_MATTERS:
            q.append({"text": "No raw-material base shows in trade data. In this chain, "
                              f"countries with one boomed at {lift:.1f} times the base rate. "
                              "Show the supply exists at the volume needed (harvests, named "
                              "suppliers).", "ref": 2})
        if big["n_if_passed"]["feedstock"] and big["rate_if_passed"]["feedstock"] == 0:
            q.append({"text": f"None of the {big['n_if_passed']['feedstock']} past country-years "
                              "with a raw-material base in this chain reached 1% of world trade "
                              "and tripled its share within 10 years. Size the case to growth, "
                              "not a world-share jump.", "ref": 7})
        if p.get("code_note"):
            q.append({"text": p["code_note"], "ref": 1})
    if a["n_failed"]:
        q.append({"text": f"{a['n_failed']} documented failure(s) in this country and chain. "
                          "The pitch should say why this attempt is different.", "ref": 6})
    if a["n_claimed"]:
        q.append({"text": f"{a['n_claimed']} of {a['n']} logged attempts here rest on claims "
                          "only. Confirm key firms with people outside their management.",
                  "ref": 4})
    q.append({"text": "Who will run the plant, and has it run a season without support?",
              "ref": 5})
    return q


def chain_blocks(t: dict) -> list[dict]:
    """One block per chain, in CHAIN_LABELS (HS) order: who boomed in the processed product
    (either definition, hubs excluded), the five highest world-share series among them, the
    lift of each screen, and the reverse test."""
    up = lambda df: df.filter((pl.col("role") == "upgraded") & ~pl.col("iso3").is_in(t["hubs"]))
    booms = up(t["outcomes"]).group_by("family", "iso3").agg(
        pl.col("boom_t10").fill_null(False).any().alias("big"),
        pl.col("grow_t10").fill_null(False).any().alias("growth"),
    ).filter(pl.col("big") | pl.col("growth"))
    exports = up(t["exports"])
    ranked = booms.join(exports.group_by("family", "iso3").agg(pl.col("world_share").max()
                                                               .alias("peak")),
                        on=["family", "iso3"]).sort("peak", "iso3", descending=[True, False])
    years = sorted(exports["year"].unique().to_list())
    share = {(f, i, y): v for f, i, y, v in exports.join(booms, on=["family", "iso3"])
             .select("family", "iso3", "year", "world_share").iter_rows()}
    cal = t["calibration"].filter((pl.col("horizon") == 10) & (pl.col("value") == "True"))
    lifts: dict[tuple, list] = {}
    for r in cal.iter_rows(named=True):
        lifts.setdefault((r["family"], r["definition"]), []).append(
            {"screen": r["screen"], "lift": r["lift"], "rate": r["boom_rate"],
             "base": r["base_rate"], "n": r["n_country_years"], "booms": r["n_booms"]})
    name = lambda iso3: t["names"].get(iso3, iso3)
    out = []
    for fam, label in CHAIN_LABELS.items():
        rows = ranked.filter(pl.col("family") == fam).to_dicts()
        out.append({
            "family": fam, "label": label, "years": years,
            "series": [{"iso3": r["iso3"], "name": name(r["iso3"]),
                        "values": [share.get((fam, r["iso3"], y), 0.0) for y in years]}
                       for r in rows[:5]],
            "booms": [{"iso3": r["iso3"], "name": name(r["iso3"]), "big": r["big"],
                       "growth": r["growth"]} for r in rows],
            "lifts": {d: sorted(lifts[(fam, d)], key=lambda r: SCREENS.index(r["screen"]))
                      for d in ("growth", "big")},
            "reverse": t["reverse"].filter((pl.col("family") == fam) & pl.col("value")
                                           & (pl.col("horizon") == 10)).to_dicts()})
    return out


def attempt_coverage(attempts: pl.DataFrame) -> list[dict]:
    """Attempts per chain (HS order) by the kind of source that found them: how much of the log
    rests on each, and where the failures come from."""
    has = lambda kind: pl.col("source_types").str.contains(kind).sum().cast(pl.Int64)
    n = {r["family"]: r for r in attempts.group_by("family").agg(
        pl.len().alias("n"), has("dfi_commitment").alias("commitments"),
        has("report_operator").alias("reports"), has("search_").alias("searches"),
        pl.col("ended").is_in(FAILED).sum().cast(pl.Int64).alias("failed")).to_dicts()}
    none = {"n": 0, "commitments": 0, "reports": 0, "searches": 0, "failed": 0}
    return [{**none, **n.get(f, {}), "family": f, "label": label}
            for f, label in CHAIN_LABELS.items()]


def all_products(reports: Path, horizon: int = 10) -> dict:
    """Summary tables from the all-products backtest (esf/backtest/all_products.py)."""
    rd = lambda name: pl.read_csv(reports / name)
    at = lambda d, definition="growth": d.filter((pl.col("definition") == definition)
                                                  & (pl.col("horizon") == horizon))
    sec = at(rd("backtest_all_products_by_section.csv")).filter(
        pl.col("screen").is_in(["nascent", "related", "peers"]) & (pl.col("value") == "True"))
    n_all = at(rd("backtest_all_products_by_section.csv")).filter(
        pl.col("screen") == "nascent").group_by("section").agg(
        pl.col("n_country_years").sum().alias("n"), pl.col("n_booms").sum().alias("booms"),
        pl.col("base_rate").first().alias("base"))
    sections = []
    for r in n_all.sort("section").iter_rows(named=True):
        lifts = {x["screen"]: x["lift"] for x in sec.filter(pl.col("section") == r["section"])
                 .iter_rows(named=True)}
        rates = {x["screen"]: x["boom_rate"] for x in sec.filter(pl.col("section") == r["section"])
                 .iter_rows(named=True)}
        sections.append({**r, "lift": lifts, "rate": rates})
    bands = at(rd("backtest_all_products_share_bands.csv"))
    chains = at(rd("backtest_chains_calibration.csv"), "big").filter(
        (pl.col("screen") == "feedstock") & (pl.col("value") == "True"))
    grow = at(rd("backtest_chains_calibration.csv")).filter(
        (pl.col("screen") == "feedstock") & (pl.col("value") == "True"))
    rev = at(rd("backtest_chains_reverse.csv")).filter(pl.col("value"))
    nas = dict(at(rd("backtest_chains_calibration.csv")).filter(
        (pl.col("screen") == "nascent") & (pl.col("value") == "True"))
        .select("family", "lift").iter_rows())
    g = {r["family"]: r for r in grow.iter_rows(named=True)}
    v = {r["family"]: r for r in rev.iter_rows(named=True)}
    return {
        "sections": sections,
        "nascent_related": at(rd("backtest_all_products_nascent_related.csv")).to_dicts(),
        "bands": bands.to_dicts(),
        "chains": [{"family": r["family"], "label": CHAIN_LABELS[r["family"]],
                    "big_lift": r["lift"], "big_n": r["n_country_years"],
                    "big_booms": r["n_booms"],
                    "growth_lift": g.get(r["family"], {}).get("lift"),
                    "nascent_growth_lift": nas.get(r["family"]),
                    "reverse_lift": v.get(r["family"], {}).get("lift")}
                   for r in chains.sort(pl.col("family").cast(pl.Enum(list(CHAIN_LABELS))))
                   .iter_rows(named=True)]}


def prospects_block(reports: Path, reviews: Path, cfg: dict) -> dict:
    """The long list and past record from the reports, and the reviewed list if there is one."""
    longlist = pl.read_csv(reports / "prospects_longlist.csv", schema_overrides={"hs4": pl.Utf8})
    if not reviews.exists():
        log.warning("site: no %s, so no prospects view", reviews)
    return {"history": pl.read_csv(reports / "prospects_history.csv").to_dicts(),
            "rows": prospects.best(longlist, reviews, cfg) if reviews.exists() else []}


def ranking_block(reports: Path, path: Path) -> dict | None:
    """The reviewed ranking (private, gitignored) with the held-back test of the model."""
    if not path.exists():
        log.warning("site: no %s, so no ranking view", path)
        return None
    doc = yaml.safe_load(path.read_text())
    places = [r["place"] for r in doc["rows"]]
    if places != list(range(1, len(places) + 1)):
        raise ValueError(f"{path}: places must run 1, 2, 3 in order, got {places}")
    return {**doc, "test": pl.read_csv(reports / "booms_heldback_test.csv").to_dicts()}


def attempts_rows(attempts: pl.DataFrame, names: dict[str, str]) -> list[dict]:
    return [{"family": r["family"], "chain": CHAIN_LABELS[r["family"]],
             "country": names.get(r["country_iso3"], r["country_iso3"]),
             "iso3": r["country_iso3"], "company": r["company"], "start": r["start_year"],
             "stage": r["stage_reached"], "confirmed": r["stage_confirmed"],
             "basis": r["stage_basis"], "ended": r["ended"], "ended_year": r["ended_year"],
             "conflict": r["outcome_conflict"], "sources": r["source_types"],
             "n_sources": r["n_sources"]}
            for r in attempts.sort("family", "country_iso3", "start_year",
                                   nulls_last=True).iter_rows(named=True)]


def _clean(o):
    """JSON-safe: floats rounded, NaN -> None."""
    if isinstance(o, float):
        return None if math.isnan(o) else round(o, 6)
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    return o


def run() -> Path:
    pq, data_dir = paths().parquet, paths().data
    read = lambda name: pl.read_parquet(pq / name / "*.parquet")
    bt = settings()["backtest"]
    cfg = {**bt["boom"], **bt["screens"]}
    hubs = bt["re_export_hubs"]
    geo = read("dim_geography")
    names = dict(geo.select("iso3", "short_name").iter_rows())
    region_of = dict(geo.select("iso3", "region_name").iter_rows())
    chain_cal = read("backtest_chain_calibration")
    t = {"outcomes": read("backtest_chain_outcomes"), "exports": read("backtest_chain_exports"),
         "calibration": chain_cal.filter(pl.col("screen").is_in(SCREENS)),
         "reverse": pl.read_csv(REPO_ROOT / "reports" / "backtest_chains_reverse.csv"),
         "names": names, "hubs": hubs}
    attempts, surv = read("backtest_attempts"), read("backtest_survivorship")

    data = {
        "screens": SCREENS, "screen_labels": SCREEN_LABELS, "cfg": cfg,
        "chains": chain_blocks(t),
        "attempt_summary": {
            "n": attempts.height, "n_failed": int(attempts["ended"].is_in(FAILED).sum()),
            "n_claimed": int((attempts["stage_basis"] == "claimed").sum()),
            "n_conflict": int(attempts["outcome_conflict"].sum()),
            "n_multi": int((attempts["n_sources"] > 1).sum()),
            "by_chain": attempt_coverage(attempts)},
        "survivorship": surv.filter(pl.col("estimable")).select(
            "family", "region", "decade", "n_a", "n_b", "m", "observed", "n_hat", "n_hat_se"
        ).to_dicts(),
        "checklist_html": md_to_html((REPO_ROOT / "docs" / "scoping_checklist.md").read_text()),
        "literature_html": md_to_html((REPO_ROOT / "docs" / "literature_review.md").read_text()),
        "all_products": all_products(REPO_ROOT / "reports"),
        "prospects": prospects_block(REPO_ROOT / "reports", data_dir / "prospects.yaml",
                                     bt["prospects"]),
        "ranking": ranking_block(REPO_ROOT / "reports", data_dir / "ranking.yaml"),
        "playbooks_html": md_to_html((REPO_ROOT / "docs" / "playbooks.md").read_text()),
        "plans": [], "lessons": [], "as_of": None,
    }
    plans_path = data_dir / "plans.yaml"
    if plans_path.exists():
        doc = P.load_plans(plans_path)
        codes = sorted({c for p in doc["plans"] for c in p.get("target_hs92", [])
                        + p.get("raw_hs92", [])})
        cpy6 = (pl.scan_parquet(pq / "atlas_hist_hs92_6" / "data.parquet")
                  .filter(pl.col("product_hs92_code").is_in(codes))
                  .select("country_iso3_code", "product_hs92_code", "year", "export_value")
                  .collect())
        h4 = (pl.scan_parquet(pq / "atlas_hist_hs92_4" / "data.parquet")
                .filter(pl.col("product_hs92_code").is_in(sorted({c[:4] for c in codes})))
                .select("country_iso3_code", "product_hs92_code", "year", "distance").collect())
        results = P.evaluate(doc, cpy6, h4, region_of, cfg, chain_cal,
                             read("backtest_chain_combos"), attempts)
        for r in results:
            r["questions"] = plan_questions(r, cfg)
            r["chain_label"] = CHAIN_LABELS[r["plan"]["family"]]
            r["country_name"] = names.get(r["plan"]["country"], r["plan"]["country"])
        data.update(plans=results, lessons=doc.get("lessons", []), as_of=doc.get("as_of"))
    else:
        log.warning("site: no %s, so no plans or lessons views", plans_path)

    out = data_dir / "site"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.html"):
        old.unlink()
    (out / "data.json").write_text(json.dumps(_clean(data), ensure_ascii=False))
    (out / "attempts.json").write_text(json.dumps(_clean(attempts_rows(attempts, names)),
                                                  ensure_ascii=False))
    shutil.copyfile(TEMPLATE, out / "index.html")
    log.info("site: %s (%d plans, %d attempts)", out, len(data["plans"]), attempts.height)
    return out
