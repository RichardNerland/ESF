import json

from esf.backtest import site


def test_md_to_html_escapes_and_keeps_structure():
    out = site.md_to_html("# Title\n\nSome <b>text</b> and **bold**.\n\n## Part\n\n"
                          "- first item\n  continues here\n- `code` item\n")
    assert "&lt;b&gt;" in out and "<strong>bold</strong>" in out
    assert "<h3>Part</h3>" in out and "Title" not in out
    assert "<li>first item continues here</li>" in out and "<code>code</code>" in out


def _res(kind="trade", family="fruit", share=0.0004, flags=None, failed=0, claimed=0):
    res = {"plan": {"kind": kind, "family": family, "name": "x", "code_note": "lumped codes"},
           "attempts": {"n": 3, "n_failed": failed, "n_claimed": claimed, "rows": []}}
    if kind == "trade":
        res["screens"] = {"target_share": share, "flags": flags or {
            "feedstock": False, "nascent": False, "peers": False, "related": False},
            "target_series": [{"export_value": 2e5}, {"export_value": 6e5}]}
    return res


CFG = {"nascent_min": 0.0005}


def test_plan_questions_follow_screens_family_and_history():
    q = [x["text"] for x in site.plan_questions(_res(failed=2, claimed=1), CFG)]
    assert any("0.040% of world trade" in t for t in q)              # below the nascent bar
    assert any("$0.2M to $0.6M" in t for t in q)
    assert any("raw-material base" in t for t in q)                    # fruit, no feedstock
    assert any("2 documented failure" in t for t in q) and "lumped codes" in q
    wood = [x["text"] for x in site.plan_questions(_res(family="wood"), CFG)]
    assert any("log base" in t for t in wood) and not any("raw-material base" in t for t in wood)
    carbon = site.plan_questions(_res(kind="non_trade"), CFG)
    assert "Not a traded good" in carbon[0]["text"]


def test_clean_makes_json_safe():
    out = site._clean({"a": float("nan"), "b": [1.23456789, (2, 3)], 4: True})
    assert json.dumps(out) == '{"a": null, "b": [1.234568, [2, 3]], "4": true}'
