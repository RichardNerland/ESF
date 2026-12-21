import json

import polars as pl
import pytest

from esf.backtest import site


def test_md_to_html_escapes_and_keeps_structure():
    out = site.md_to_html("# Title\n\nSome <b>text</b> and **bold**.\n\n## Part\n\n"
                          "- first item\n  continues here\n- `code` item\n")
    assert "&lt;b&gt;" in out and "<strong>bold</strong>" in out
    assert "<h3>Part</h3>" in out and "Title" not in out
    assert "<li>first item continues here</li>" in out and "<code>code</code>" in out


def _res(kind="trade", share=0.0004, failed=0, claimed=0, raw_lift=4.8, big_rate=0.02):
    res = {"plan": {"kind": kind, "family": "cocoa", "name": "x", "code_note": "lumped codes"},
           "attempts": {"n": 3, "n_failed": failed, "n_claimed": claimed, "rows": []},
           "evidence": {"lift": {"feedstock": raw_lift}},
           "evidence_big": {"n_if_passed": {"feedstock": 137},
                            "rate_if_passed": {"feedstock": big_rate}}}
    if kind == "trade":
        res["screens"] = {"target_share": share, "flags": dict.fromkeys(site.SCREENS, False),
                          "target_series": [{"export_value": 2e5}, {"export_value": 6e5}]}
    return res


CFG = {"nascent_min": 0.0005}


def _questions(**kw):
    return [x["text"] for x in site.plan_questions(_res(**kw), CFG)]


def test_plan_questions_follow_screens_chain_and_history():
    q = _questions(failed=2, claimed=1)
    assert any("0.040% of world trade" in t for t in q)              # below the nascent bar
    assert any("$0.2M to $0.6M" in t for t in q)
    assert any("4.8 times the base rate" in t for t in q)
    assert any("2 documented failure" in t for t in q) and "lumped codes" in q
    assert not any("None of the" in t for t in q)
    # a chain where a raw base has not helped, and has never led to a big boom
    q = _questions(raw_lift=0.2, big_rate=0.0)
    assert not any("times the base rate" in t for t in q)
    assert any("None of the 137 past country-years" in t for t in q)
    # a chain with no booms at all has no lift
    assert not any("raw-material base shows" in t for t in _questions(raw_lift=None))
    assert "Not a traded good" in _questions(kind="non_trade")[0]


def test_chain_blocks_cover_every_chain_in_order():
    fam = list(site.CHAIN_LABELS)
    grid = [(f, i, y) for f in fam for i in ("BRA", "KEN", "NLD") for y in (2000, 2010)]
    share = {("rice", "KEN", 2010): 0.02, ("rice", "BRA", 2010): 0.03, ("rice", "NLD", 2010): 0.4}
    base = pl.DataFrame(grid, schema=["family", "iso3", "year"], orient="row").with_columns(
        role=pl.lit("upgraded"))
    boom = (pl.col("family") == "rice") & (pl.col("year") == 2000)
    lifts = pl.DataFrame([{"family": f, "definition": d, "horizon": 10, "value": "True",
                           "screen": s, "lift": 1.0, "boom_rate": 0.1, "base_rate": 0.1,
                           "n_country_years": 1, "n_booms": 0}
                          for f in fam for d in ("growth", "big") for s in reversed(site.SCREENS)])
    blocks = site.chain_blocks({
        "outcomes": base.with_columns(boom_t10=boom & (pl.col("iso3") != "KEN"), grow_t10=boom),
        "exports": base.with_columns(world_share=pl.Series([share.get(g, 0.0) for g in grid])),
        "calibration": lifts, "names": {"KEN": "Kenya", "BRA": "Brazil"}, "hubs": ["NLD"],
        "reverse": pl.DataFrame({"family": ["rice"], "value": [True], "horizon": [10],
                                 "lift": [8.8]})})
    assert [b["family"] for b in blocks] == fam
    rice = next(b for b in blocks if b["family"] == "rice")
    assert [(s["name"], s["values"]) for s in rice["series"]] == [("Brazil", [0.0, 0.03]),
                                                                  ("Kenya", [0.0, 0.02])]
    assert [(b["iso3"], b["big"], b["growth"]) for b in rice["booms"]] == [
        ("BRA", True, True), ("KEN", False, True)]
    assert [r["screen"] for r in rice["lifts"]["big"]] == site.SCREENS
    assert len(rice["reverse"]) == 1 and blocks[0]["booms"] == [] and blocks[0]["series"] == []


def test_attempt_coverage_counts_sources_and_failures_per_chain():
    a = pl.DataFrame({"family": ["rice", "rice", "wood"], "ended": ["closed", None, "dfi_exit"],
                      "source_types": ["dfi_commitment+search_news", "report_operator",
                                       "dfi_commitment"]})
    c = {r["family"]: r for r in site.attempt_coverage(a)}
    assert list(c) == list(site.CHAIN_LABELS)
    assert (c["rice"]["n"], c["rice"]["commitments"], c["rice"]["reports"], c["rice"]["searches"],
            c["rice"]["failed"]) == (2, 1, 1, 1, 1)
    assert c["wood"]["failed"] == 0 and c["tea"]["n"] == 0


def test_clean_makes_json_safe():
    out = site._clean({"a": float("nan"), "b": [1.23456789, (2, 3)], 4: True})
    assert json.dumps(out) == '{"a": null, "b": [1.234568, [2, 3]], "4": true}'


def test_md_to_html_tables_and_italics():
    out = site.md_to_html("Before\n| A | B |\n|---|---|\n| **x** | 2 |\n\n*Ghana (tiles)*\n")
    assert out.startswith("<p>Before</p>") and "<th>A</th><th>B</th>" in out
    assert "<td><strong>x</strong></td><td>2</td>" in out and "---" not in out
    assert "<p><em>Ghana (tiles)</em></p>" in out


def test_ranking_block_needs_places_in_order(tmp_path):
    (tmp_path / "booms_heldback_test.csv").write_text("codes,booms\nhs,2\n")
    path = tmp_path / "ranking.yaml"
    assert site.ranking_block(tmp_path, path) is None
    path.write_text("rows: [{place: 1}, {place: 2}]")
    assert site.ranking_block(tmp_path, path)["test"] == [{"codes": "hs", "booms": 2}]
    path.write_text("rows: [{place: 1}, {place: 3}]")
    with pytest.raises(ValueError, match="places must run"):
        site.ranking_block(tmp_path, path)
