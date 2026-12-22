import datetime as dt

import polars as pl
import pytest

from esf.config import SEEDS_DIR
from esf.etl import dfi

IFC = {"project_number": "10006", "project_name": "AEF Kabojja", "company_name": "Kabojja School",
       "country": "Uganda", "wb_country_code": "UG", "industry": "Health", "department": "MAS",
       "status": "Completed", "board_approval___calendar_year": 2000,
       "ifc_invested_date": "02-Feb-2001", "ifc_signed_date": "03-Oct-2000",
       "total_ifc_investment_as_approved_by_boardmillion__usd": None,
       "ifc_investment_for_loanmillion__usd": 0.35, "ifc_investment_for_equitymillion__usd": 0.1,
       "project_url": "https://x"}

IATI = b"""<iati-activities version="2.03">
 <iati-activity default-currency="USD">
  <iati-identifier>XM-DAC-46002-P-ZZ-1</iati-identifier>
  <title><narrative>Cashew processing plant</narrative></title>
  <description type="1"><narrative>Expansion of RCN shelling in Bouake.</narrative></description>
  <participating-org role="4"><narrative>Olam Ivoire</narrative></participating-org>
  <activity-status code="5"/>
  <activity-date type="1" iso-date="2012-03-01"/><activity-date type="2" iso-date="2012-06-15"/>
  <recipient-country code="CI"><narrative>Cote d'Ivoire</narrative></recipient-country>
  <sector code="32161"><narrative>Agro-industries</narrative></sector>
  <transaction><transaction-type code="2"/><value currency="USD">1000000</value></transaction>
  <transaction><transaction-type code="2"/><value>500000</value></transaction>
  <transaction><transaction-type code="3"/><value>900000</value></transaction>
 </iati-activity>
 <iati-activity default-currency="EUR">
  <iati-identifier>EBRD-2</iati-identifier><title>Sawmill</title>
  <activity-status code="2"/><activity-date type="start-planned" iso-date="2005-01-01"/>
  <transaction><transaction-type code="C"/><value>200</value></transaction>
 </iati-activity>
</iati-activities>"""


def test_ifc_row_sums_instruments_and_uses_invested_date():
    r = dfi.ifc_row(IFC)
    assert r["amount_usd"] == pytest.approx(450_000)
    assert r["start_date"] == dt.date(2001, 2, 2) and r["approval_year"] == 2000
    assert r["country_code"] == "UG" and r["status"] == "Completed"


def test_parse_iati_commitments_status_dates_and_v1_text():
    a, b = dfi.parse_iati(IATI)
    assert a["deal_id"] == "XM-DAC-46002-P-ZZ-1" and a["company"] == "Olam Ivoire"
    assert a["status"] == "cancelled" and a["start_date"] == dt.date(2012, 6, 15)
    assert a["amount"] == 1_500_000 and a["amount_usd"] == 1_500_000   # disbursement ignored
    assert a["country_code"] == "CI" and a["sector"] == "Agro-industries"
    assert b["project_name"] == "Sawmill" and b["currency"] == "EUR" and b["amount_usd"] is None
    assert b["approval_year"] == 2005 and b["status"] == "implementation"


def test_unparsed_date_fails_loudly():
    with pytest.raises(ValueError):
        dfi._date("sometime in 2001")


def test_family_rules_match_whole_words_only():
    names = ["Cashew processing", "Hollywood studios", "Kiln-dried timber",
             "Timber plantation for a pulp mill", "Fruit juice and dairy", "Dried fruit exporter"]
    n = len(names)
    deals = pl.DataFrame({"source": ["a"] * n, "deal_id": [str(i) for i in range(n)],
                          "project_name": names, "company": [None] * n, "sector": [None] * n,
                          "description": [None] * n})
    rules = pl.read_csv(SEEDS_DIR / "dfi_family_rules.csv")
    hits = dfi.match_families(deals, rules)
    assert set(zip(hits["deal_id"], hits["family"])) == {("0", "nuts"), ("2", "wood"),
                                                         ("3", "pulp_to_paper"),
                                                         ("4", "dairy"), ("5", "fruit")}


def test_family_needs_more_than_a_passing_mention():
    filler = "The company plans to expand its operations and hire more staff. " * 5
    texts = {"passing": filler + "It also sells rice.",
             "twice": filler + "It mills rice. The rice is exported.",
             "short": "Rice milling",
             "retailer": "Supermarket chain selling rice"}
    deals = pl.DataFrame({"source": ["a"] * 5, "deal_id": [*texts, "named"],
                          "project_name": ["P"] * 4 + ["Delta Rice Mill"], "company": [None] * 5,
                          "description": [*texts.values(), filler]})
    rules = pl.DataFrame({"family": ["rice"], "pattern": [r"\brice\b"],
                          "unless": [r"\bsupermarket\b"]})
    assert set(dfi.match_families(deals, rules)["deal_id"]) == {"twice", "short", "named"}


def test_ifc_detail_strips_html_and_handles_empty():
    payload = {"ProjectName": "X", "Sector": "Fruit processing",
               "ProjectOverView": {"Project_Description": "<p>Mango&nbsp;pulp <b>plant</b></p>"},
               "SponsorCostLocation": {"Sponsor": "<p>Olam &amp; Co</p>"},
               "Psw": {"Total_Project_Cost": "12.5 million (USD)"}}
    d = dfi.ifc_detail(payload)
    assert d == {"ifc_sector": "Fruit processing", "description": "Mango pulp plant",
                 "sponsor": "Olam & Co", "total_project_cost": "12.5 million (USD)"}
    assert dfi.ifc_detail({"ProjectName": None}) == {}


IFU_TEXT = """\
 ALGERIA EXITED PROJECTS
 Aldaph                                   Pharmaceuticals                      11.4              34.1         0.0        357.2         240                 B     2000 - 2002
 Altec                                    Engineering                           0.6                           0.6          3.0          50                 C     1971 - 1977*
 Total 2 exited projects in Algeria                                            22.1              42.6         1.4        402.2         510
5 | PROJECT PORTFOLIO 2024 - AFRICA
 CHINA ACTIVE PROJECTS
 AVK Adv Castings (Anhui)            Casting of steel                     25.8              25.4        32.0        119.6         90            66    B     2011 - #1
   Xoco Fine Cocoa Nicaragua                  Production of fine cocoa                    B     2008 - 2014
 African Infrastr. Fund                          Investment in infrastructure         8.6                          6.4      3,471.3                       51     C     2000 - 20149F
"""


def test_parse_ifu_rows_flags_and_indirect():
    rows = dfi.parse_ifu(IFU_TEXT)
    assert [r["project_name"] for r in rows] == [
        "Aldaph", "Altec", "AVK Adv Castings (Anhui)", "Xoco Fine Cocoa Nicaragua",
        "African Infrastr. Fund"]
    aldaph, altec, avk, xoco, aif = rows
    assert aldaph["country"] == "Algeria" and aldaph["status"] == "exited"
    assert aldaph["approval_year"] == 2000 and aldaph["end_date"] == dt.date(2002, 12, 31)
    assert aldaph["outcome_flag"] is None and altec["outcome_flag"] == "discontinued"
    assert avk["status"] == "active" and avk["end_date"] is None and avk["sector"] == "direct"
    assert xoco["sector"] == "indirect"
    assert aif["end_date"] == dt.date(2014, 12, 31) and aif["description"] == "Investment in infrastructure"
