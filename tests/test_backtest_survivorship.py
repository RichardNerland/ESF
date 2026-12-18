import polars as pl
import pytest

from esf.backtest import survivorship as S


def test_chapman_known_values_and_bounds():
    n, se = S.chapman(10, 10, 10)          # identical lists: nothing unseen
    assert n == pytest.approx(10) and se == 0
    n, _ = S.chapman(20, 30, 5)            # (21*31)/6 - 1
    assert n == pytest.approx(107.5)
    with pytest.raises(ValueError):
        S.chapman(3, 4, 5)


def test_chapman_never_below_union():
    for n_a in range(8):
        for n_b in range(8):
            for m in range(min(n_a, n_b) + 1):
                assert S.chapman(n_a, n_b, m)[0] >= n_a + n_b - m - 1e-9


def test_estimate_counts_overlap_by_stratum():
    att = pl.DataFrame({
        "family": ["nuts"] * 4, "country_iso3": ["TZA", "TZA", "KEN", "TZA"],
        "start_year": [1975, 1978, 1974, 1990],
        "source_types": ["dfi_commitment+report_operator", "dfi_commitment",
                         "search_evaluation", "report_operator"],
        "ended": ["closed", None, "closed", None]})
    est = S.estimate(att, {"TZA": "Africa", "KEN": "Africa"})
    r70 = est.filter(pl.col("decade") == 1970).row(0, named=True)
    assert (r70["n_a"], r70["n_b"], r70["m"], r70["observed"]) == (2, 2, 1, 3)
    assert r70["failed_a"] == 1 and r70["failed_b_only"] == 1
    assert r70["n_hat"] == pytest.approx(3.5) and r70["estimable"]
    assert not est.filter(pl.col("decade") == 1990)["estimable"].item()
