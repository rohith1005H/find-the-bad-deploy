"""Find the bad deploy: one night of synthetic store logs, read only, in an offline sandbox.

The agent sees only /logs (read only) and a scratch dir. The answer key lives in this
process's memory and nowhere the sandbox can reach.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

from hud import Environment
from hud.environment import Workspace
from hud.environment.workspace import Mount
from hud.graders import SubScore, combine

from generate import generate_night
from grader import WEIGHTS, grade_answer

PROMPT = """hey, need a hand. support says a bunch of customers couldn't check out {night}, {prompt_time} UTC. all the service logs from that night are in /logs (one folder per service, one file per host, older files are rotated).

can you work out which release broke it? i need:
* the service and the exact version that broke checkout
* the minute (UTC) customers first started getting failures from it
* how many checkouts failed because of it. if a checkout went through on a retry it doesn't count, and declined cards are the customer's problem, not ours.

reply with just this json so i can paste it into the incident doc:
{{"service": "", "version": "", "start": "HH:MM", "failed_requests": 0}}"""


def _night_words(key: dict) -> str:
    """'on the night of 12 nov' from the UTC date of the first failure (culprit.t0), else window.start."""
    iso = (key.get("culprit") or {}).get("t0") or (key.get("window") or {}).get("start")
    if not iso:
        return "last night"
    d = date.fromisoformat(str(iso)[:10])
    return f"on the night of {d.day} {d.strftime('%b').lower()}"

# Outside the project folder; created when the env serves, removed when it stops. Each
# task's night goes in a fresh mkdtemp under it, and LOGS_LINK points /logs at it.
BASE = Path(tempfile.gettempdir()) / f"hud-bad-deploy-{os.getpid()}"
SCRATCH = BASE / "scratch"
LOGS_LINK = BASE / "logs"

env = Environment(name="bad-deploy")

# Opt in with BAD_DEPLOY_CLAUDE_LOGIN=1 to run `hud eval ... claude_cli` on the local
# Claude Code login. The SDK runs the CLI (and so every tool it calls) inside this sandbox,
# so the sandbox gets the claude binary, a copy of the login holding only the short lived
# access token (no refresh token, so the host login is never rotated), and a way out to
# api.anthropic.com only. The agent can read that token; it can only reach Anthropic with it.
CLAUDE_LOGIN = os.environ.get("BAD_DEPLOY_CLAUDE_LOGIN") == "1"
CLAUDE_BIN = Path.home() / ".local/bin/claude"
CLAUDE_CFG = BASE / "claude"


def _stage_claude_login() -> None:
    oauth = json.loads((Path.home() / ".claude/.credentials.json").read_text())["claudeAiOauth"]
    keep = ("accessToken", "expiresAt", "scopes", "subscriptionType", "rateLimitTier")
    CLAUDE_CFG.mkdir(mode=0o700)
    creds = CLAUDE_CFG / ".credentials.json"
    creds.write_text(json.dumps({"claudeAiOauth": {k: oauth[k] for k in keep if k in oauth}}))
    creds.chmod(0o600)


@env.initialize
async def _initialize() -> None:
    BASE.mkdir(mode=0o700)
    SCRATCH.mkdir()
    (BASE / "empty").mkdir()
    LOGS_LINK.symlink_to(BASE / "empty")
    if CLAUDE_LOGIN:
        _stage_claude_login()


workspace: Workspace = env.workspace(
    SCRATCH,
    guest_path="/scratch",
    network=False,
    allowed_hosts={"api.anthropic.com"} if CLAUDE_LOGIN else None,
    mounts=[
        Mount("ro", src=str(LOGS_LINK), dst="/logs"),
        *([Mount("ro", src=str(CLAUDE_BIN.resolve()), dst="/opt/claude/bin/claude"),
           Mount("rw", src=str(CLAUDE_CFG), dst="/opt/claude/config")] if CLAUDE_LOGIN else []),
    ],
    env={"HOME": "/scratch", **({"CLAUDE_CONFIG_DIR": "/opt/claude/config",
                                  "ENABLE_CLAUDEAI_MCP_SERVERS": "false"} if CLAUDE_LOGIN else {})},
    shell_uid=1000,  # only acts when the env runs as root (docker); a no-op on a dev box
    require_isolation=True,
)

# The SDK starts agent sessions from this process's environment (minus HUD_*), which on a
# dev box carries tokens, usernames and home paths. Give the sandbox a fixed one instead.
# ponytail: overrides a private Workspace method (hud 0.6.24); recheck on SDK upgrade.
_SANDBOX_ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm"}


def _clean_command_env(env=None, *, inherit_workspace_env=True):
    return {**_SANDBOX_ENV, **(workspace.env if inherit_workspace_env else {}), **(env or {})}


workspace._command_env = _clean_command_env

_night: Path | None = None


def _drop_night() -> None:
    global _night
    if _night is not None:
        shutil.rmtree(_night, ignore_errors=True)
        _night = None
    LOGS_LINK.unlink(missing_ok=True)
    LOGS_LINK.symlink_to(BASE / "empty")
    for p in SCRATCH.iterdir():
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink()
    if CLAUDE_LOGIN:  # sessions are `bash -l`, whose /etc/profile resets PATH; this puts claude back
        (SCRATCH / ".profile").write_text('PATH="/opt/claude/bin:$PATH"\n')


@env.task_teardown
async def _teardown() -> None:
    _drop_night()


@env.shutdown
async def _shutdown() -> None:
    shutil.rmtree(BASE, ignore_errors=True)


@env.template(id="find-bad-deploy", description="Find the deploy that broke checkout from one night of logs.")
async def find_bad_deploy(seed: int, level: str = "easy"):
    global _night
    if level not in ("easy", "medium", "hard", "expert"):
        raise ValueError("level must be easy, medium, hard or expert")
    await workspace.discard_sandbox()  # a sandbox from a previous task may hold the old mount
    _drop_night()
    _night = Path(tempfile.mkdtemp(prefix="night-", dir=BASE))
    key = await asyncio.to_thread(generate_night, seed, level, _night)
    LOGS_LINK.unlink()
    LOGS_LINK.symlink_to(_night / "logs")
    try:
        answer = yield PROMPT.format(night=_night_words(key), prompt_time=key["prompt_time"])
        text = answer if isinstance(answer, str) else json.dumps(answer, default=str)
        result = grade_answer(text, key)
    finally:
        await workspace.discard_sandbox()
        _drop_night()
    yield await combine(*(SubScore(name=f, value=float(result["subscores"][f]), weight=w) for f, w in WEIGHTS.items()))
