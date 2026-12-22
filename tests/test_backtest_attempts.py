import datetime as dt

import polars as pl
import pytest

from esf.backtest import attempts as A


def test_name_key_drops_legal_forms_and_accents():
    assert A.name_key("Olam Côte d'Ivoire S.A.R.L.") == A.name_key("OLAM COTE D'IVOIRE SARL")
    assert A.name_key("Kenya Nut Company Ltd") == "kenya nut"
    assert A.name_key(None) is None and A.name_key("Ltd.") is None


def test_country_resolver_names_codes_aliases():
    geo = pl.DataFrame({"iso3": ["CIV", "COD"], "iso2": ["CI", "CD"],
                        "name": ["Côte d’Ivoire", "Democratic Republic of the Congo"],
                        "short_name": ["Cote d'Ivoire", "DR Congo"]})
    res = A.country_resolver(geo, pl.DataFrame({"alias": ["Congo, Democratic Republic of"],
                                                "iso3": ["COD"]}))
    assert A.resolve_country(["Cote D'Ivoire", None], res) == "CIV"
    assert A.resolve_country(["Congo, Democratic Republic of", "ZR"], res) == "COD"
    assert A.resolve_country(["Bujumbura", "CI"], res) == "CIV"   # falls back to the code
    assert A.resolve_country(["Africa Region", "3A"], res) is None


def _deals(**over):
    base = {"source": "ifu", "deal_id": "1", "project_name": "Cashew Co", "company": "Cashew Co",
            "country": "Cote d'Ivoire", "country_code": None, "sector": None,
            "description": "Cashew processing", "status": "exited", "approval_year": 1998,
            "start_date": None, "end_date": dt.date(2003, 12, 31), "amount_usd": None,
            "amount": None, "currency": None, "url": None, "outcome_flag": "discontinued"}
    base.update(over)
    return pl.DataFrame([base])


def test_dfi_sources_stage_and_discontinued():
    fam = pl.DataFrame({"source": ["ifu"], "deal_id": ["1"], "family": ["nuts"],
                        "rule": ["x"], "matched": ["Cashew"]})
    src = A.dfi_sources(_deals(), fam, {"cote d ivoire": "CIV"})
    r = src.row(0, named=True)
    assert (r["stage_reached"], r["ended"], r["ended_year"]) == ("financed", "discontinued", 2003)
    assert r["timing"] == "ex_ante" and r["success_sampled"] is False
    with pytest.raises(ValueError, match="no stage mapping"):
        A.dfi_sources(_deals(status="mystery"), fam, {})


def test_build_attempts_merges_same_company_across_sources():
    rows = [
        {"source_type": "dfi_commitment", "source_name": "ifc", "record_id": "1",
         "company": "Kenya Nut Company Ltd", "start_year": 2005, "stage_reached": "financed",
         "ended": "dfi_exit",
         "success_sampled": False, "timing": "ex_ante", "amount_usd": 5e6},
        {"source_type": "report_operator", "source_name": "DOC", "record_id": "p3",
         "company": "Kenya Nut Co.", "start_year": 1974, "stage_reached": "built",
         "ended": "closed",
         "success_sampled": True, "timing": "during", "amount_usd": None},
        {"source_type": "report_operator", "source_name": "DOC", "record_id": "p4",
         "company": "Other", "start_year": None, "stage_reached": "built",
         "success_sampled": True, "timing": "during", "amount_usd": None},
    ]
    src = pl.DataFrame([{**{k: None for k in A.SOURCE_SCHEMA}, "family": "nuts",
                         "country_iso3": "KEN", **r} for r in rows], schema=A.SOURCE_SCHEMA)
    _, att = A.build_attempts(src)
    assert att.height == 2
    knc = att.filter(pl.col("attempt_id") == "KEN:nuts:kenya nut").row(0, named=True)
    assert knc["n_sources"] == 2 and knc["start_year"] == 1974
    assert knc["stage_reached"] == "built" and knc["has_unselected_source"]
    assert knc["source_types"] == "dfi_commitment+report_operator"
    assert knc["ended"] == "closed"                          # failure beats dfi_exit
    ep = A.build_episodes(att)
    assert ep.select("decade", "n_attempts", "n_multi_source").rows() == [(1970, 1, 1)]


def test_search_sources_validates_and_maps():
    raw = pl.DataFrame({c: ["x"] for c in A.SEARCH_COLUMNS}).with_columns(
        company_or_program=pl.lit("Farmapine"), country_iso3=pl.lit("GHA"),
        start_year=pl.lit("1999"), stage_reached=pl.lit("exporting"), ended=pl.lit("closed"),
        ended_year=pl.lit(""), source_type=pl.lit("case_study"), timing=pl.lit("ex_post"),
        source_pub_year=pl.lit("2010"))
    r = A.search_sources(raw, "fruit").row(0, named=True)
    assert (r["start_year"], r["ended"], r["ended_year"]) == (1999, "closed", None)
    assert r["source_type"] == "search_case_study" and r["success_sampled"] is None
    with pytest.raises(ValueError, match="row 2"):
        A.search_sources(raw.with_columns(timing=pl.lit("later")), "fruit")
    r2 = A.search_sources(raw, "fruit__r2").row(0, named=True)    # a later search round
    assert r2["family"] == "fruit" and r2["record_id"] != r["record_id"]


def test_year_ranges_and_bad_text():
    assert A._year("2010-2012", min) == 2010 and A._year("2010-2012", max) == 2012
    assert A._year("c. 1974", min) == 1974 and A._year("1999.0", min) == 1999
    assert A._year(" ", min) is None
    with pytest.raises(ValueError):
        A._year("mid-eighties", min)


