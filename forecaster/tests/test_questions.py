import json
import math

import numpy as np
import pytest

from esf_forecaster.questions import INVALID, Question, load, money, parse, render, reward, save

HINTED = {"past_rate": (0.8, 0.4, 0.1), "trees": (0.7, 0.3, 0.1)}


def ask(value: float | None = 7.0, **kw) -> Question:
    return Question(id=kw.pop("id", "q"), family="exports", group="g", cluster=kw.pop("cluster", "KEN"), prompt="How big?", levels=(1.0, 5.0, 10.0), labels=("$1", "$5", "$10"), value=value, **kw)


def line(*p: float) -> str:
    return json.dumps(dict(zip(("$1", "$5", "$10"), p)))


def test_numbers_in_quotes_count():
    assert parse('{"$1": "0.9", "$5": "0.5", "$10": "0.1"}', ask()) == (0.9, 0.5, 0.1)
    assert parse('{"$1": "high", "$5": "0.5", "$10": "0.1"}', ask()) is None


def test_reads_the_last_line_only():
    assert parse(f"thinking\n{line(1, 1, 1)}\nso\n{line(0.9, 0.5, 0.1)}\n", ask()) == (0.9, 0.5, 0.1)
    assert parse(f"```json\n{line(0.9, 0.5, 0.1)}\n```", ask()) == (0.9, 0.5, 0.1)


@pytest.mark.parametrize("bad", ["", "0.5", line(0.1, 0.5, 0.9), line(1.2, 0.5, 0.1), '{"$1": 0.5}', '{"$1": true, "$5": 0, "$10": 0}', '{"$1": NaN, "$5": 0, "$10": 0}', "[]", line(0.9, 0.5, 0.1) + "\nHope that helps"])
def test_bad_replies_score_as_invalid(bad):
    assert parse(bad, ask()) is None
    assert reward(None, ask()) == INVALID


def test_prompt_never_holds_the_answer():
    text = render(ask(value=7.123, hints=HINTED))
    assert "7.123" not in text and all(x in text for x in ("$1", "$5", "$10"))


def test_honest_forecast_scores_best():
    rng = np.random.default_rng(0)
    q, truth = ask(), (0.7, 0.3, 0.02)
    expected = lambda p: sum(t * math.log(a) + (1 - t) * math.log(1 - a) for a, t in zip(p, truth))
    assert all(expected(truth) >= expected(tuple(rng.random(3))) for _ in range(500))
    assert reward((0.5, 0.5, 0.5), q) == pytest.approx(math.log(0.5)) and INVALID < math.log(0.5)


def test_hints_are_shown_only_when_asked_for():
    q = ask(hints=HINTED)
    assert "80.0%" in render(q) and "70.0%" in render(q) and "80.0%" not in render(q, hints=False)
    with pytest.raises(AssertionError):
        render(ask())


def test_hints_do_not_change_the_reward():
    assert reward((0.9, 0.5, 0.2), ask(hints=HINTED)) == reward((0.9, 0.5, 0.2), ask())


def test_open_questions_cannot_be_scored():
    with pytest.raises(AssertionError):
        reward((0.5, 0.5, 0.5), ask(value=None))


def test_round_trip(tmp_path):
    qs = [ask(id="a", features={"x": 1.0}, hints=HINTED), ask(id="b", value=None)]
    save(tmp_path / "q.jsonl", qs)
    assert load(tmp_path / "q.jsonl") == qs


def test_money():
    assert [money(x) for x in (0, 950, 1e6, 49_600_000, 2.5e8)] == ["$0", "$950", "$1M", "$50M", "$250M"]
