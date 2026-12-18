"""The attempts log (PRD section 9.1): every documented try at an export industry, by source.

v0 inputs
- DFI deals matched to a pilot family (dfi_deals + dfi_deal_families). A commitment record is
  written when the deal is financed, before its outcome: timing `ex_ante`, not success-sampled.
- Named operators extracted from reports (known_operators), matched to a family by the same
  keyword rules on their commodity and process text. A report names operators that exist when it
  is written, so they are success-sampled, and timing depends on the report's year.

- Targeted searches for documented attempts (data/raw/agent_attempts/<family>[__<round>].csv, one row per
  attempt per source, each with URL, page and verbatim quote; written by research sub-agents
  that look for failures first). The search is not success-sampled in the way an operator list
  is, but it is not a census either, so `success_sampled` is left null for these rows.

Outputs
- attempt_sources: one row per (attempt, source record), with timing and source type.
- attempts: one row per attempt. Records of the same company, country and family from
  different sources are merged on a normalized name key; `n_sources` and `source_types` then
  give the overlap that capture-recapture (PRD 9.4) needs.
- episodes: country x family x decade counts.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path

import polars as pl

from esf.backtest import survivorship
from esf.config import REPO_ROOT, SEEDS_DIR, paths
from esf.etl.dfi import match_families

log = logging.getLogger(__name__)

STAGES = ["proposed", "financed", "built", "exporting", "scaled"]
# when sources disagree on how an attempt ended, the most informative failure wins
ENDED_PRIORITY = {e: i for i, e in enumerate(
    ["never_built", "discontinued", "closed", "cancelled", "nationalised", "sold", "suspended",
     "dfi_exit"])}

# DFI status text (lowercase) -> (stage_reached, ended). Unknown statuses fail loudly.
DFI_STATUS = {
    None: ("financed", None),
    "pipeline": ("proposed", None), "pending approval": ("proposed", None),
    "pending signing": ("proposed", None), "pending disbursement": ("financed", None),
    "cancelled": ("proposed", "cancelled"), "dropped": ("proposed", "cancelled"),
    "hold": ("proposed", None), "suspended": ("financed", "suspended"),
    "implementation": ("financed", None), "active": ("financed", None),
    "portfolio": ("financed", None), "finalisation": ("financed", None),
    # a DFI "closed"/"completed"/"exit" means repaid or sold, not that the business failed
    "closed": ("financed", "dfi_exit"), "completed": ("financed", "dfi_exit"),
    "exit": ("financed", "dfi_exit"), "exited": ("financed", "dfi_exit"),
}

LEGAL_FORMS = re.compile(
    r"\b(?:s\.?a\.?r?\.?l?|ltd|limited|plc|inc|llc|co|company|corp(?:oration)?|gmbh|bv|nv|"
    r"pvt|private|pte|sa|sas|spa|srl|ltda|cia|group|holdings?|the|de|of|and)\b")


def name_key(name: str | None) -> str | None:
    """Company name -> matching key: ascii, lowercase, no punctuation or legal forms."""
    if not name:
        return None
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\([^)]*\)", " ", s).replace(".", "")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = LEGAL_FORMS.sub(" ", s)
    s = " ".join(s.split())
    return s or None


def country_resolver(geo: pl.DataFrame, aliases: pl.DataFrame) -> dict[str, str]:
    """Lowercased names, short names, ISO2 and ISO3 codes and seeded aliases -> ISO3."""
    out: dict[str, str] = {}
    for r in geo.iter_rows(named=True):
        for k in (r["iso3"], r["iso2"], r["name"], r["short_name"]):
            if k:
                out[_ckey(k)] = r["iso3"]
    for r in aliases.iter_rows(named=True):
        out[_ckey(r["alias"])] = r["iso3"]
    return out


def _ckey(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]", " ", s).split())


def resolve_country(names: list[str | None], resolver: dict[str, str]) -> str | None:
    for n in names:
        if n and _ckey(n) in resolver:
            return resolver[_ckey(n)]
    return None


def dfi_sources(deals: pl.DataFrame, families: pl.DataFrame,
                resolver: dict[str, str]) -> pl.DataFrame:
    fam = families.unique(["source", "deal_id", "family"]).group_by("source", "deal_id",
                                                                      "family").agg(
        pl.col("matched").first())
    rows = []
    for r in deals.join(fam, on=["source", "deal_id"]).iter_rows(named=True):
        status = (r["status"] or "").strip().lower() or None
        if status not in DFI_STATUS:
            raise ValueError(f"DFI status {r['status']!r} ({r['source']}) has no stage mapping")
        stage, ended = DFI_STATUS[status]
        if r["outcome_flag"] == "discontinued":
            ended = "discontinued"
        rows.append({
            "source_type": "dfi_commitment", "source_name": r["source"],
            "record_id": r["deal_id"], "family": r["family"], "matched": r["matched"],
            "company": r["company"] or r["project_name"],
            "country_iso3": resolve_country([r["country"], r["country_code"]], resolver),
            "country_text": r["country"] or r["country_code"],
            "start_year": r["approval_year"], "stage_reached": stage, "ended": ended,
            "ended_year": r["end_date"].year if ended and r["end_date"] else None,
            "amount_usd": r["amount_usd"], "timing": "ex_ante", "success_sampled": False,
            "description": r["description"] or r["project_name"],
        })
    return pl.DataFrame(rows, schema=SOURCE_SCHEMA)


def operator_sources(ops: pl.DataFrame, docs: pl.DataFrame, rules: pl.DataFrame) -> pl.DataFrame:
    ops = ops.with_row_index("i").with_columns(pl.col("i").cast(pl.Utf8))
    text = ops.select(pl.lit("op").alias("source"), pl.col("i").alias("deal_id"),
                      pl.col("operator").alias("project_name"), pl.lit(None).alias("company"),
                      pl.lit(None).alias("sector"),
                      pl.concat_str(["commodity", "conversion_process"], separator=" | ",
                                    ignore_nulls=True).alias("description"))
    fam = match_families(text, rules).unique(["deal_id", "family"]).group_by(
        "deal_id", "family").agg(pl.col("matched").first())
    years = {d: _year(None if y is None else str(y), min)
             for d, y in docs.select("doc_id", "pub_year").iter_rows()}
    rows = []
    for r in ops.join(fam, left_on="i", right_on="deal_id").iter_rows(named=True):
        pub = years.get(r["source_doc_id"])
        start = r["start_year"]
        timing = ("during" if pub is None or start is None or pub >= start else "ex_ante")
        rows.append({
            "source_type": "report_operator", "source_name": r["source_doc_id"],
            "record_id": f"{r['source_doc_id']}|p{r['page_num']}|{r['operator']}",
            "family": r["family"], "matched": r["matched"], "company": r["operator"],
            "country_iso3": r["iso3"], "country_text": r["iso3"],
            "start_year": start or pub, "stage_reached": "built", "ended": None,
            "ended_year": None, "amount_usd": None, "timing": timing, "success_sampled": True,
            "description": r["conversion_process"] or r["commodity"],
        })
    return pl.DataFrame(rows, schema=SOURCE_SCHEMA)


def _year(text: str | None, pick) -> int | None:
    """'1999', '1999.0', 'c. 1974' or '2010-2012' (pick = min or max); other text fails."""
    if not text or not text.strip():
        return None
    years = [int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", text)]
    if not years:
        raise ValueError(f"no year in {text!r}")
    return pick(years)


def _iso3(text: str | None) -> str | None:
    """One ISO3 code, or None for blank and multi-country text such as 'ARG;BRA;MEX'."""
    code = (text or "").strip()
    return code if re.fullmatch(r"[A-Z]{3}", code) else None


SEARCH_COLUMNS = ["company_or_program", "country_iso3", "start_year", "stage_reached", "ended",
                  "ended_year", "source_url", "source_type", "source_pub_year", "timing",
                  "product", "page"]
ENDED = {"closed", "sold", "nationalised", "never_built", "discontinued", "cancelled"}


def search_sources(raw: pl.DataFrame, stem: str) -> pl.DataFrame:
    """One agent_attempts CSV (all text) -> source records; bad values fail loudly.

    The file stem is `<family>` or `<family>__<round>` (one file per search round)."""
    family = stem.split("__")[0]
    missing = set(SEARCH_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"agent_attempts/{stem}.csv lacks columns {sorted(missing)}")
    rows = []
    for i, r in enumerate(raw.iter_rows(named=True)):
        stage, ended = (r["stage_reached"] or "").strip(), (r["ended"] or "").strip() or None
        timing = (r["timing"] or "").strip()
        if stage not in STAGES or (ended and ended not in ENDED) or \
                timing not in ("ex_ante", "during", "ex_post"):
            raise ValueError(f"agent_attempts/{stem}.csv row {i + 2}: stage {stage!r}, "
                             f"ended {ended!r}, timing {timing!r}")
        rows.append({
            "source_type": f"search_{(r['source_type'] or 'other').strip()}",
            "source_name": r["source_url"], "record_id": f"{stem}:{i}:p{r['page'] or ''}",
            "family": family, "matched": None, "company": r["company_or_program"],
            "country_iso3": _iso3(r["country_iso3"]),
            "country_text": r["country_iso3"], "start_year": _year(r["start_year"], min),
            "stage_reached": stage, "ended": ended, "ended_year": _year(r["ended_year"], max),
            "amount_usd": None, "timing": timing, "success_sampled": None,
            "description": r["product"],
        })
    return pl.DataFrame(rows, schema=SOURCE_SCHEMA)


SOURCE_SCHEMA = {
    "source_type": pl.Utf8, "source_name": pl.Utf8, "record_id": pl.Utf8, "family": pl.Utf8,
    "matched": pl.Utf8, "company": pl.Utf8, "country_iso3": pl.Utf8, "country_text": pl.Utf8,
    "start_year": pl.Int32, "stage_reached": pl.Utf8, "ended": pl.Utf8, "ended_year": pl.Int32,
    "amount_usd": pl.Float64, "timing": pl.Utf8, "success_sampled": pl.Boolean,
    "description": pl.Utf8,
}


def build_attempts(sources: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Source records -> (attempt_sources with attempt_id, attempts)."""
    stage_rank = {s: i for i, s in enumerate(STAGES)}
    keyed = sources.with_columns(
        pl.col("company").map_elements(name_key, return_dtype=pl.Utf8).alias("name_key"))
    keyed = keyed.with_columns(
        pl.col("stage_reached").replace_strict(stage_rank, return_dtype=pl.Int8).alias("stage_rank"),
        pl.when(pl.col("name_key").is_not_null() & pl.col("country_iso3").is_not_null())
        .then(pl.concat_str(["country_iso3", "family", "name_key"], separator=":"))
        .otherwise(pl.concat_str([pl.lit("rec"), "source_name", "record_id", "family"],
                                 separator=":"))
        .alias("attempt_id"))
    attempts = keyed.group_by("attempt_id").agg(
        pl.col("country_iso3").first(), pl.col("family").first(),
        pl.col("company").first(),
        pl.col("start_year").min(),
        pl.col("stage_rank").max(),
        pl.col("ended").sort_by(pl.col("ended").replace_strict(
            ENDED_PRIORITY, default=len(ENDED_PRIORITY), return_dtype=pl.Int8)).drop_nulls().first(),
        pl.col("ended_year").max(),
        pl.col("amount_usd").sum().alias("dfi_amount_usd"),
        pl.len().alias("n_sources"),
        pl.col("source_type").unique().sort().str.join("+").alias("source_types"),
        pl.col("source_name").unique().sort().str.join("+").alias("source_names"),
        (pl.col("success_sampled") == False).any().alias("has_unselected_source"),
        (pl.col("timing") == "ex_ante").any().alias("has_ex_ante_source"),
    ).with_columns(
        pl.col("stage_rank").replace_strict(dict(enumerate(STAGES)), return_dtype=pl.Utf8)
        .alias("stage_reached")).drop("stage_rank").sort("attempt_id")
    return keyed.drop("stage_rank"), attempts