def test_dfi_completed_is_an_exit_not_a_failure():
    fam = pl.DataFrame({"source": ["ifu"], "deal_id": ["1"], "family": ["nuts"],
                        "rule": ["x"], "matched": ["Cashew"]})
    r = A.dfi_sources(_deals(status="Completed", outcome_flag=None), fam, {}).row(0, named=True)
    assert r["ended"] == "dfi_exit"


PLACES = frozenset({"ghana", "mali", "malawi", "tanzania", "cote", "ivoire"})


def test_name_core_keeps_the_distinctive_words():
    assert A.name_core("Mim Cashew and Agricultural Products Ltd - cashew processing",
                       PLACES) == ("mim",)
    assert A.name_core("MALI SHI SA", PLACES) == ("shi",)
    assert A.name_core("Newala II factory (CATA)", PLACES) == ("newala", "ii")
    # nothing distinctive left: exact-only marker
    assert A.name_core("Malawi Mangoes (Salima)", PLACES) == ("=", "malawi", "mangoes")


def test_same_firm_prefix_spelling_and_plant_numbers():
    core = lambda n: A.name_core(n, PLACES)
    assert A.same_firm(core("Dorado FZCO"), core("Dorado Free Zone Company"))
    assert A.same_firm(core("INDUSTRIA DE COMPENSADOS SUDATI LTDA"),
                       core("Industria de Compensados Sudati - 2nd MDF line"))
    assert A.same_firm(core("PATISEN SA"), core("PATISSEN"))
    assert A.same_firm(core("Mohamed Enterprises Ltd"), core("Mohammed Enterprises Tanzania"))
    assert not A.same_firm(core("Newala I factory"), core("Newala II factory"))
    assert not A.same_firm(core("Mtama Cashewnut Processing Factory"),
                           core("Mtwara Cashewnut Company"))
    assert not A.same_firm(core("Ghana cashew processing plants"), core("Ghana cashew exporters"))


def test_firm_clusters_do_not_chain_different_plants():
    names = ["Newala I factory (CATA)", "Newala II factory (CATA)", "Newala Processing group"]
    cl = A.firm_clusters(names, PLACES)
    assert cl["Newala I factory (CATA)"] != cl["Newala II factory (CATA)"]
    cl = A.firm_clusters(["Farmapine GH Ltd (cooperative-owned)", "Farmapine Ghana Ltd",
                          "Blue Skies Ltd"], PLACES)
    assert cl["Farmapine GH Ltd (cooperative-owned)"] == cl["Farmapine Ghana Ltd"] == "farmapine gh"
    assert cl["Blue Skies Ltd"] == "blue skies"


def test_build_attempts_matches_dfi_and_search_names():
    rows = [
        {"source_type": "dfi_commitment", "source_name": "ifc", "record_id": "1",
         "company": "MALI SHI SA", "start_year": 2006, "stage_reached": "financed",
         "success_sampled": False, "timing": "ex_ante"},
        {"source_type": "search_news", "source_name": "u", "record_id": "2",
         "company": "Mali Shi SA shea butter plant, Bamako (IFC loan)", "start_year": 2007,
         "stage_reached": "built", "ended": "closed", "timing": "ex_post"},
    ]
    src = pl.DataFrame([{**{k: None for k in A.SOURCE_SCHEMA}, "family": "nuts",
                         "country_iso3": "MLI", **r} for r in rows], schema=A.SOURCE_SCHEMA)
    _, att = A.build_attempts(src, PLACES)
    assert att.height == 1
    r = att.row(0, named=True)
    assert r["attempt_id"] == "MLI:nuts:mali shi" and r["n_sources"] == 2
    assert r["source_types"] == "dfi_commitment+search_news" and r["ended"] == "closed"


def _src(rows, family="nuts", iso3="CIV"):
    return pl.DataFrame([{**{k: None for k in A.SOURCE_SCHEMA}, "family": family,
                          "country_iso3": iso3, "source_name": "s", **r} for r in rows],
                        schema=A.SOURCE_SCHEMA)


def test_claimed_stage_and_outcome_conflict():
    src = _src([
        # the firm's own story, relayed by the press: exporting since 2015
        {"source_type": "search_news", "record_id": "1", "company": "Denia", "start_year": 2015,
         "stage_reached": "exporting", "pub_year": 2023},
        # an evaluation confirms the plant was built, and says it closed
        {"source_type": "search_evaluation", "record_id": "2", "company": "Denia",
         "start_year": 2015, "stage_reached": "built", "ended": "closed", "pub_year": 2021},
        # a DFI commitment confirms financing only, and never records an end
        {"source_type": "dfi_commitment", "record_id": "3", "company": "Kona Agro",
         "start_year": 2012, "stage_reached": "financed", "pub_year": 2012},
        {"source_type": "search_news", "record_id": "4", "company": "Kona Agro",
         "start_year": 2012, "stage_reached": "built", "ended": "closed", "pub_year": 2018},
    ])
    _, att = A.build_attempts(src)
    r = {x["company"]: x for x in att.iter_rows(named=True)}
    denia, kona = r["Denia"], r["Kona Agro"]
    assert denia["stage_reached"] == "exporting" and denia["stage_confirmed"] == "built"
    assert denia["stage_basis"] == "claimed"
    assert denia["outcome_conflict"]          # 2023 source still has it running after 2021 closure
    assert kona["stage_confirmed"] == "financed" and kona["stage_basis"] == "claimed"
    assert not kona["outcome_conflict"]       # the commitment's blank ending is no conflict


def test_unknown_source_type_has_no_evidence_class():
    with pytest.raises(ValueError, match="evidence class"):
        A.evidence_of("search_blog")


def test_family_rules_name_real_chains():
    rules = pl.read_csv(A.SEEDS_DIR / "dfi_family_rules.csv")
    assert set(rules["family"]) == set(A.load_families()["family"])
