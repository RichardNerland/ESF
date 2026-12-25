"""Runs the real Tinker cookbook code with a pretend model. No key, no network, no cost."""
import json

import pytest

pytest.importorskip("tinker_cookbook")

from esf_forecaster import env, sample, train
from esf_forecaster.questions import INVALID, Question, log_score, save


def ask(i: int, family: str = "exports") -> Question:
    return Question(id=f"{family}{i}", family=family, group="g", cluster="KA" + "ABCDEFGHIJ"[i % 10], prompt="How big?", levels=(1.0, 5.0), labels=("$1", "$5"), value=3.0, hints={"past_rate": (0.6, 0.4), "trees": (0.7, 0.3)})


GOOD = json.dumps({"$1": 0.8, "$5": 0.2})


async def test_a_reply_is_scored():
    r = await env.ForecastEnv(ask(0), True).step({"role": "assistant", "content": f"Small.\n{GOOD}"})
    assert r.episode_done and r.reward == pytest.approx(log_score((0.8, 0.2), (1, 0))) and r.metrics["valid"] == 1
    assert (await env.ForecastEnv(ask(0), True).step({"role": "assistant", "content": "no idea"})).reward == INVALID


async def test_check_set_shares_no_country_with_training(tmp_path):
    for f in ("exports", "costs"):
        save(tmp_path / f"{f}_train.jsonl", [ask(i, f) for i in range(100)])
    train_qs, check = env.training_mix(tmp_path, ("exports", "costs"), 30, 10, 0)
    assert len(train_qs) == 60 and len(check) == 20
    for f in ("exports", "costs"):
        assert not {q.cluster for q in train_qs if q.family == f} & {q.cluster for q in check if q.family == f}


async def test_builder_renders_for_inkling(tmp_path):
    save(tmp_path / "exports_train.jsonl", [ask(i) for i in range(50)])
    cfg = train.training_config(train.Config(data=str(tmp_path), families=("exports",), questions_each=20, check_each=5, batch=8, group_size=2, log_path=str(tmp_path / "run")))
    data, check = await cfg.dataset_builder()
    assert len(data) == 3 and len(check) == 1
    envs = await data.get_batch(0)[0].make_envs()
    start, stop = await envs[0].initial_observation()
    assert len(envs) == 2 and start.length > 20 and stop


async def test_forecast_averages_valid_replies():
    said = iter([GOOD, "nonsense", json.dumps({"$1": 0.6, "$5": 0.0}), "x", "y", "z"])

    async def model(_: str) -> str:
        return next(said)

    out = await sample.forecast(model, [ask(0), ask(1)], runs=3)
    assert out == {"exports0": pytest.approx((0.7, 0.1))}


async def test_recognition_check():
    async def model(_: str) -> str:
        return "I think KAB"

    assert await sample.recognise(model, [ask(0), ask(1)]) == {"exports0": False, "exports1": True}
