import numpy as np
import polars as pl
import pytest

from esf.backtest import booms


def _trade(path):
    """One small exporter with the given yearly exports, against a flat large one."""
    years = range(1990, 1990 + len(path))
    rows = [{"iso3": "AAA", "code": "0101", "year": y, "v": float(v), "m": 0.0, "distance": 0.5}
            for y, v in zip(years, path, strict=True) if v]
    rows += [{"iso3": "ZZZ", "code": "0101", "year": y, "v": 1e10, "m": 0.0, "distance": 0.9}
             for y in years]
    return pl.DataFrame(rows)


def _run(path):
    incomes = pl.DataFrame([{"iso3": c, "year": y, "y": s} for c, s in (("AAA", .1), ("ZZZ", 1.))
                            for y in range(1990, 2020)])
    return booms.signals(_trade(path), incomes, {"AAA": "Africa", "ZZZ": "Europe"}).filter(
        pl.col("iso3") == "AAA").sort("year")


def test_lasting_rise_is_a_boom_and_a_spike_is_not():
    lasting = _run([5e6] * 8 + [5e8] * 12).filter(pl.col("year") == 1993)
    spike = _run([5e6] * 13 + [5e8] + [5e6] * 6).filter(pl.col("year") == 1993)
    assert lasting["boom"].item() is True
    assert spike["boom"].item() is False


def test_boom_is_unknown_until_eleven_years_have_passed():
    d = _run([5e6] * 20)
    assert d.filter(pl.col("year") > 1998)["boom"].null_count() == 11
    assert d.filter(pl.col("year") <= 1998)["boom"].null_count() == 0


def test_signals_do_not_use_the_future():
    a, b = _run([5e6] * 10 + [5e8] * 10), _run([5e6] * 20)
    at = pl.col("year") == 1999
    assert a.filter(at).select(booms.SIGNALS).equals(b.filter(at).select(booms.SIGNALS))


def test_fit_recovers_the_signal_that_matters():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(4000, len(booms.SIGNALS)))
    boom = rng.random(4000) < 1 / (1 + np.exp(-(2 * x[:, 3] - 2)))
    d = pl.DataFrame(x, schema=booms.SIGNALS).with_columns(boom=pl.Series(boom))
    w = booms.fit(d).weights[1:]
    assert np.argmax(np.abs(w)) == 3 and w[3] > 1


def test_fit_refuses_one_sided_data():
    d = pl.DataFrame(np.zeros((5, len(booms.SIGNALS))), schema=booms.SIGNALS)
    with pytest.raises(AssertionError):
        booms.fit(d.with_columns(boom=pl.lit(False)))


def test_pick_caps_countries_and_products():
    d = pl.DataFrame({"iso3": ["A", "A", "A", "B", "C"], "code": ["1", "2", "3", "1", "1"]})
    got = booms.pick(d, np.array([5., 4., 3., 2., 1.]), 5, per_country=2, per_code=2)
    assert got.rows() == [("A", "1"), ("A", "2"), ("B", "1")]


def test_past_scores_standardise_over_everyone_not_only_the_judged():
    rng = np.random.default_rng(1)
    n, year = 600, 2000
    x = rng.normal(size=(n, len(booms.SIGNALS)))
    d = pl.DataFrame(x, schema=booms.SIGNALS).with_columns(
        iso3=pl.Series([f"C{i % 40:02d}" for i in range(n)]),
        code=pl.Series([f"{i:04d}" for i in range(n)]), screened=pl.lit(True),
        boom=pl.Series(rng.random(n) < 1 / (1 + np.exp(-3 * x[:, 0]))))
    past, now = d.with_columns(year=pl.lit(1980)), d.with_columns(year=pl.lit(year))
    judged = pl.col("iso3") < "C20"
    got = booms.score_past(past, now, judged, range(year, year + 1), 10, draws=200)

    pool = now.with_columns(z=pl.Series(booms.fit(past).score(now))).filter(judged)
    want = booms.pick(pool, pool["z"].to_numpy(), 10, 2, 2)["boom"].sum()
    assert got["booms"] == want and got["picks"] == 10
    assert got["times_chance"] > 1
