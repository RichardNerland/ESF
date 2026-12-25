import numpy as np
import polars as pl
import pytest

from esf_forecaster import costs, eu, exports, prices
from esf_forecaster.questions import render


def trade(x: np.ndarray) -> exports.Trade:
    n, k, y = x.shape
    return exports.Trade(np.array([f"C{i:02d}" for i in range(n)]), np.array([f"{600 + i}" for i in range(k)]), x, x * 0, x.sum(1) + 1e8, np.full((n, y), 1_500.0), np.full((n, y), 2e7),
                         {}, {f"{600 + i}": f"thing {i}" for i in range(k)})


@pytest.fixture
def world() -> exports.Trade:
    return trade(np.random.default_rng(0).lognormal(12, 2, (12, 20, exports.LAST - exports.FIRST + 1)))


def test_training_resolves_before_the_test_starts():
    assert max(y + h + 1 for y, h in exports.TRAIN) <= 2004
    assert min(y for y, _ in exports.TEST.values()) >= 2003


def test_the_future_never_changes_a_prompt(world):
    row = exports.sample(exports.cohort(world, 1990, 10), 40, 0).row(0, named=True)
    before = exports.question(world, row, "t")
    world.x[..., 1992 - exports.FIRST:] *= 50
    after = exports.question(world, row, "t")
    assert before.prompt == after.prompt and before.features == after.features


def test_prompt_hides_country_and_year(world):
    q = exports.question(world, exports.sample(exports.cohort(world, 1990, 10), 40, 0).row(0, named=True), "t")
    assert q.cluster not in render(q, False) and "1990" not in render(q, False) and "2000" not in render(q, False)


def test_sampling_ignores_what_happened_next(world):
    d = exports.cohort(world, 1990, 10)
    pick = lambda e: exports.sample(e, 40, 1).select("c", "p").rows()
    assert pick(d) == pick(d.with_columns(later=pl.lit(1e9)))


def test_weights_add_back_to_every_line(world):
    d = exports.cohort(world, 1990, 10)
    assert exports.sample(d, 40, 0)["weight"].sum() == pytest.approx(len(d))


def figure(row: int, doc: str, value: float, **kw) -> dict:
    return {"row": row, "source_doc_id": doc, "parameter_name": "farmgate_price_usd_per_t", "unit": "usd_per_t", "value": value, "commodity": "cocoa", "conversion_process": None, "country_iso3": "GHA",
            "data_year": 2020, "basis": "observed"} | kw


def test_cost_peers_come_from_other_reports():
    pool = [figure(i, f"d{i}", 1_000.0 + i) for i in range(1, 8)] + [figure(20, "mine", 77_777.0), figure(21, "copy", 1_234.0)]
    q = costs.question(figure(0, "mine", 1_234.0), pool, 0)
    assert q is not None and "77800" not in q.prompt and "1230" not in q.prompt and "1.23e" not in q.prompt


def test_a_price_needs_a_like_product():
    pool = [figure(i, f"d{i}", 100.0 + i, commodity="cassava roots") for i in range(8)]
    assert costs.question(figure(9, "mine", 500.0, commodity="cotton seed"), pool, 0) is None
    assert costs.question(figure(9, "mine", 500.0, commodity="Cassava (fresh)"), pool, 0) is not None


def test_people_are_shown_in_millions(world):
    q = exports.question(world, exports.sample(exports.cohort(world, 1990, 10), 40, 0).row(0, named=True), "t")
    assert "People: 20 million" in q.prompt


def test_cost_question_needs_enough_peers():
    assert costs.question(figure(0, "mine", 1_234.0), [figure(1, "a", 900.0)], 0) is None


def test_month_arithmetic():
    assert [eu.shift("2026-01", k) for k in (-1, 0, 12, -13)] == ["2025-12", "2026-01", "2027-01", "2024-12"]


def test_eu_question_leaves_a_gap_and_stays_open_until_published():
    v = {eu.shift("2022-01", k): 1e5 + k for k in range(58)}  # to 2026-10
    ask = lambda first, data=v: eu.question("KEN", "Kenya", "0709", "Vegetables", data, first, "2026-10", "t")
    done, live = ask("2026-09"), ask("2026-11")
    assert done.value == v["2026-09"] + v["2026-10"] and live.value is None
    assert "to 2026-07," in done.prompt
    changed = v | {"2026-08": 9e9, "2026-09": 9e9, "2026-10": 9e9}
    assert ask("2026-09", changed).prompt == done.prompt and ask("2026-09", changed).levels == done.levels


def test_eurostat_queue_reply_is_an_error():
    with pytest.raises(AssertionError):
        eu.parse_csv('<?xml version="1.0"?><queued/>')


def crops() -> list[dict]:
    rng = np.random.default_rng(0)
    return [{"iso3": f"C{c:02d}", "region": "R", "item": item, "year": y, "value": float(rng.lognormal(6, 0.5))} for item in ("Cassava, fresh", "Cashew nuts, in shell") for c in range(40) for y in range(2010, 2016)]


def test_farm_price_countries_never_cross_over():
    out = prices.from_rows(crops(), set())
    train, test = (out[f"farm_prices_{k}"] for k in ("train", "test"))
    held_out = {q.cluster for q in test}
    assert train and test and not held_out & {q.cluster for q in train}
    assert not any(f"; {iso}; " in q.prompt for q in train for iso in held_out)


def test_a_country_never_sees_its_own_prices():
    for q in prices.from_rows(crops(), set())["farm_prices_train"]:
        assert q.prompt.count(f"; {q.cluster}; ") == 1  # only the line that says what is asked


def test_prices_a_costs_test_may_quote_are_left_out():
    iso = next(q.cluster for q in prices.from_rows(crops(), set())["farm_prices_train"])
    out = prices.from_rows(crops(), prices.blocked([(iso, "cassava (fresh tubers)"), (None, "maize")]))["farm_prices_train"]
    mine = [q.id for q in out if q.cluster == iso]
    assert mine and not any("Cassava" in i for i in mine)
