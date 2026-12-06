import asyncio
import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ENV_SOURCE = ROOT / "env.py"
SEED, LEVEL = 1101, "easy"

os.environ.setdefault("HUD_TELEMETRY_ENABLED", "0")


@pytest.fixture(scope="session")
def key():
    """The answer key for (SEED, LEVEL), made the same way the env makes it."""
    from generate import generate_night
    with tempfile.TemporaryDirectory() as d:
        return generate_night(SEED, LEVEL, d)


@asynccontextmanager
async def served(row):
    from hud.clients import connect
    from hud.runtime import SubprocessRuntime
    async with SubprocessRuntime(ENV_SOURCE)(row) as runtime, connect(runtime) as client:
        yield client


def row():
    from env import find_bad_deploy
    return find_bad_deploy(seed=SEED, level=LEVEL)


def run(coro):
    return asyncio.run(coro)


def as_answer(d: dict) -> str:
    return json.dumps(d)
