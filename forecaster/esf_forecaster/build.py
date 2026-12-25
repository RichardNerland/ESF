"""Build every question set and the rivals' forecasts.  uv run python -m esf_forecaster.build --parquet ../../ESF/data/parquet"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import costs, eu, exports, questions, rivals, score

FAMILIES = (questions.EXPORTS, questions.COSTS, questions.EU)


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--parquet", type=Path, required=True, help="data/parquet of an ESF checkout after `make etl-macro` and the history steps")
    a.add_argument("--out", type=Path, default=Path("data"))
    a.add_argument("--families", nargs="+", choices=FAMILIES, default=list(FAMILIES))
    a.add_argument("--exports-train", type=int, default=12_000)
    a.add_argument("--exports-test", type=int, default=2_000)
    args = a.parse_args()
    make = {questions.EXPORTS: lambda: exports.build(args.parquet, args.exports_train, args.exports_test), questions.COSTS: lambda: costs.build(args.parquet),
            questions.EU: lambda: eu.build(args.parquet, args.out / "eurostat")}
    for family in args.families:
        sets = make[family]()
        train = sets[f"{family}_train"]
        options = {f.__name__: rivals.held_out(f, train) for f in (rivals.base_rate, rivals.trees)}
        grade = {k: float(np.average(score.scores(train, f), weights=[q.weight for q in train])) for k, f in options.items()}
        best = max(grade, key=lambda k: grade[k])
        ref = options[best]
        questions.save(args.out / f"{family}_train.jsonl", [replace(q, reference=ref[q.id]) for q in train])
        print(f"{family}_train: {len(train)}. Held-out log scores {({k: round(v, 4) for k, v in grade.items()})}; reference: {best}")
        for name, qs in sets.items():
            if name.endswith("_train"):
                continue
            questions.save(args.out / f"{name}.jsonl", qs)
            named = {"base_rate": rivals.base_rate(train, qs), "trees": rivals.trees(train, qs)}
            for who, f in named.items():
                score.save(args.out / "forecasts" / f"{name}.{who}.jsonl", f)
            print(f"\n{name}\n" + (score.report(qs, named, "base_rate") if qs[0].value is not None else f"{len(qs)} open questions"))


if __name__ == "__main__":
    main()
