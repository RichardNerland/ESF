import asyncio
import json
from pathlib import Path

import pytest

from esf_forecaster import claude


def test_no_tools_and_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("CLAUDE_EFFORT", "low")
    assert not [k for k in claude.environment() if k.startswith(("ANTHROPIC", "CLAUDE"))]
    c = claude.command("claude-opus-5-6", "high")
    assert c[c.index("--tools") + 1] == ""


def test_a_reply_from_another_model_or_an_error_stops_the_run() -> None:
    good = {"is_error": False, "result": "ok", "modelUsage": {"claude-opus-5-6": {}}}
    assert claude.read_reply(json.dumps(good), "claude-opus-5-6")["result"] == "ok"
    for bad in ({**good, "is_error": True}, {**good, "modelUsage": {"claude-haiku-5-5": {}}}):
        with pytest.raises(AssertionError):
            claude.read_reply(json.dumps(bad), "claude-opus-5-6")


def test_saved_replies_are_reused_and_repeats_stay_separate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    class Fake:
        returncode = 0

        async def communicate(self, _: bytes) -> tuple[bytes, bytes]:
            nonlocal calls
            calls += 1
            return json.dumps({"is_error": False, "result": f"reply {calls}", "modelUsage": {"claude-opus-5-6": {}}}).encode(), b""

    async def start(*_: object, **__: object) -> Fake:
        return Fake()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)

    async def twice() -> list[str]:
        ask = claude.client("claude-opus-5-6", "high", tmp_path)
        return [await ask("q"), await ask("q")]

    assert asyncio.run(twice()) == asyncio.run(twice()) == ["reply 1", "reply 2"]
    assert calls == 2
