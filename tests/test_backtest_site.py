import json
import re

from esf.backtest import site


def test_nice_max_covers_value():
    for v in (0.3, 1, 3.7, 12, 55, 240):
        assert site.nice_max(v) >= v


def test_line_chart_series_labels_and_escaping():
    out = site.line_chart([2000, 2001, 2002], [("Côte d'Ivoire", [0.0, 1.0, 2.0]),
                                               ("<b>X</b>", [3.0, 2.0, 1.0])], "t")
    assert out.count("<polyline") == 2
    assert "<b>X</b>" not in out and "&lt;b&gt;X&lt;/b&gt;" in out
    points = json.loads(__import__("html").unescape(re.search(r'data-points="([^"]*)"', out)[1]))
    assert points["years"] == [2000, 2001, 2002] and points["series"][1]["values"][0] == 3.0


def test_end_labels_do_not_collide():
    out = site.line_chart([2000, 2001], [("A", [1.0, 1.0]), ("B", [1.0, 1.0])], "t")
    ys = sorted(float(y) for y in re.findall(r'class="lbl" x="[\d.]+" y="([\d.]+)"', out))
    assert ys[1] - ys[0] >= 14