def build_episodes(attempts: pl.DataFrame) -> pl.DataFrame:
    return (attempts.filter(pl.col("country_iso3").is_not_null() & pl.col("start_year").is_not_null())
            .with_columns((pl.col("start_year") // 10 * 10).alias("decade"))
            .group_by("country_iso3", "family", "decade")
            .agg(pl.len().alias("n_attempts"),
                 pl.col("has_unselected_source").sum().alias("n_from_unselected_lists"),
                 (pl.col("n_sources") > 1).sum().alias("n_multi_source"),
                 pl.col("ended").is_in(["discontinued", "cancelled", "closed", "never_built"]).sum()
        .alias("n_failed"),
                 pl.col("company").sort().str.join("; ").alias("companies"))
            .sort("family", "country_iso3", "decade"))


def run() -> dict[str, Path]:
    pq = paths().parquet
    read = lambda t: pl.read_parquet(pq / t / "*.parquet")
    rules = pl.read_csv(SEEDS_DIR / "dfi_family_rules.csv")
    geo = read("dim_geography")
    resolver = country_resolver(geo,
                                pl.read_csv(SEEDS_DIR / "country_aliases.csv"))
    sources = pl.concat([
        dfi_sources(read("dfi_deals"), read("dfi_deal_families"), resolver),
        operator_sources(read("known_operators"), read("report_documents"), rules),
        *(search_sources(pl.read_csv(f, infer_schema_length=0), f.stem)
          for f in sorted((paths().raw / "agent_attempts").glob("*.csv"))),
    ])
    unresolved = sources.filter(pl.col("country_iso3").is_null())
    if unresolved.height:
        log.warning("attempts: %d records with no country (e.g. %s)", unresolved.height,
                    unresolved["country_text"].drop_nulls().unique().head(8).to_list())
    keyed, attempts = build_attempts(sources)
    episodes = build_episodes(attempts)
    strata = survivorship.estimate(attempts, dict(geo.select("iso3", "region_name").iter_rows()))
    report = REPO_ROOT / "reports" / "backtest_survivorship_pilot.csv"
    strata.with_columns(pl.col("n_hat", "n_hat_se", "detection_weight").round(2)).write_csv(report)
    out = {"survivorship_report": report}
    for table, df in (("backtest_attempt_sources", keyed), ("backtest_attempts", attempts),
                      ("backtest_episodes", episodes), ("backtest_survivorship", strata)):
        dest = pq / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    log.info("attempts: %d source records -> %d attempts (%d multi-source), %d episodes",
             keyed.height, attempts.height, (attempts["n_sources"] > 1).sum(), episodes.height)
    return out
