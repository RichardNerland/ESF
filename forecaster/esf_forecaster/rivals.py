"""What the model has to beat: the plain base rate, and boosted trees on the same facts the prompt holds."""
from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold

from .questions import Question

Forecasts = dict[str, tuple[float, ...]]


def base_rate(train: Sequence[Question], ask: Sequence[Question]) -> Forecasts:
    out: Forecasts = {}
    width = max(len(q.levels) for q in [*train, *ask])
    table: dict[str, np.ndarray] = {}
    everyone = np.zeros((2, width))
    for q in train:
        cell = table.setdefault(q.group, np.zeros((2, width)))
        for k, y in enumerate(q.outcomes):
            for a in (cell, everyone):
                a[0, k] += q.weight * y
                a[1, k] += q.weight
    overall = (everyone[0] + 1e-9) / (everyone[1] + 2e-9)
    for q in ask:
        hits, n = table.get(q.group, np.zeros((2, width)))
        scale = q.weight if q.weight > 1 else 1.0
        p = (hits + 5 * scale * overall) / (n + 5 * scale)  # five cases' worth of the overall rate
        out[q.id] = tuple(float(a) for a in np.minimum.accumulate(p[: len(q.levels)]))
    return out


def _matrix(qs: Sequence[Question]) -> np.ndarray:
    keys = list(qs[0].features)
    assert all(list(q.features) == keys for q in qs)
    return np.array([[q.features[k] for k in keys] for q in qs])


def trees(train: Sequence[Question], ask: Sequence[Question], seed: int = 0) -> Forecasts:
    x, ask_x = _matrix(train), _matrix(ask)
    width = max(len(q.levels) for q in [*train, *ask])
    p = np.zeros((len(ask), width))
    for k in range(width):
        has = np.array([len(q.levels) > k for q in train])
        y = np.array([q.outcomes[k] if h else 0 for q, h in zip(train, has)])[has]
        if len(set(y)) < 2:
            p[:, k] = y.mean() if len(y) else 0
            continue
        m = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=30, l2_regularization=1.0, random_state=seed, early_stopping=False)
        p[:, k] = m.fit(x[has], y).predict_proba(ask_x)[:, 1]
    p = np.minimum.accumulate(p, axis=1)
    return {q.id: tuple(float(a) for a in row[: len(q.levels)]) for q, row in zip(ask, p)}


def held_out(rival: Callable[[Sequence[Question], Sequence[Question]], Forecasts], train: Sequence[Question], folds: int = 5) -> Forecasts:
    """A forecast for each training question from a rival that never saw its country or report. The better one becomes the reference in the reward."""
    out: Forecasts = {}
    groups = [q.cluster for q in train]
    for a, b in GroupKFold(folds).split(np.zeros(len(train)), groups=groups):
        out |= rival([train[i] for i in a], [train[i] for i in b])
    return out
