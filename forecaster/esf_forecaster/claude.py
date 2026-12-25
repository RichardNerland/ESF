"""Ask Claude through the Claude Code command line, which uses your subscription. One question a call, with no tools, files or memory."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path

SYSTEM = "You are a careful forecaster. Answer from the question and what you know. Think it through, then end with the line of JSON it asks for."


def command(model: str, effort: str) -> list[str]:
    return ["claude", "-p", "--model", model, "--effort", effort, "--tools", "", "--safe-mode", "--strict-mcp-config",
            "--no-session-persistence", "--system-prompt", SYSTEM, "--output-format", "json"]


def environment() -> dict[str, str]:
    """Drops this session's own settings, and any API key, which would be billed instead of the subscription."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}


def read_reply(out: str, model: str) -> dict:
    d = json.loads(out)
    assert not d["is_error"], d.get("result")
    assert any(m.startswith(model) for m in d["modelUsage"]), f"answered by {list(d['modelUsage'])}, not {model}"
    return d


def client(model: str, effort: str, saved: Path) -> Callable[[str], Awaitable[str]]:
    """Every reply is saved in its own file, so a run that stops at a usage limit picks up where it left off."""
    empty = tempfile.mkdtemp(prefix="forecast-")
    saved.mkdir(parents=True, exist_ok=True)
    asked: dict[str, int] = {}

    async def ask(prompt: str) -> str:
        key = hashlib.sha256(f"{model}\n{effort}\n{SYSTEM}\n{prompt}".encode()).hexdigest()[:20]
        asked[key] = asked.get(key, 0) + 1
        file = saved / f"{key}.{asked[key]}.json"
        if file.exists():
            return json.loads(file.read_text(encoding="utf-8"))["result"]
        p = await asyncio.create_subprocess_exec(*command(model, effort), cwd=empty, env=environment(), stdin=asyncio.subprocess.PIPE,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await p.communicate(prompt.encode())
        assert p.returncode == 0, (err or out).decode()[-500:]
        d = read_reply(out.decode(), model)
        file.write_text(json.dumps(d), encoding="utf-8")
        return d["result"]

    return ask
