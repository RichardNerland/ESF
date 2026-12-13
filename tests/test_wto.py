import polars as pl

from esf import http
from esf.etl import wto
from esf.rankings.paper_boom import tariff_context


def test_fetch_drops_unknown_product_and_partner_codes(monkeypatch):
    calls = []

    def fake(url, cache, *, params, headers, refresh):
        calls.append(dict(params))
        if "999999" in params["pc"]:
            raise http.HttpError('HTTP 400: {"errors":{"SQL":["The following Product codes have '
                                 'not been found in the Product classification of indicator '
                                 '[HS_A_0010]: 999999"]}}')
        if "729" in params.get("p", ""):
            raise http.HttpError('HTTP 400: {"errors":{"SQL":["The following Partner codes '
                                 'have not been found : [729]"]}}')
        return {"body": {"Dataset": [{"Value": 1.0}]}}, False

    monkeypatch.setattr(wto.http, "get_json_cached", fake)
    rows = wto._fetch("u", {"i": "HS_P_0070", "pc": "080132,999999", "p": "384,729"}, {}, False)
    assert rows == [{"Value": 1.0}]
    assert calls[-1]["pc"] == "080132" and calls[-1]["p"] == "384"


def test_tariff_context_latest_values():
    rows = wto.parse([
        {"IndicatorCode": "HS_A_0010", "ReportingEconomyCode": "918", "ProductOrSectorCode":
         "180400", "Year": 2022, "Value": 9.0},
        {"IndicatorCode": "HS_A_0010", "ReportingEconomyCode": "918", "ProductOrSectorCode":
         "180400", "Year": 2024, "Value": 7.7},
    ], "mfn_applied_simple_avg", {"918": "EEC", "384": "CIV"})
    pref = wto.parse([
        {"IndicatorCode": "HS_P_0070", "ReportingEconomyCode": "918", "PartnerEconomyCode": "384",
         "ProductOrSectorCode": "180400", "Year": 2024, "Value": 0.0},
    ], "lowest_preferential_avg", {"918": "EEC", "384": "CIV"})
    mfn, best = tariff_context(pl.concat([rows, pref]))
    assert mfn.filter(pl.col("hs6") == "180400")["mfn_eu_pct"].item() == 7.7
    assert best.row(0, named=True) == {"iso3": "CIV", "hs6": "180400",
                                       "best_pref_major_markets_pct": 0.0}
