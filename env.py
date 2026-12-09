"""Find the bad deploy: one night of synthetic store logs, read only, in an offline sandbox.

The agent sees only /logs (read only) and a scratch dir. The answer key lives in this
process's memory and nowhere the sandbox can reach.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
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


# Opt in with BAD_DEPLOY_AGY_LOGIN=1 to run agy_agent.py (the Antigravity CLI) on its local login. Same
# idea as above: the sandbox gets the agy binary, a login file holding only a short lived access token,
# and a way out to AGY_HOSTS only. The CLI keeps its login in the desktop keyring, which the sandbox
# cannot reach, so the token is put in the file the CLI reads when it finds no keyring. The CLI's home
# is its own mount, not /scratch: the SDK copies changed /scratch files into the trace, and the CLI's
# home holds the token and a log that names the account.
AGY_LOGIN = os.environ.get("BAD_DEPLOY_AGY_LOGIN") == "1"
# Opt in: the path of another stored login to use instead of the keyring one, a file in the CLI's own
# login file format (the one it reads when it finds no keyring). Handled the same way: renewed in a
# throwaway copy, only the short lived access token goes into the sandbox, the stored file is not written.
AGY_LOGIN_FILE = os.environ.get("BAD_DEPLOY_AGY_LOGIN_FILE")
AGY_BIN = Path.home() / ".local/bin/agy"
AGY_HOME = BASE / "agy"
AGY_HOSTS = {"daily-cloudcode-pa.googleapis.com", "www.googleapis.com"}  # model calls; the sign in check
AGY_SETTINGS = {  # the CLI's own command sandbox off (this sandbox replaces it), no prompts, no web, no MCP
    "toolPermission": "always-proceed", "enableTerminalSandbox": False, "enableTelemetry": False,
    "permissions": {"deny": ["read_url(*)", "execute_url(*)", "download_url(*)", "mcp(*)"]},
}
AGY_HOOKS = {"no-web": {"PreToolUse": [{  # web search runs on the model provider's side, so deny it by tool name
    "matcher": "search_web|read_url_content|.*browser.*",
    "hooks": [{"command": """echo '{"decision": "deny", "reason": "no web access in this sandbox"}'"""}],
}]}}
_AGY_KEYRING = ("import secretstorage as s; c = s.dbus_init(); print(next(s.get_default_collection(c)"
                ".search_items({'service': 'gemini', 'username': 'antigravity'})).get_secret().decode())")


def _private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.touch(mode=0o600)
    path.write_text(text)


def _stage_agy_login() -> None:
    """Write a fresh access token (about an hour, no refresh token) and the CLI settings into AGY_HOME.

    The system python reads the CLI's own keyring entry (python3-secretstorage), or the login comes from
    the file named by BAD_DEPLOY_AGY_LOGIN_FILE. The CLI only renews a token that has expired, so the
    login is handed to the CLI once in a private throwaway home, marked expired, in a bwrap that cannot
    reach the keyring; it renews the token there and the stored login is left as it was. Only the renewed
    access token goes into the sandbox.
    """
    for p in AGY_HOME.iterdir():  # whatever the CLI left there on the previous task
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink()
    login = json.loads(Path(AGY_LOGIN_FILE).read_text() if AGY_LOGIN_FILE else subprocess.run(
        ["/usr/bin/python3", "-c", _AGY_KEYRING], capture_output=True, text=True, check=True).stdout)
    old = login["token"]["access_token"]
    home, name = BASE / "agy-renew", ".gemini/antigravity-cli/antigravity-oauth-token"
    try:
        _private(home / name, json.dumps({"token": {**login["token"], "expiry": "2000-01-01T00:00:00Z"},
                                          "auth_method": login["auth_method"]}))
        subprocess.run(["bwrap", "--unshare-all", "--share-net", "--die-with-parent", "--clearenv",
                        *(a for d in ("/usr", "/bin", "/lib", "/lib64", "/etc") for a in ("--ro-bind", d, d)),
                        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(home), "/home",
                        "--ro-bind", str(AGY_BIN.resolve()), "/agy", "--setenv", "HOME", "/home", "/agy", "models"],
                       capture_output=True, timeout=120)
        token = json.loads((home / name).read_text())["token"]
    finally:
        shutil.rmtree(home, ignore_errors=True)
    if token["access_token"] == old:
        raise RuntimeError("the Antigravity CLI did not renew its login; run `agy` once on the host and retry")
    keep = {k: token[k] for k in ("access_token", "token_type", "expiry")}
    _private(AGY_HOME / name, json.dumps({"token": keep, "auth_method": login["auth_method"]}))
    (AGY_HOME / ".gemini/antigravity-cli/settings.json").write_text(json.dumps(AGY_SETTINGS))
    _private(AGY_HOME / ".gemini/config/hooks.json", json.dumps(AGY_HOOKS))


@env.initialize
async def _initialize() -> None:
    BASE.mkdir(mode=0o700)
    SCRATCH.mkdir()
    (BASE / "empty").mkdir()
    LOGS_LINK.symlink_to(BASE / "empty")
    if CLAUDE_LOGIN:
        _stage_claude_login()
    if AGY_LOGIN:
        AGY_HOME.mkdir(mode=0o700)


workspace: Workspace = env.workspace(
    SCRATCH,
    guest_path="/scratch",
    network=False,
    allowed_hosts={"api.anthropic.com"} if CLAUDE_LOGIN else AGY_HOSTS if AGY_LOGIN else None,
    mounts=[
        Mount("ro", src=str(LOGS_LINK), dst="/logs"),
        *([Mount("ro", src=str(CLAUDE_BIN.resolve()), dst="/opt/claude/bin/claude"),
           Mount("rw", src=str(CLAUDE_CFG), dst="/opt/claude/config")] if CLAUDE_LOGIN else []),
        *([Mount("ro", src=str(AGY_BIN.resolve()), dst="/opt/agy/bin/agy"),
           Mount("rw", src=str(AGY_HOME), dst="/opt/agy/home")] if AGY_LOGIN else []),
    ],
    env={"HOME": "/scratch", **({"CLAUDE_CONFIG_DIR": "/opt/claude/config",
                                  "ENABLE_CLAUDEAI_MCP_SERVERS": "false"} if CLAUDE_LOGIN else {}),
         **({"HOME": "/opt/agy/home"} if AGY_LOGIN else {})},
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
    if AGY_LOGIN:
        await asyncio.to_thread(_stage_agy_login)
    try:
        answer = yield PROMPT.format(night=_night_words(key), prompt_time=key["prompt_time"])
        text = answer if isinstance(answer, str) else json.dumps(answer, default=str)
        result = grade_answer(text, key)
    finally:
        await workspace.discard_sandbox()
        _drop_night()
    yield await combine(*(SubScore(name=f, value=float(result["subscores"][f]), weight=w) for f, w in WEIGHTS.items()))
