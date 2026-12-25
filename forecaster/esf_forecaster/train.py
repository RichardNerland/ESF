"""Train an Inkling model on the questions.  uv run --extra train python -m esf_forecaster.train

Needs a Tinker login (`uv run tinker auth login`) or TINKER_API_KEY. The default model is the free, rate-limited Inkling 2 Mini. For the real run add model_name=thinkingmachines/Inkling-2-Small.
Batch, learning rate and rank follow Tinker's own forecasting recipe; group size and outcome_share are our guesses to tune on the check set.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

import chz
import tml_renderers
from tinker.auth import tinker_has_credentials
from tinker_cookbook import cli_utils
from tinker_cookbook.rl import train

from .env import ForecastDatasetBuilder
from .questions import COSTS, EU, EXPORTS

FREE_MINI = "thinkingmachines/Inkling-2-Mini:peft:65536:free"


@chz.chz
class Config:
    model_name: str = FREE_MINI
    data: str = "data"
    families: tuple[str, ...] = (EXPORTS, COSTS, EU)
    questions_each: int = 700
    check_each: int = 60
    batch: int = 16
    group_size: int = 16
    outcome_share: float = 0.5  # half the reward from what happened, half from the better rival's held-out forecast
    learning_rate: float = 1e-4
    lora_rank: int = 32
    max_tokens: int = 8_192
    max_steps: int | None = None
    seed: int = 0
    log_path: str | None = None
    behavior_if_log_dir_exists: cli_utils.LogdirBehavior = "ask"


def training_config(cfg: Config) -> train.Config:
    name = f"{cfg.model_name.split('/')[-1].replace(':', '-')}-{datetime.now():%Y%m%d-%H%M}"
    builder = ForecastDatasetBuilder(renderer=tml_renderers.get_default_renderer(cfg.model_name.split(":")[0]), data=cfg.data, families=cfg.families, questions_each=cfg.questions_each,
                                     check_each=cfg.check_each, batch=cfg.batch, group_size=cfg.group_size, outcome_share=cfg.outcome_share, seed=cfg.seed)
    return train.Config(model_name=cfg.model_name, recipe_name="esf_forecaster", dataset_builder=builder, log_path=cfg.log_path or f"runs/{name}", learning_rate=cfg.learning_rate,
                        lora_rank=cfg.lora_rank, max_tokens=cfg.max_tokens, loss_fn="stable_reinforce", eval_every=20, save_every=20, max_steps=cfg.max_steps)


async def main(cfg: Config) -> None:
    assert tinker_has_credentials(), "run `uv run tinker auth login` first, or set TINKER_API_KEY"
    config = training_config(cfg)
    cli_utils.check_log_dir(config.log_path, behavior_if_exists=cfg.behavior_if_log_dir_exists)
    await train.main(config)


if __name__ == "__main__":
    asyncio.run(main(chz.entrypoint(Config)))
