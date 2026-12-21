import polars as pl
import pytest
import yaml

from esf.backtest import prospects as P

CFG = {"min_value_usd": 1e6, "min_world_usd": 1e9, "min_headroom_usd": 25e6, "share_max": 0.01,
       "share_floor": 1e-4, "target_multiple": 3.0, "target_min": 0.001, "max_recent_growth": 2.0,
       "export_import_min": 0.25, "export_import_min_machinery": 1.0, "per_country": 4,
       "per_heading": 3, "best_n": 25, "best_per_country": 3, "best_per_heading": 2}


def make(kenya: dict[int, float], imports: float = 0, hs4: str = "0304") -> pl.DataFrame:
    """Kenya's exports by year, against a Chinese total that keeps the world market at $20B."""
    rows = [("KEN", hs4, y, v, imports, 0.5) for y, v in kenya.items()]
    rows += [("CHN", hs4, y, 20e9 - v, 0, 0.5) for y, v in kenya.items()]
    h4 = pl.DataFrame(rows, orient="row", schema={
        "iso3": pl.Utf8, "hs4": pl.Utf8, "year": pl.Int64, "value": pl.Float64,
        "imports": pl.Float64, "distance": pl.Float64})
    gdp = h4.select("iso3", "year").unique().with_columns(gdp_pc=pl.lit(2000.0))
    return P.panel(h4, gdp, ["KEN"], {"KEN": "Africa", "CHN": "Asia"})


STEADY = {y: 40e6 for y in range(2010, 2021)}


def test_steady_small_exporter_passes_with_headroom_at_three_times_its_share():
    [row] = P.candidates(make(STEADY), 2020, CFG, []).iter_rows(named=True)
    assert row["iso3"] == "KEN"
    assert row["headroom"] == pytest.approx(80e6)       # 3 x 0.2% of $20B, less today's $40M
    assert row["score"] == pytest.approx(80e6 / 2000)


@pytest.mark.parametrize("panel_args, excluded", [
    ({"kenya": {**STEADY, 2018: 0}}, []),               # a year without exports
    ({"kenya": {**STEADY, 2020: 300e6}}, []),           # already 1.5% of the world
    ({"kenya": {**STEADY, 2015: 10e6}}, []),            # share has quadrupled in five years
    ({"kenya": STEADY, "imports": 200e6}, []),             # mostly passing on imports
    ({"kenya": STEADY, "imports": 50e6, "hs4": "8501"}, []),  # stricter for machinery
    ({"kenya": STEADY}, ["03"]),                        # excluded chapter
])
def test_screens_reject(panel_args, excluded):
    assert P.candidates(make(**panel_args), 2020, CFG, excluded).is_empty()


def test_outcome_is_null_until_ten_years_are_known():
    d = make({**STEADY, 2020: 100e6}).filter(pl.col("iso3") == "KEN").with_columns(
        y=P.took_off(CFG))
    by_year = dict(d.select("year", "y").iter_rows())
    assert by_year[2010] is True and by_year[2011] is None


def test_missing_year_counts_as_zero_exports():
    d = make({y: v for y, v in STEADY.items() if y != 2019})
    # 2019 has no rows at all, so 2020 cannot pass the four-year test
    assert P.candidates(d, 2020, CFG, []).is_empty()


def test_pick_caps_countries_and_headings():
    ranked = pl.DataFrame({"iso3": ["A", "A", "B", "C"], "hs4": ["1", "2", "1", "1"]})
    assert P.pick(ranked, 3, 1, 2).rows() == [("A", "1"), ("B", "1")]


def _review(rank, iso3, total, verdict="keep"):
    vals = [2] * (total // 2) + [1] * (total % 2)
    return {"rank": rank, "iso3": iso3, "hs4": "0304", "product": "x", "verdict": verdict,
            "scores": dict(zip(P.SCORES, vals + [0] * (5 - len(vals)), strict=True))}


def test_best_puts_keeps_first_then_score_and_never_places_a_drop(tmp_path):
    longlist = pl.DataFrame({"rank": [1, 2, 3], "iso3": ["A", "B", "C"], "hs4": ["0304"] * 3,
                             "product": ["Fish fillets"] * 3})
    f = tmp_path / "r.yaml"
    f.write_text(yaml.safe_dump([_review(1, "A", 9, "maybe"), _review(2, "B", 8),
                                 _review(3, "C", 10, "drop")]))
    rows = P.best(longlist, f, CFG)
    assert [(r["iso3"], r["place"]) for r in rows] == [("B", 1), ("A", 2), ("C", None)]
    f.write_text(yaml.safe_dump([_review(1, "A", 5)]))
    with pytest.raises(ValueError, match="no review"):
        P.best(longlist, f, CFG)
