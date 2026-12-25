"""One question format for every task: how likely is a number to reach each of several levels?

The model gives one probability per level. The reward is the average log score, which is best when the model says what it believes.
"""
from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from pathlib import Path

FLOOR = 0.001  # probabilities are held within 0.1% and 99.9%, so one miss cannot swamp a batch
INVALID = -2.0  # worse than any sensible forecast: always saying 50% scores -0.69
EXPORTS, COSTS, EU, FARM_PRICES = "exports", "costs", "eu_imports", "farm_prices"
HINTS = {"past_rate": "How often past cases of this kind reached each level", "trees": "A statistical model that sees only the numbers above, not what the product or place is"}


@dataclass(frozen=True)
class Question:
    id: str
    family: str
    group: str  # questions that share a base rate
    cluster: str  # questions that stand or fall together: a country, or a report
    prompt: str
    levels: tuple[float, ...]  # rising
    labels: tuple[str, ...]  # how each level is written in the prompt
    value: float | None = None  # None until it resolves
    weight: float = 1.0  # how many real cases this one stands for
    features: dict[str, float] = field(default_factory=dict)
    hints: dict[str, tuple[float, ...]] = field(default_factory=dict)  # the rivals' forecasts, shown to the model

    def __post_init__(self) -> None:
        assert self.levels and list(self.levels) == sorted(set(self.levels)), self.id
        assert len(self.labels) == len(self.levels), self.id
        assert set(self.hints) <= set(HINTS) and all(len(p) == len(self.levels) for p in self.hints.values()), self.id

    @property
    def outcomes(self) -> tuple[int, ...]:
        assert self.value is not None, f"{self.id} has not resolved"
        return tuple(int(self.value >= level) for level in self.levels)


def show_hints(q: Question) -> str:
    assert set(q.hints) == set(HINTS), f"{q.id} is missing the rivals' forecasts"
    lines = "\n".join(f"- {text}: " + ", ".join(f"{label}: {p:.1%}" for label, p in zip(q.labels, q.hints[who])) for who, text in HINTS.items())
    return f"\n\nTwo simple forecasts of the chance of reaching each level:\n{lines}\nStart from these, and move away only for a reason."


def render(q: Question, hints: bool = True) -> str:
    keys = "\n".join(f"- {label}" for label in q.labels)
    example = "{" + ", ".join(f"{json.dumps(label, ensure_ascii=False)}: <number>" for label in q.labels) + "}"
    return (f"{q.prompt}{show_hints(q) if hints else ''}\n\nGive the probability that the number is at or above each level:\n{keys}\n\n"
            f"Each probability is between 0 and 1, and none may be higher than the one before it. "
            f"End with one line of JSON in this form, with a plain number in place of each <number>:\n{example}")


def parse(text: str, q: Question) -> tuple[float, ...] | None:
    """Read the last line that holds anything. None if it breaks the format in any way."""
    lines = [line.strip() for line in text.splitlines() if line.strip().strip("`")]
    if not lines:
        return None
    try:
        raw = json.loads(lines[-1].strip("`"))
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict) or set(raw) != set(q.labels):
        return None
    try:
        p = [math.nan if isinstance(raw[label], bool) else float(raw[label]) for label in q.labels]  # "0.4" in quotes is still a clear answer
    except (TypeError, ValueError):
        return None
    if not all(0 <= x <= 1 for x in p):
        return None
    return tuple(p) if all(a >= b for a, b in pairwise(p)) else None


def clip(p: float) -> float:
    return min(max(p, FLOOR), 1 - FLOOR)


def log_score(p: Sequence[float], outcomes: Sequence[int]) -> float:
    assert len(p) == len(outcomes)
    return sum(math.log(clip(a) if y else 1 - clip(a)) for a, y in zip(p, outcomes)) / len(p)


def reward(p: Sequence[float] | None, q: Question) -> float:
    """Scores only what happened. The rivals' forecasts are in the prompt, so rewarding agreement with them would teach copying."""
    return INVALID if p is None else log_score(p, q.outcomes)


def save(path: Path, questions: Iterable[Question]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(asdict(q), ensure_ascii=False) + "\n" for q in questions), encoding="utf-8")


def load(path: Path) -> list[Question]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        d |= {"levels": tuple(d["levels"]), "labels": tuple(d["labels"]), "hints": {k: tuple(p) for k, p in d["hints"].items()}}
        out.append(Question(**d))
    assert len({q.id for q in out}) == len(out), f"repeated ids in {path}"
    return out


def sig(x: float, n: int = 2) -> float:
    return 0.0 if x == 0 else round(x, n - 1 - math.floor(math.log10(abs(x))))


def money(x: float, unit: str = "$") -> str:
    x = sig(x)
    for size, name in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(x) >= size:
            return f"{unit}{x / size:g}{name}"
    return f"{unit}{x:g}"
