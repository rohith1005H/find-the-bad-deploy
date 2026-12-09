"""Run a model through the Antigravity CLI (`agy`) on task nights, in the same sandbox as the claude_cli
runs, on the CLI's own local login, and record the rows.

  python agy_agent.py --task-ids easy-01,easy-02 --tries 2
  python agy_agent.py --task-ids hard-01,hard-02,hard-03,hard-04 --tries 4

It sets BAD_DEPLOY_AGY_LOGIN=1 for env.py, which mounts the `agy` binary into the sandbox, puts a fresh
short lived access token there (no refresh token) and lets the sandbox reach only the CLI's model host.
The CLI runs headless inside the sandbox (`agy --print ... --output-format stream-json`), so every tool
it calls runs there too; its event stream becomes the trace. Web and browser tools are denied by the
settings env.py stages. Needs `agy` signed in on the host and python3-secretstorage for the system
python (the CLI keeps its login in the desktop keyring). To run on another stored login instead (a second
account, say, when the first is out of quota), set BAD_DEPLOY_AGY_LOGIN_FILE to that login's file, in the
format the CLI writes when it has no keyring; the row's note then says so.

--model is the CLI's model id, which carries the thinking level (default gemini-4-hydrogen-high); the
row's model is the id without that suffix. Rows are labelled `antigravity_cli`. Limit: --timeout-seconds
(default 1200; a run that hits it is an error row, as in `bench.py run`). Already recorded (model, task,
try) are skipped, as in `bench.py run` (by model name, whatever the label).
"""

from __future__ import annotations

import os

os.environ["HUD_API_KEY"] = ""  # nothing may go through the HUD gateway; set before hud reads its settings

import argparse
import asyncio
import json
import re
import shlex
import shutil
import time

import bench
from grader import _last_json_object

from hud.agents.base import Agent
from hud.agents.cli import run_jsonl
from hud.agents.types import AgentConfig, AgentStep, ToolStep, Usage
from hud.eval.run import rollout
from hud.runtime import SubprocessRuntime
from hud.settings import settings
from hud.types import TextContent, ToolCall, ToolResult
from hud.utils.time import now_iso

AGY = "/opt/agy/bin/agy"  # where env.py mounts the binary
LABEL = "antigravity_cli"


