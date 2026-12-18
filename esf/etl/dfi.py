"""DFI and agency portfolios -> one deals table (PRD section 9.9, backtest attempts).

A deal list records an attempt when it is financed, before its outcome is known, so it is the
main defence against survivorship bias (PRD 9.4). Two source kinds, set in config `dfi`:

- finances_one: World Bank "Finances One" datasets (IFC investment projects, MIGA guarantees),
  JSON paged by `top`/`skip` (1,000 rows per call, total in `count`).
- iati_xml: an IATI activity file (AfDB private sector, IDB Invest, EBRD, and bilateral DFIs
  that publish to IATI). Status codes: 1 pipeline, 2 implementation, 3 finalisation,
  4 closed, 5 cancelled, 6 suspended.

Output (Parquet + DuckDB view)
- dfi_deals: source, deal_id, project_name, company, country, country_code, sector, description,
  status, approval_year, start_date, end_date, amount_usd, amount, currency, url.
- dfi_deal_families: deals matched to a backtest family by seeds/dfi_family_rules.csv
  (keyword rules, reviewed), with the rule that matched.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import polars as pl

from esf import http
from esf.config import SEEDS_DIR, paths, settings

log = logging.getLogger(__name__)

DEAL_SCHEMA = {
    "source": pl.Utf8, "deal_id": pl.Utf8, "project_name": pl.Utf8, "company": pl.Utf8,
    "country": pl.Utf8, "country_code": pl.Utf8, "sector": pl.Utf8, "description": pl.Utf8,
    "status": pl.Utf8, "approval_year": pl.Int32, "start_date": pl.Date, "end_date": pl.Date,
    "amount_usd": pl.Float64, "amount": pl.Float64, "currency": pl.Utf8, "url": pl.Utf8,
}
IATI_STATUS = {"1": "pipeline", "2": "implementation", "3": "finalisation", "4": "closed",
               "5": "cancelled", "6": "suspended"}


def _date(text: str | None) -> dt.date | None:
    if not text:
        return None
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text[:11] if fmt == "%d-%b-%Y" else text[:10], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unparsed date {text!r}")


def _sum(*vals: float | None) -> float | None:
    got = [v for v in vals if v is not None]
    return sum(got) if got else None


# --- Finances One ---------------------------------------------------------------------------

def ifc_row(r: dict) -> dict:
    amount_m = r.get("total_ifc_investment_as_approved_by_boardmillion__usd")
    if amount_m is None:
        amount_m = _sum(*(r.get(f"ifc_investment_for_{k}million__usd")
                          for k in ("loan", "equity", "guarantee", "risk_management")))
    return {
        "deal_id": str(r["project_number"]), "project_name": r.get("project_name"),
        "company": r.get("company_name"), "country": r.get("country"),
        "country_code": r.get("wb_country_code"),
        "sector": " | ".join(x for x in (r.get("industry"), r.get("department")) if x),
        "description": None, "status": r.get("status"),
        "approval_year": r.get("board_approval___calendar_year"),
        "start_date": _date(r.get("ifc_invested_date") or r.get("ifc_signed_date")
                            or r.get("ifc_approval_date")),
        "end_date": None, "amount_usd": amount_m * 1e6 if amount_m is not None else None,
        "amount": None, "currency": "USD", "url": r.get("project_url"),
    }


def miga_row(r: dict) -> dict:
    start = _date(r.get("project_start_date"))
    return {
        "deal_id": str(r["project_id"]), "project_name": r.get("project_name"),
        "company": r.get("project_name"), "country": r.get("host_country"),
        "country_code": r.get("host_country_code"), "sector": r.get("business_sector"),
        "description": None, "status": None,
        "approval_year": start.year if start else None, "start_date": start,
        "end_date": _date(r.get("project_expiration_date")),
        "amount_usd": r.get("gross_issued_amount"), "amount": None, "currency": "USD",
        "url": r.get("project_links"),
    }


ROW_MAPPERS = {"ifc": ifc_row, "miga": miga_row}


def fetch_finances_one(spec: dict, api: str, cache: Path, refresh: bool) -> list[dict]:
    rows, skip, total = [], 0, None
    while total is None or skip < total:
        params = {"datasetId": spec["dataset"], "resourceId": spec["resource"], "top": 1000,
                  "skip": skip, "type": "json"}
        payload, _ = http.get_json_cached(api, cache, params=params, refresh=refresh)
        body = payload["body"]
        total = int(body["count"])
        page = body["data"]
        if not page:
            break
        rows.extend(page)
        skip += len(page)
    if len(rows) != total:
        raise RuntimeError(f"Finances One {spec['dataset']}: got {len(rows)} rows, count {total}")
    return rows


# --- IFC disclosure details (descriptions) --------------------------------------------------

IFC_DETAIL_API = "https://disclosuresservice.ifc.org/api/ProjectAccess/{kind}?projectId={number}"


def strip_html(text: str | None) -> str | None:
    if not text:
        return None
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    return re.sub(r"\s+", " ", text).strip() or None


def ifc_detail(payload: dict) -> dict:
    """SII/SPI JSON -> sector, description, sponsor, total project cost (text as published)."""
    if not payload or not payload.get("ProjectName"):
        return {}
    ov = payload.get("ProjectOverView") or {}
    scl = payload.get("SponsorCostLocation") or {}
    psw = payload.get("Psw") or {}
    return {
        "ifc_sector": payload.get("Sector"),
        "description": strip_html(ov.get("Project_Description")),
        "sponsor": strip_html(scl.get("Sponsor")),
        "total_project_cost": strip_html(str(psw.get("Total_Project_Cost") or "")) or None,
    }


def fetch_ifc_details(raw_rows: list[dict], industries: list[str], cache: Path,
                      refresh: bool) -> pl.DataFrame:
    rows = []
    for r in raw_rows:
        if r.get("industry") not in industries:
            continue
        kind = "SIIProject" if "2012" in (r.get("document_type") or "") else "SPIProject"
        url = IFC_DETAIL_API.format(kind=kind, number=r["project_number"])
        try:
            payload, _ = http.get_json_cached(url, cache, refresh=refresh)
        except http.HttpError as exc:
            log.warning("IFC %s %s: %s", kind, r["project_number"], exc)
            continue
        rows.append({"deal_id": str(r["project_number"]), **ifc_detail(payload["body"] or {})})
    return pl.DataFrame(rows, schema={"deal_id": pl.Utf8, "ifc_sector": pl.Utf8,
                                      "description": pl.Utf8, "sponsor": pl.Utf8,
                                      "total_project_cost": pl.Utf8})


# --- IATI -----------------------------------------------------------------------------------

def _narrative(el: ET.Element | None) -> str | None:
    if el is None:
        return None
    texts = [n.text.strip() for n in el.findall("narrative") if n.text and n.text.strip()]
    if not texts and el.text and el.text.strip():
        texts = [el.text.strip()]          # IATI 1.x: text directly in the element
    return texts[0] if texts else None


def parse_iati(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    out = []
    for act in root.iter("iati-activity"):
        dates = {d.get("type"): d.get("iso-date") for d in act.findall("activity-date")}
        commits = [t for t in act.findall("transaction")
                   if (t.find("transaction-type") is not None
                       and t.find("transaction-type").get("code") in ("2", "C"))]
        amount, currency = None, None
        for t in commits:
            v = t.find("value")
            if v is None or not (v.text or "").strip():
                continue
            amount = (amount or 0.0) + float(v.text)
            currency = currency or v.get("currency") or act.get("default-currency")
        status = act.find("activity-status")
        country = act.find("recipient-country")
        sectors = [s for s in (_narrative(s) or s.get("code") for s in act.findall("sector")) if s]
        implementer = next((_narrative(o) for o in act.findall("participating-org")
                            if o.get("role") in ("4", "Implementing")), None)
        start = _date(dates.get("2") or dates.get("1") or dates.get("start-actual")
                      or dates.get("start-planned"))
        out.append({
            "deal_id": (act.findtext("iati-identifier") or "").strip(),
            "project_name": _narrative(act.find("title")), "company": implementer,
            "country": _narrative(country), "country_code": country.get("code") if country is not None else None,
            "sector": " | ".join(sectors) or None,
            "description": _narrative(act.find("description")),
            "status": IATI_STATUS.get(status.get("code"), status.get("code")) if status is not None else None,
            "approval_year": start.year if start else None, "start_date": start,
            "end_date": _date(dates.get("4") or dates.get("3") or dates.get("end-actual")
                              or dates.get("end-planned")),
            "amount_usd": amount if currency == "USD" else None, "amount": amount,
            "currency": currency, "url": None,
        })
    return out


# --- families -------------------------------------------------------------------------------

def match_families(deals: pl.DataFrame, rules: pl.DataFrame) -> pl.DataFrame:
    """Deals x rules where the rule's regex (case-insensitive) hits the deal's own text.

    Only project name, company and description are searched: sector labels are taxonomies
    ("Agribusiness & Forestry") that would match every deal in a broad class.
    """
    text = deals.select("source", "deal_id", pl.concat_str(
        ["project_name", "company", "description"], separator=" | ", ignore_nulls=True
    ).alias("text"))
    hits = []
    for rule in rules.iter_rows(named=True):
        rx = re.compile(rule["pattern"], re.IGNORECASE)
        for r in text.iter_rows(named=True):
            m = rx.search(r["text"] or "")
            if m:
                hits.append({"source": r["source"], "deal_id": r["deal_id"],
                             "family": rule["family"], "rule": rule["pattern"],
                             "matched": m.group(0)})
    return pl.DataFrame(hits, schema={"source": pl.Utf8, "deal_id": pl.Utf8, "family": pl.Utf8,
                                      "rule": pl.Utf8, "matched": pl.Utf8})


def run(*, refresh: bool = False, only: list[str] | None = None) -> dict[str, Path]:
    cfg = settings()["dfi"]
    raw = paths().raw / "dfi"
    frames = []
    for name, spec in cfg["sources"].items():
        if only and name not in only:
            continue
        details = None
        if spec["kind"] == "finances_one":
            raw_rows = fetch_finances_one(spec, cfg["finances_one_api"], raw / name, refresh)
            rows = [ROW_MAPPERS[name](r) for r in raw_rows]
            if spec.get("detail_industries"):
                details = fetch_ifc_details(raw_rows, spec["detail_industries"],
                                            raw / f"{name}_details", refresh)
        elif spec["kind"] == "iati_xml":
            path = http.download(spec["url"], raw / name / Path(spec["url"]).name,
                                 refresh=refresh)
            rows = parse_iati(path.read_bytes())
        else:
            raise ValueError(f"dfi source {name}: unknown kind {spec['kind']!r}")
        df = pl.DataFrame(rows, schema={k: v for k, v in DEAL_SCHEMA.items() if k != "source"})
        if details is not None and details.height:
            df = (df.join(details.unique("deal_id"), on="deal_id", how="left", suffix="_d")
                    .with_columns(pl.coalesce("description_d", "description").alias("description"),
                                  pl.when(pl.col("ifc_sector").is_not_null())
                                    .then(pl.concat_str(["sector", "ifc_sector"], separator=" | "))
                                    .otherwise(pl.col("sector")).alias("sector")))
            log.info("dfi %s: details for %d deals", name, details.height)
        log.info("dfi %s: %d deals", name, df.height)
        frames.append(df.with_columns(pl.lit(name).alias("source")).select(list(DEAL_SCHEMA)))
    deals = pl.concat(frames)
    if deals.select("source", "deal_id").is_duplicated().any():
        dup = deals.filter(deals.select("source", "deal_id").is_duplicated())
        log.warning("dfi: %d duplicate (source, deal_id) rows kept", dup.height)
    families = match_families(deals, pl.read_csv(SEEDS_DIR / "dfi_family_rules.csv"))
    out = {}
    for table, df in (("dfi_deals", deals), ("dfi_deal_families", families)):
        dest = paths().parquet / table / "data.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        out[table] = dest
    log.info("dfi: %d deals, %d family matches (%d deals)", deals.height, families.height,
             families.select("source", "deal_id").unique().height)
    return out
