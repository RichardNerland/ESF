"""Paths, settings and secrets. Secrets come only from the environment (or a local .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SEEDS_DIR = REPO_ROOT / "seeds"
CONFIG_PATH = REPO_ROOT / "config" / "pipeline.yaml"


def _load_dotenv() -> None:
    """Minimal .env loader so `make` works without extra tooling. Never overrides real env."""
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if value and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Paths:
    data: Path

    @property
    def raw(self) -> Path:
        return self.data / "raw"

    @property
    def parquet(self) -> Path:
        return self.data / "parquet"

    @property
    def duckdb(self) -> Path:
        return self.data / "esf.duckdb"

    @property
    def outputs(self) -> Path:
        return self.data / "outputs"

    def ensure(self) -> Paths:
        for p in (self.raw, self.parquet, self.outputs):
            p.mkdir(parents=True, exist_ok=True)
        return self


@lru_cache
def paths() -> Paths:
    _load_dotenv()
    root = os.environ.get("ESF_DATA_DIR") or str(REPO_ROOT / "data")
    return Paths(Path(root).resolve()).ensure()


@lru_cache
def settings() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text())


def secret(name: str) -> str | None:
    _load_dotenv()
    value = os.environ.get(name, "").strip()
    return value or None
