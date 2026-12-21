"""DFI and agency portfolios -> one deals table (PRD section 9.9, backtest attempts).

A deal list records an attempt when it is financed, before its outcome is known, so it is the
main defence against survivorship bias (PRD 9.4). Two source kinds, set in config `dfi`:

- finances_one: World Bank "Finances One" datasets (IFC investment projects, MIGA guarantees),
  JSON paged by `top`/`skip` (1,000 rows per call, total in `count`).
- norfund_xlsx: Norfund's investment overview (status Active/Exit, commitments since 1998).
- ifu_pdf: IFU's audited project portfolio (every project since 1967, active and exited,
  `*` = operation discontinued), parsed from `pdftotext -layout` text.
- iati_xml: an IATI activity file (AfDB private sector, IDB Invest, EBRD, and bilateral DFIs
  that publish to IATI). Status codes: 1 pipeline, 2 implementation, 3 finalisation,
  4 closed, 5 cancelled, 6 suspended.

Output (Parquet + DuckDB view)
- dfi_deals: source, deal_id, project_name, company, country, country_code, sector, description,
  status, approval_year, start_date, end_date, amount_usd, amount, currency, url,
  outcome_flag (e.g. "discontinued" when the source says the operation failed).

match_families() assigns deals to the backtest's chains by keyword (seeds/dfi_family_rules.csv);
esf/backtest/attempts.py runs it, so a rule change needs no new pull.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import polars as pl

from esf import http
from esf.config import paths, settings

log = logging.getLogger(__name__)

DEAL_SCHEMA = {
    "source": pl.Utf8, "deal_id": pl.Utf8, "project_name": pl.Utf8, "company": pl.Utf8,
    "country": pl.Utf8, "country_code": pl.Utf8, "sector": pl.Utf8, "description": pl.Utf8,
    "status": pl.Utf8, "approval_year": pl.Int32, "start_date": pl.Date, "end_date": pl.Date,
    "amount_usd": pl.Float64, "amount": pl.Float64, "currency": pl.Utf8, "url": pl.Utf8,
    "outcome_flag": pl.Utf8,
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
        "outcome_flag": None,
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
        "url": r.get("project_links"), "outcome_flag": None,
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
        # IDB Invest gives the country only as <location ref="MX"><name>Mexico</name>
        loc = act.find("location")
        loc_ref = loc.get("ref") if loc is not None else None
        loc_code = loc_ref if loc_ref and re.fullmatch(r"[A-Z]{2}", loc_ref) else None
        loc_name = _narrative(loc.find("name")) if loc is not None else None
        sectors = [s for s in (_narrative(s) or s.get("code") for s in act.findall("sector")) if s]
        implementer = next((_narrative(o) for o in act.findall("participating-org")
                            if o.get("role") in ("4", "Implementing")), None)
        start = _date(dates.get("2") or dates.get("1") or dates.get("start-actual")
                      or dates.get("start-planned"))
        out.append({
            "deal_id": (act.findtext("iati-identifier") or "").strip(),
            "project_name": _narrative(act.find("title")), "company": implementer,
            "country": _narrative(country) if country is not None else loc_name,
            "country_code": country.get("code") if country is not None else loc_code,
            "sector": " | ".join(sectors) or None,
            "description": _narrative(act.find("description")),
            "status": IATI_STATUS.get(status.get("code"), status.get("code")) if status is not None else None,
            "approval_year": start.year if start else None, "start_date": start,
            "end_date": _date(dates.get("4") or dates.get("3") or dates.get("end-actual")
                              or dates.get("end-planned")),
            "amount_usd": amount if currency == "USD" else None, "amount": amount,
            "currency": currency, "url": None, "outcome_flag": None,
        })
    return out


# --- Norfund --------------------------------------------------------------------------------

def parse_norfund(path: Path) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    def sheet(name: str) -> list[dict]:
        rows = wb[name].iter_rows(values_only=True)
        header = [str(h).strip() if h else "" for h in next(rows)]
        return [dict(zip(header, r)) for r in rows if any(v is not None for v in r)]

    countries: dict[str, tuple[float, str]] = {}
    for r in sheet("Investments by country"):
        share, country = r.get("Country share") or 0, r.get("Country of operations")
        if r["Investee"] not in countries or share > countries[r["Investee"]][0]:
            countries[r["Investee"]] = (share, country)
    out = []
    for i, r in enumerate(sheet("Investments by instrument")):
        committed = r.get("Committed Date")
        committed = committed.date() if hasattr(committed, "date") else None
        if committed and committed.year < 1997:      # Norfund began in 1997; 1900 = blank cell
            committed = None
        usd = (r.get("Commitment (USD)") or 0) or -(r.get("Invested (USD) - Exits only") or 0)
        country = countries.get(r["Investee"], (0, None))[1]
        out.append({
            "deal_id": f"{r['Investee']}|{committed}|{r.get('Instrument')}|{i}",
            "project_name": r["Investee"], "company": r["Investee"],
            "country": None if country == "No Country Distribution" else country,
            "country_code": None, "sector": r.get("Sector"),
            "description": r.get("Sub-Sector"),   # NACE-style text, specific enough to match
            "status": r.get("Status"), "approval_year": committed.year if committed else None,
            "start_date": committed, "end_date": None, "amount_usd": usd or None,
            "amount": None, "currency": r.get("Contract Currency"), "url": None,
            "outcome_flag": None,
        })
    return out


# --- IFU --------------------------------------------------------------------------------------

IFU_SECTION = re.compile(r"^\s*(?P<place>\S.*?) (?P<kind>ACTIVE|EXITED) PROJECTS\s*$")
# the row ends with "[ESG] 1995 - 2003<flags>" or "2009 - <flags>" (active); flags may hold
# '*' (operation discontinued), '#n' (holding company), 'F' (fund), '^' (PDP), digits, '¤'.
IFU_TAIL = re.compile(r"\s(?:(?P<esg>A|B\+|B|C)\s+)?(?P<y0>(?:19|20)\d\d) - ?"
                      r"(?P<y1>(?:19|20)\d\d)?(?P<flags>\s?[*#F^¤\d]\S*)?\s*$")
IFU_NUM = re.compile(r"^[\d.,]+$")


def parse_ifu(text: str) -> list[dict]:
    """IFU project-portfolio text (pdftotext -layout) -> one row per project.

    Rows are split on runs of 2+ spaces: name, activity, then numeric columns, then the
    period. Lines that do not end in a period (headers, totals, wrapped text) are skipped.
    Indented rows are the report's italic "indirect projects": financed through a parent
    company whose row carries the money, and left out of the report's own project counts.
    """
    out, place, kind = [], None, None
    for line in text.splitlines():
        sec = IFU_SECTION.match(line)
        if sec and sec.group("place") == sec.group("place").upper():
            place, kind = sec.group("place").strip().title(), sec.group("kind").lower()
            continue
        if place is None or line.lstrip().startswith("Total "):
            continue
        tail = IFU_TAIL.search(line)
        if not tail:
            continue
        cells = [c for c in re.split(r"\s{2,}", line[:tail.start()].strip()) if c]
        if len(cells) < 2 or IFU_NUM.match(cells[0]) or IFU_NUM.match(cells[1]):
            continue
        name, activity = cells[0], cells[1]
        indirect = len(line) - len(line.lstrip(" ")) >= 2
        y0, y1, flags = int(tail.group("y0")), tail.group("y1"), tail.group("flags") or ""
        out.append({
            "deal_id": f"{place}|{name}|{y0}|{len(out)}",
            "project_name": name, "company": name, "country": place, "country_code": None,
            "sector": "indirect" if indirect else "direct", "description": activity,
            "status": kind, "approval_year": y0, "start_date": None,
            "end_date": dt.date(int(y1), 12, 31) if y1 else None,
            "amount_usd": None, "amount": None, "currency": "DKK", "url": None,
            "outcome_flag": "discontinued" if "*" in flags else None,
        })
    return out


def pdf_layout_text(pdf: Path) -> str:
    import subprocess

    res = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True,
                         text=True, check=True)
    return res.stdout


# --- families -------------------------------------------------------------------------------

SHORT_TEXT = 250   # characters: a deal text this short is about whatever it names


def match_families(deals: pl.DataFrame, rules: pl.DataFrame) -> pl.DataFrame:
    """Deals x rules where the rule's regex (case-insensitive) hits the deal's own text, its
    optional `unless` regex does not, and the family is what the deal is about.

    Only project name, company and description are searched: sector labels are taxonomies
    ("Agribusiness & Forestry") that would match every deal in a broad class. Long descriptions
    mention products in passing (inputs, a parent group's other businesses, a retailer's
    range), so a family counts only if one of its words is in the project or company name, the
    whole text is short (SHORT_TEXT), or its words occur at least twice.
    """
    compiled: dict[str, list] = {}
    for rule in rules.iter_rows(named=True):
        compiled.setdefault(rule["family"], []).append(
            (rule["pattern"], re.compile(rule["pattern"], re.IGNORECASE),
             re.compile(rule["unless"], re.IGNORECASE) if rule.get("unless") else None))
    hits = []
    for r in deals.select("source", "deal_id", "project_name", "company",
                          "description").iter_rows(named=True):
        name = " | ".join(t for t in (r["project_name"], r["company"]) if t)
        text = " | ".join(t for t in (name, r["description"]) if t)
        for family, rxs in compiled.items():
            found = [(pattern, m) for pattern, rx, unless in rxs
                     if not (unless and unless.search(text)) for m in rx.finditer(text)]
            if not (len(found) >= 2 or (found and len(text) <= SHORT_TEXT)
                    or any(m.start() < len(name) for _, m in found)):
                continue
            first = {pattern: m.group(0) for pattern, m in reversed(found)}
            hits += [{"source": r["source"], "deal_id": r["deal_id"], "family": family,
                      "rule": pattern, "matched": matched} for pattern, matched in first.items()]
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
        elif spec["kind"] == "norfund_xlsx":
            path = http.download(spec["url"], raw / name / Path(spec["url"]).name,
                                 refresh=refresh)
            rows = parse_norfund(path)
        elif spec["kind"] == "ifu_pdf":
            path = http.download(spec["url"], raw / name / Path(spec["url"]).name,
                                 refresh=refresh)
            rows = parse_ifu(pdf_layout_text(path))
            direct = sum(r["sector"] == "direct" for r in rows)
            expected = spec["expected_projects"]
            if abs(direct - expected) > 0.03 * expected:
                raise RuntimeError(f"IFU: parsed {direct} direct projects, the report says "
                                   f"{expected}")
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
    dest = paths().parquet / "dfi_deals" / "data.parquet"
    dest.parent.mkdir(parents=True, exist_ok=True)
    deals.write_parquet(dest)
    log.info("dfi: %d deals", deals.height)
    return {"dfi_deals": dest}
