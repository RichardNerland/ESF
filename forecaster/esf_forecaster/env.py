"""The questions as a Tinker training environment: one prompt, one reply, one score."""
from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import chz
from tinker_cookbook.messages import Message, get_text_content
from tinker_cookbook.rl.message_env import EnvFromMessageEnv, MessageEnv, MessageStepResult
from tinker_cookbook.rl.types import Env, EnvGroupBuilder, RLDataset, RLDatasetBuilder
from tml_renderers.renderer import Renderer
from tml_renderers.renderers import Inkling2

from .questions import INVALID, Question, load, parse, render, reward


def renderer_for(model: str, effort: float) -> Renderer:
    """Effort runs from 0 to 1. At the default of 0.9, Mini often runs out of room before it answers."""
    assert "Inkling-2" in model, f"only set up for Inkling 2, not {model}"
    return Inkling2(effort=effort)


class ForecastEnv(MessageEnv):
    def __init__(self, q: Question, outcome_share: float):
        self.q, self.outcome_share = q, outcome_share

    async def initial_observation(self) -> list[Message]:
        return [{"role": "user", "content": render(self.q)}]

    async def step(self, message: Message) -> MessageStepResult:
        p = parse(get_text_content(message), self.q)
        metrics = {"valid": float(p is not None), "log_score": reward(p, self.q)}
        return MessageStepResult(reward=reward(p, self.q, self.outcome_share), episode_done=True, next_messages=[], metrics=metrics, logs={"question_id": self.q.id, "forecast": str(p)})


@dataclass(frozen=True)
class ForecastGroup(EnvGroupBuilder):
    q: Question
    renderer: Renderer
    size: int
    outcome_share: float

    async def make_envs(self) -> Sequence[Env]:
        return [EnvFromMessageEnv(renderer=self.renderer, message_env=ForecastEnv(self.q, self.outcome_share), failed_parse_reward=INVALID, context_overflow_reward=INVALID) for _ in range(self.size)]

    def logging_tags(self) -> list[str]:
        return [self.q.family]


class ForecastDataset(RLDataset):
    def __init__(self, qs: Sequence[Question], batch: int, size: int, renderer: Renderer, outcome_share: float):
        self.qs, self.batch, self.size, self.renderer, self.outcome_share = tuple(qs), batch, size, renderer, outcome_share

    def __len__(self) -> int:
        return math.ceil(len(self.qs) / self.batch)

    def get_batch(self, index: int) -> Sequence[EnvGroupBuilder]:
        assert 0 <= index < len(self), index
        return [ForecastGroup(q, self.renderer, self.size, self.outcome_share) for q in self.qs[index * self.batch:(index + 1) * self.batch]]


def training_mix(data: Path, families: Sequence[str], each: int, held_out: int, seed: int) -> tuple[list[Question], list[Question]]:
    """The same number of questions from each family, shuffled. The check set holds whole countries or reports kept out of training.

    Only *_train files are read. Test files are for sample.py, once, after the settings are fixed.
    """
    rng = random.Random(seed)
    train, check = [], []
    for family in families:
        qs = load(data / f"{family}_train.jsonl")
        clusters = sorted({q.cluster for q in qs})
        kept_out = set(rng.sample(clusters, max(1, len(clusters) // 5)))
        a, b = [q for q in qs if q.cluster not in kept_out], [q for q in qs if q.cluster in kept_out]
        train += rng.sample(a, min(each, len(a)))
        check += rng.sample(b, min(held_out, len(b)))
    rng.shuffle(train)
    return train, check


@chz.chz
class ForecastDatasetBuilder(RLDatasetBuilder):
    renderer: Renderer
    data: str
    families: tuple[str, ...]
    questions_each: int
    check_each: int
    batch: int
    group_size: int
    outcome_share: float
    seed: int = 0

    def get_renderer(self) -> Renderer | None:
        return self.renderer

    async def __call__(self) -> tuple[ForecastDataset, ForecastDataset]:
        train, check = training_mix(Path(self.data).expanduser(), self.families, self.questions_each, self.check_each, self.seed)
        return (ForecastDataset(train, self.batch, self.group_size, self.renderer, self.outcome_share),
                ForecastDataset(check, self.batch, 2, self.renderer, 1.0))
