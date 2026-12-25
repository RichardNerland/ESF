"""Score forecasts and say whether one beats another. The range resamples whole countries or reports, not single questions."""
from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from .questions import INVALID, Question, log_score
from .rivals import Forecasts


def scores(qs: Sequence[Question], f: Forecasts) -> np.ndarray:
    """A missing forecast is an invalid one."""
    assert set(f) <= {q.id for q in qs}, "forecasts for questions not in this set"
    return np.array([log_score(f[q.id], q.outcomes) if q.id in f else INVALID for q in qs])


def compare(qs: Sequence[Question], a: Forecasts, b: Forecasts, draws: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """How much better a is than b, with a 95% range."""
    w, gap = np.array([q.weight for q in qs]), scores(qs, a) - scores(qs, b)
    _, g = np.unique([q.cluster for q in qs], return_inverse=True)
    top, bottom = np.bincount(g, w * gap), np.bincount(g, w)
    pick = np.random.default_rng(seed).integers(0, len(top), (draws, len(top)))
    lo, hi = np.percentile(top[pick].sum(1) / bottom[pick].sum(1), [2.5, 97.5])
    return float(np.average(gap, weights=w)), float(lo), float(hi)


def calibration(qs: Sequence[Question], f: Forecasts) -> list[tuple[str, float, float, int]]:
    """For each level: what the forecasts said on average, what happened, and how many reached it."""
    qs = [q for q in qs if q.id in f]
    width = max(len(q.levels) for q in qs)
    out = []
    for k in range(width):
        s = [q for q in qs if len(q.levels) > k]
        w, y = [q.weight for q in s], [q.outcomes[k] for q in s]
        same = {q.labels[k] for q in s}
        out.append((same.pop() if len(same) == 1 else f"level {k + 1}", float(np.average([f[q.id][k] for q in s], weights=w)), float(np.average(y, weights=w)), sum(y)))
    return out


def report(qs: Sequence[Question], named: dict[str, Forecasts], against: str) -> str:
    w = np.array([q.weight for q in qs])
    lines = [f"{len(qs)} questions, {len({q.cluster for q in qs})} countries or reports. Log score: closer to 0 is better."]
    for name, f in named.items():
        gap = "" if name == against else "  {:+.4f} against {} ({:+.4f} to {:+.4f})".format(compare(qs, f, named[against])[0], against, *compare(qs, f, named[against])[1:])
        lines.append(f"{name:<12} {np.average(scores(qs, f), weights=w):.4f}  answered {len(f) / len(qs):.0%}{gap}")
        lines.append("    said / happened: " + ", ".join(f"{label} {p:.1%} / {y:.1%} (n={n})" for label, p, y, n in calibration(qs, f)))
    return "\n".join(lines)


def save(path: Path, f: Forecasts) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"id": k, "p": list(p)}) + "\n" for k, p in f.items()), encoding="utf-8")


def load(path: Path) -> Forecasts:
    return {d["id"]: tuple(d["p"]) for d in map(json.loads, path.read_text(encoding="utf-8").splitlines())}