class AgyEvents:
    """Turn the CLI's stream-json events (init, step_update, result) into HUD trace steps."""

    def __init__(self, run) -> None:
        self.run = run
        self.since = now_iso()  # start of the model call or tool call now in flight
        self.text: dict[int, str] = {}
        self.result: dict | None = None

    def consume(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        event = json.loads(line)
        now = now_iso()
        if event.get("event") == "result":
            self.result = event["result"]
            if isinstance(self.result.get("response"), str):
                self.run.trace.content = self.result["response"]
            for key in ("conversation_id", "status", "duration_seconds", "usage"):
                if self.result.get(key) is not None:
                    self.run.trace.extra[key] = self.result[key]
            return
        step = event.get("step_update")
        if not step:
            return
        kind, index = step.get("step_type"), step.get("step_index")
        if kind == "agent_response":
            self.text[index] = self.text.get(index, "") + (step.get("text_delta") or "")
        if step.get("state") != "DONE":
            if kind == "tool":
                self.since = now
            return
        if kind == "agent_response":
            u = step.get("usage") or {}
            cached = u.get("cache_read_tokens")
            content = self.text.pop(index, "")
            if content:
                self.run.trace.content = content
            self.run.record(AgentStep(
                content=content, done=False, started_at=self.since, ended_at=now,
                usage=Usage(prompt_tokens=(u.get("input_tokens") or 0) + (cached or 0),
                            completion_tokens=u.get("output_tokens"), cached_tokens=cached) if u else None))
        elif kind == "tool":
            info = step.get("tool_info") or {}
            call = ToolCall(id=f"step-{index}", name=step.get("tool_name") or info.get("name") or "tool",
                            arguments=info.get("parameters") or {})
            out = info.get("output")
            out = out if isinstance(out, str) else json.dumps(out)
            self.run.record(ToolStep(call=call, started_at=self.since, ended_at=now, result=ToolResult(
                call_id=call.id, content=[TextContent(type="text", text=out)], isError=bool(info.get("error")))))
        else:
            return  # user_input, checkpoint
        self.since = now

    def finish(self, returncode: int, stderr: str) -> None:
        """Raise unless the CLI ended with a SUCCESS result; the rollout records that as an error run."""
        r = self.result
        if r is None:
            raise RuntimeError(stderr.strip()[-500:] or f"agy exited with code {returncode} and no result event")
        if r.get("status") != "SUCCESS":
            raise RuntimeError(f"agy {r.get('status')}: {r.get('error') or r.get('response') or ''}"[:500])


class AgyAgent(Agent[AgentConfig]):
    """Runs `agy` headless over SSH inside the env workspace; the CLI calls its model itself."""

    async def __call__(self, run) -> None:
        ssh = await run.client.open("ssh")
        command = shlex.join([AGY, "--print", run.prompt_text, "--model", self.config.model,
                              "--output-format", "stream-json", "--dangerously-skip-permissions"])
        events = AgyEvents(run)
        returncode, stderr = await run_jsonl(ssh, command + " </dev/null", events.consume)
        events.finish(returncode, stderr)


async def one_run(task, model: str, timeout: int):
    agent = AgyAgent(AgentConfig(model=model, model_name="Antigravity CLI", timeout_seconds=timeout))
    return await rollout(task, agent, runtime=SubprocessRuntime(bench.ROOT / "env.py"), rollout_timeout=timeout + 300)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="gemini-4-hydrogen-high", help="the CLI's model id (see `agy models`)")
    ap.add_argument("--task-ids", required=True)
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--timeout-seconds", type=int, default=1200)
    ap.add_argument("--results-dir", default="results")
    a = ap.parse_args()
    os.environ["BAD_DEPLOY_AGY_LOGIN"] = "1"  # read by env.py, which the runtime starts as a child process
    import tasks
    res = bench.ROOT / a.results_dir
    (res / "traces").mkdir(parents=True, exist_ok=True)
    label, _, level = a.model.rpartition("-")  # gemini-4-hydrogen-high -> gemini-4-hydrogen, high
    if level not in ("low", "medium", "high", "xhigh"):
        label, level = a.model, "default"
    login = "a second stored login" if os.environ.get("BAD_DEPLOY_AGY_LOGIN_FILE") else "its local login"
    by_slug = {t.slug: t for t in tasks.tasks}
    for _, tid, missing in bench.plan([label], a.task_ids.split(","), a.tries, bench.load_runs(res)):
        for n in missing:
            t0 = time.time()
            trace = asyncio.run(one_run(by_slug[tid], a.model, a.timeout_seconds))
            src = settings.trace_dir / f"{trace.trace_id}.jsonl"
            info = bench.read_trace(src) if src.exists() else {}
            if src.exists():
                shutil.copy(src, res / "traces" / src.name)
            stop = trace.stop_reason
            error = f"time limit {a.timeout_seconds} s reached" if stop == "timeout" else bench.scrub(trace.error)
            answer = info.get("answer")
            answer = answer if isinstance(answer, str) or answer is None else json.dumps(answer)
            row = {"model": label, "task_id": tid, "level": bench.level_of(tid), "try": n,
                   "reward": trace.reward if trace.reward is not None else info.get("reward"),
                   "subscores": info.get("subscores"), "answer": answer,
                   "parsed": _last_json_object(answer) if answer else None,
                   "is_error": bool(trace.is_error), "error": error if trace.is_error else None,
                   "steps": info.get("steps"), "tokens": info.get("tokens"), "cost_usd": None,
                   "seconds": info.get("seconds") or round(time.time() - t0, 1),
                   "trace_id": trace.trace_id, "job_id": None, "agent": LABEL,
                   "note": f"Antigravity CLI in the sandbox on {login}, model id {a.model} (thinking "
                           f"level {level}), web and browser tools denied, limit {a.timeout_seconds} s, stop: {stop}"}
            with open(res / "runs.jsonl", "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            print(f"{label} {tid} try {n}: reward {row['reward']} {row['subscores']} steps {row['steps']} "
                  f"{row['seconds']}s stop {stop}" + (f" ERROR {row['error']}" if row["is_error"] else ""), flush=True)
            if row["is_error"] and stop != "timeout" and re.search(r"quota|limit|exhaust|\b429\b|sign in|authenticat", row["error"] or "", re.I):
                print("STOP: this looks like a usage limit or a login problem; fix it and rerun the same command.")
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
