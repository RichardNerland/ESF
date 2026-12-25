"""Ask any Tinker model, trained or not, or Claude, a whole question set and score it.

uv run --extra train python -m esf_forecaster.sample --set eu_imports_test [--checkpoint tinker://...] [--limit 200] [--runs 3]
uv run --extra train python -m esf_forecaster.sample --set exports_test_2003_20y --recognise   # can it name the hidden country?
uv run python -m esf_forecaster.sample --set eu_imports_test --model claude-opus-5-6 --effort high
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import re
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

import numpy as np

from . import claude, score
from .questions import EXPORTS, Question, load, parse, render
from .rivals import Forecasts

Ask = Callable[[str], Awaitable[str]]
NAME_IT = "\n\nIgnore the forecast. Which country is this? Reply with only its three-letter ISO code, your best guess."


def client(model: str, checkpoint: str | None, max_tokens: int, effort: float) -> Ask:
    import tinker
    from tinker.auth import tinker_has_credentials
    from tinker_cookbook.completers import TinkerMessageCompleter
    from tinker_cookbook.messages import get_text_content

    from .env import renderer_for

    assert tinker_has_credentials(), "run `uv run tinker auth login` first, or set TINKER_API_KEY"
    sampler = tinker.ServiceClient().create_sampling_client(base_model=model, model_path=checkpoint).result()
    complete = TinkerMessageCompleter(sampler, renderer_for(model, effort), max_tokens)

    async def ask(prompt: str) -> str:
        return get_text_content(await complete([{"role": "user", "content": prompt}]))

    return ask


async def replies(ask: Ask, prompts: Sequence[str], at_once: int = 32) -> list[str]:
    gate = asyncio.Semaphore(at_once)

    async def one(p: str) -> str:
        async with gate:
            return await ask(p)

    return list(await asyncio.gather(*(one(p) for p in prompts)))


async def forecast(ask: Ask, qs: Sequence[Question], runs: int, hints: bool = True, at_once: int = 32) -> Forecasts:
    """Average the valid replies. A question with none is left out, and scores as invalid."""
    texts = await replies(ask, [render(q, hints) for q in qs for _ in range(runs)], at_once)
    out: Forecasts = {}
    for i, q in enumerate(qs):
        good = [p for t in texts[i * runs:(i + 1) * runs] if (p := parse(t, q)) is not None]
        if good:
            out[q.id] = tuple(float(a) for a in np.mean(good, axis=0))
    return out


async def recognise(ask: Ask, qs: Sequence[Question]) -> dict[str, bool]:
    """Which hidden countries the model can name. If it names many, a good history score may be memory."""
    assert all(q.family == EXPORTS for q in qs)
    texts = await replies(ask, [q.prompt + NAME_IT for q in qs])
    return {q.id: re.findall(r"\b[A-Z]{3}\b", t)[-1:] == [q.cluster] for q, t in zip(qs, texts)}


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--set", required=True)
    a.add_argument("--data", type=Path, default=Path("data"))
    a.add_argument("--model", default="thinkingmachines/Inkling-2-Mini:peft:65536:free")
    a.add_argument("--checkpoint")
    a.add_argument("--name", default="model")
    a.add_argument("--limit", type=int)
    a.add_argument("--runs", type=int, default=1)
    a.add_argument("--max-tokens", type=int, default=8_192)
    a.add_argument("--effort", default="0.2", help="a number for Inkling; low, medium, high or more for Claude")
    a.add_argument("--at-once", type=int, default=32)
    a.add_argument("--no-hints", action="store_true", help="leave the rivals' forecasts out of the question")
    a.add_argument("--recognise", action="store_true")
    args = a.parse_args()
    qs = load(args.data / f"{args.set}.jsonl")
    if args.limit and args.limit < len(qs):
        qs = [qs[i] for i in sorted(np.random.default_rng(0).choice(len(qs), args.limit, replace=False))]
    folder = args.data / "forecasts"
    if args.model.startswith("claude-"):
        ask = claude.client(args.model, args.effort, args.data / "replies")
    else:
        ask = client(args.model, args.checkpoint, args.max_tokens, float(args.effort))
    if args.recognise:
        named = asyncio.run(recognise(ask, qs))
        with open(folder / f"{args.set}.{args.name}.recognised.csv", "w", newline="") as fh:
            csv.writer(fh).writerows([("id", "named"), *named.items()])
        print(f"named {sum(named.values())} of {len(named)} hidden countries")
        return
    f = asyncio.run(forecast(ask, qs, args.runs, not args.no_hints, args.at_once))
    score.save(folder / f"{args.set}.{args.name}.jsonl", f)
    if qs[0].value is None:
        print(f"saved {len(f)} forecasts; nothing to score until the numbers come out")
        return
    ids = {q.id for q in qs}
    rivals = {who: {k: p for k, p in score.load(folder / f"{args.set}.{who}.jsonl").items() if k in ids} for who in ("past_rate", "trees")}
    for who, theirs in rivals.items():
        print(score.report(qs, {who: theirs, args.name: f}, who) + "\n")


if __name__ == "__main__":
    main()
