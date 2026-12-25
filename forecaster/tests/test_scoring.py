import numpy as np
import pytest

from esf_forecaster import rivals, score
from esf_forecaster.questions import INVALID, Question


def many(n: int, seed: int, country: str = "C") -> list[Question]:
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        x = float(rng.random())
        out.append(Question(id=f"{country}{seed}-{i}", family="exports", group="g", cluster=f"{country}{i % 20}", prompt="?", levels=(1.0, 2.0), labels=("a", "b"), features={"x": x, "noise": float(rng.random())},
                            value=float((rng.random() < x) + (rng.random() < x))))
    return out


def test_trees_beat_the_base_rate_when_there_is_something_to_learn():
    train, test = many(2_000, 1), many(800, 2)
    gap, lo, _ = score.compare(test, rivals.trees(train, test), rivals.base_rate(train, test))
    assert gap > 0 and lo > 0


def test_no_edge_is_not_called_an_edge():
    qs = many(400, 3)
    rng = np.random.default_rng(0)
    a, b = ({q.id: (float(rng.uniform(0.4, 0.6)), 0.3) for q in qs} for _ in range(2))
    _, lo, hi = score.compare(qs, a, b)
    assert lo < 0 < hi


def test_forecasts_never_rise_with_the_level():
    train, test = many(500, 1), many(100, 2)
    assert all(p[0] >= p[1] for f in (rivals.trees(train, test), rivals.base_rate(train, test)) for p in f.values())


def test_missing_forecasts_count_against_you():
    qs = many(10, 1)
    assert score.scores(qs, {}).tolist() == [INVALID] * 10


def test_reference_forecasts_cover_every_training_question():
    qs = many(300, 1)
    assert all(set(rivals.held_out(f, qs)) == {q.id for q in qs} for f in (rivals.trees, rivals.base_rate))


def test_weights_count():
    qs = many(2, 1)
    qs = [Question(**{**q.__dict__, "weight": w, "value": v}) for q, w, v in zip(qs, (3.0, 1.0), (2.0, 0.0))]
    assert score.calibration(qs, {q.id: (0.5, 0.5) for q in qs})[0][2] == pytest.approx(0.75)
