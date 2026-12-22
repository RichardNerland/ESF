"""The attempts log (PRD section 9.1): documented attempts to build one of the backtest's chains.

`family` is a chain name from seeds/backtest_chains.csv.

Inputs
- DFI deals (dfi_deals), matched to chains by keyword (seeds/dfi_family_rules.csv). A commitment
  record is written when the deal is financed, before its outcome: timing `ex_ante`, not
  success-sampled.
- Named operators extracted from reports (known_operators), matched to a family by the same
  keyword rules on their commodity and process text. A report names operators that exist when it
  is written, so they are success-sampled, and timing depends on the report's year.

- Targeted searches for documented attempts (data/raw/agent_attempts/<family>[__<round>].csv, one row per
  attempt per source, each with URL, page and verbatim quote; written by research sub-agents
  that look for failures first). Coverage is uneven: only fruit, nuts and wood have been
  searched so far, so counts and failure rates cannot be compared across chains. The search is not success-sampled in the way an operator list
  is, but it is not a census either, so `success_sampled` is left null for these rows.

Outputs
- attempt_sources: one row per (attempt, source record), with timing and source type.
- attempts: one row per attempt. Records of the same company, country and family from
  different sources are merged on a normalized name key; `n_sources` and `source_types` then
  give the overlap that capture-recapture (PRD 9.4) needs.
- episodes: country x family x decade counts.
- dfi_deal_families: which rule matched which deal.

Claimed vs confirmed. Firms overstate what they do, and the press and case studies often repeat
them. Each source record gets an evidence class (EVIDENCE): an independent record (an
evaluation, an academic study, an agency register or a project document), a commitment (a DFI
committed money, which confirms financing and nothing later), or a claim (news, case studies
and operators named in reports, which mostly relay what firms say). Per attempt,
`stage_confirmed` is the furthest stage an independent source shows (`financed` if only a
commitment does), `stage_basis` says whether `stage_reached` rests on a claim, and
`outcome_conflict` marks attempts whose sources disagree on whether it ended (one says closed,
another says it runs).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import polars as pl

from esf.backtest import survivorship
from esf.backtest.outcomes import load_families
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
    r"pvt|private|pte|sa|sas|spa|srl|ltda|lda|limitada|cia|jsc|fzco|fze|sac|sapi|cv|"
    r"group|holdings?|the|de|of|and)\b")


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


# Words that describe what a firm does or where, not who it is. Dropped before names are
# compared, so "Mim Cashew and Agricultural Products Ltd" and "MIM Cashew" share the core "mim".
_GENERIC_WORDS = """
cashew cashews cashewnut cashewnuts nut nuts kernel kernels shea butter karite brazil coconut
coconuts macadamia groundnut groundnuts peanut peanuts caju cajou castanha fruit fruits juice juices mango mangoes
pineapple pineapples avocado avocados papaya banana bananas berries berry pulp puree wood woods
timber sawmill sawmills sawmilling plywood veneer lumber furniture panel panels board boards
particle mdf osb forestry forest forestal madeira madeiras maderas bois compensados processing
processor processors plant plants factory factories mill mills unit units industries industry
industrial industria industrie industrias products product agricultural agriculture agro
agribusiness export exports exporter exporters exporting trading international enterprise
enterprises development developments investment investments integrated farm farms estate
estates companhia compagnie societe sociedad empresa cooperative cooperativa cooperatives
association project programme program sector cluster cohort comercio commerce
e y et des du da do la le los las el
abattoir slaughterhouse meat meats beef pork poultry pig pigs cattle broilers fish fishing
fisheries seafood shrimp salmon aquaculture dairy dairies milk cheese vegetable vegetables tomato
potato pulses coffee cafe tea grain grains flour flours maize wheat malt rice paddy bakery
biscuit biscuits milling miller millers oil oils oilseed oilseeds edible soy soya sesame
sunflower sugar sucre azucar azucarera acucar cocoa cacao chocolate tobacco leather tannery
tanneries tanning shoe shoes footwear cotton coton ginnery ginneries ginning ginners spinning
yarn textile textiles weaving garment garments apparel clothing pulp paper papers steel iron
aluminium copper mine mining refinery petroleum rubber tyre tyres food foods
"""
GENERIC = frozenset(_GENERIC_WORDS.split())


def name_core(name: str | None, place_words: frozenset[str] = frozenset()) -> tuple[str, ...]:
    """Distinctive words of a company name, in order, for fuzzy matching within one country
    and family. The part after a dash, comma or semicolon (a site or a description) is dropped,
    as are legal forms, GENERIC words, place names and 1-2 letter tokens. If nothing is left,
    the result is ("=", *all words), which only ever matches an identical name."""
    if not name:
        return ()
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.split(r"\s[-\u2013\u2014]\s|[,;:]", s)[0].replace(".", "")
    words = LEGAL_FORMS.sub(" ", re.sub(r"[^a-z0-9 ]", " ", s)).split()
    core = tuple(w for w in words if NUMBER.fullmatch(w)
                 or (w not in GENERIC and w not in place_words and len(w) > 2))
    return core if core else ("=", *words)


NUMBER = re.compile(r"\d+|[ivx]+")      # plant numbers: Newala I vs Newala II, Horcones 2


def same_firm(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """Two name cores name the same firm: one is a prefix of the other (word by word), or they
    are near-identical spellings (PATISEN / PATISSEN). Cores with different plant numbers
    never match."""
    if not a or not b:
        return False
    if a[0] == "=" or b[0] == "=":
        return a == b
    if {w for w in a if NUMBER.fullmatch(w)} != {w for w in b if NUMBER.fullmatch(w)}:
        return False
    short, long_ = sorted((a, b), key=len)
    if long_[:len(short)] == short:
        return True
    ja, jb = " ".join(a), " ".join(b)
    return min(len(ja), len(jb)) >= 6 and SequenceMatcher(None, ja, jb).ratio() >= 0.9


def firm_clusters(names: list[str], place_words: frozenset[str] = frozenset()) -> dict[str, str]:
    """Names from one country and family -> {name: canonical name_key of its cluster}.

    Complete linkage: a name joins a cluster only if it matches every member, so a vague name
    ("Newala Processing group") cannot chain two different plants (Newala I, Newala II)
    together. Names are taken in order of core length, then alphabetically, so the result is
    deterministic. The canonical key is the shortest name_key in the cluster (then
    alphabetical)."""
    named = sorted({n for n in names if name_key(n)})
    cores = {n: name_core(n, place_words) for n in named}
    exact: dict[str, list[str]] = {}                  # identical keys always merge
    for n in named:
        exact.setdefault(name_key(n), []).append(n)
    clusters: list[list[str]] = []
    for key in sorted(exact, key=lambda k: (len(cores[exact[k][0]]), k)):
        core = cores[exact[key][0]]
        for c in clusters:
            if all(same_firm(core, cores[m]) for m in c):
                c.extend(exact[key])
                break
        else:
            clusters.append(list(exact[key]))
    out = {}
    for c in clusters:
        canon = min((name_key(n) for n in c), key=lambda k: (len(k), k))
        out.update({n: canon for n in c})
    return out


def place_words(geo: pl.DataFrame) -> frozenset[str]:
    """Words of country names (ghana, cote, ivoire, ...), dropped from name cores."""
    words = set()
    for col in ("name", "short_name"):
        for v in geo[col].drop_nulls():
            words.update(name_key(v).split() if name_key(v) else [])
    return frozenset(w for w in words if len(w) > 2)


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
            "pub_year": r["approval_year"],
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
            "description": r["conversion_process"] or r["commodity"], "pub_year": pub,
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
            "description": r["product"], "pub_year": _year(r["source_pub_year"], max),
        })
    return pl.DataFrame(rows, schema=SOURCE_SCHEMA)


FAILED = ("discontinued", "cancelled", "closed", "never_built")
EVIDENCE = {"search_evaluation": "independent", "search_academic": "independent",
            "search_agency_register": "independent", "search_project_document": "independent",
            "dfi_commitment": "commitment", "search_news": "claim", "search_case_study": "claim",
            "report_operator": "claim"}


def evidence_of(source_type: str) -> str:
    if source_type not in EVIDENCE:
        raise ValueError(f"no evidence class for source type {source_type!r}")
    return EVIDENCE[source_type]


SOURCE_SCHEMA = {
    "source_type": pl.Utf8, "source_name": pl.Utf8, "record_id": pl.Utf8, "family": pl.Utf8,
    "matched": pl.Utf8, "company": pl.Utf8, "country_iso3": pl.Utf8, "country_text": pl.Utf8,
    "start_year": pl.Int32, "stage_reached": pl.Utf8, "ended": pl.Utf8, "ended_year": pl.Int32,
    "amount_usd": pl.Float64, "timing": pl.Utf8, "success_sampled": pl.Boolean,
    "description": pl.Utf8, "pub_year": pl.Int32,
}


def build_attempts(sources: pl.DataFrame, places: frozenset[str] = frozenset()
                   ) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Source records -> (attempt_sources with attempt_id, attempts).

    Records are merged into one attempt when their country and family agree and their company
    names match (firm_clusters): exact keys, or a shared distinctive core."""
    stage_rank = {s: i for i, s in enumerate(STAGES)}
    canon: dict[tuple, str] = {}
    named = sources.filter(pl.col("country_iso3").is_not_null() & pl.col("company").is_not_null())
    for (iso3, family), g in named.group_by("country_iso3", "family"):
        for n, k in firm_clusters(g["company"].to_list(), places).items():
            canon[(iso3, family, n)] = k
    keyed = sources.with_columns(
        pl.struct("country_iso3", "family", "company").map_elements(
            lambda r: canon.get((r["country_iso3"], r["family"], r["company"]),
                                name_key(r["company"])), return_dtype=pl.Utf8).alias("name_key"))
    keyed = keyed.with_columns(
        pl.col("stage_reached").replace_strict(stage_rank, return_dtype=pl.Int8).alias("stage_rank"),
        pl.when(pl.col("name_key").is_not_null() & pl.col("country_iso3").is_not_null())
        .then(pl.concat_str(["country_iso3", "family", "name_key"], separator=":"))
        .otherwise(pl.concat_str([pl.lit("rec"), "source_name", "record_id", "family"],
                                 separator=":"))
        .alias("attempt_id"),
        pl.col("source_type").map_elements(evidence_of, return_dtype=pl.Utf8).alias("evidence"))
    keyed = keyed.with_columns(
        pl.when(pl.col("evidence") == "independent").then(pl.col("stage_rank"))
        .when(pl.col("evidence") == "commitment").then(pl.lit(stage_rank["financed"], pl.Int8))
        .alias("confirmed_rank"))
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
        pl.col("confirmed_rank").max(),
        pl.col("pub_year").filter((pl.col("evidence") != "commitment")
                                  & pl.col("ended").is_in(FAILED)).min().alias("_fail_pub"),
        pl.col("pub_year").filter((pl.col("evidence") != "commitment")
                                  & pl.col("ended").is_null()).max().alias("_run_pub"),
    ).with_columns(
        pl.col("stage_rank").replace_strict(dict(enumerate(STAGES)), return_dtype=pl.Utf8)
        .alias("stage_reached"),
        pl.col("confirmed_rank").replace_strict(dict(enumerate(STAGES)), default=None,
                                                return_dtype=pl.Utf8).alias("stage_confirmed"),
        pl.when(pl.col("confirmed_rank").fill_null(-1) >= pl.col("stage_rank"))
        .then(pl.lit("confirmed")).otherwise(pl.lit("claimed")).alias("stage_basis"),
        # a source published no earlier than a failure report still has it running
        (pl.col("_run_pub") >= pl.col("_fail_pub")).fill_null(False).alias("outcome_conflict"),
    ).drop("stage_rank", "confirmed_rank", "_fail_pub", "_run_pub").sort("attempt_id")
    return keyed.drop("stage_rank", "confirmed_rank"), attempts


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
    unknown = set(rules["family"]) - set(load_families()["family"])
    if unknown:
        raise ValueError(f"dfi_family_rules.csv names no such chain: {sorted(unknown)}")
    deals = read("dfi_deals")
    deal_families = match_families(deals, rules)
    sources = pl.concat([
        dfi_sources(deals, deal_families, resolver),
        operator_sources(read("known_operators"), read("report_documents"), rules),
        *(search_sources(pl.read_csv(f, infer_schema_length=0), f.stem)
          for f in sorted((paths().raw / "agent_attempts").glob("*.csv"))),
    ])
    unresolved = sources.filter(pl.col("country_iso3").is_null())
    if unresolved.height:
        log.warning("attempts: %d records with no country (e.g. %s)", unresolved.height,
                    unresolved["country_text"].drop_nulls().unique().head(8).to_list())
    keyed, attempts = build_attempts(sources, place_words(geo))
    episodes = build_episodes(attempts)
    strata = survivorship.estimate(attempts, dict(geo.select("iso3", "region_name").iter_rows()))
    report = REPO_ROOT / "reports" / "backtest_survivorship.csv"
    strata.with_columns(pl.col("n_hat", "n_hat_se", "detection_weight").round(2)).write_csv(report)
    out = {"survivorship_report": report}
    for table, df in (("dfi_deal_families", deal_families),
                      ("backtest_attempt_sources", keyed), ("backtest_attempts", attempts),
                      ("backtest_episodes", episodes), ("backtest_survivorship", strata)):
        dest = pq / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    log.info("attempts: %d source records -> %d attempts (%d multi-source), %d episodes",
             keyed.height, attempts.height, (attempts["n_sources"] > 1).sum(), episodes.height)
    return out
