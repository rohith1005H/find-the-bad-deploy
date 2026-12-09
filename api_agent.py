"""Run a model behind an OpenAI compatible API on task nights, in the same sandbox as the claude_cli runs,
and record the rows.

  python api_agent.py --model qwen3.5:4b-ctx16k --task-ids easy-01,easy-02 --tries 2 --ctx 16384
  OPENAI_API_KEY="$(cat keyfile)" python api_agent.py --base-url https://integrate.api.nvidia.com/v1 \
      --agent-label openai_compatible --model nvidia/nemotron-3.5-lightning-30b-a3b --task-ids hard-01 \
      --tries 1 --tool-chars 30000 --max-steps 80

The agent is the SDK's own OpenAIChatAgent (openai_compatible), cut down to the one `bash` tool, which
runs in the env's sandboxed workspace (the shell claude_cli uses). Each tool result is cut to --tool-chars
characters before the model sees it, so a stray `cat` of a log does not flood a small context; the trace
keeps the full output. Limits: --max-steps (default 40), --timeout-seconds (default 1200; a run that
hits it is an error row, as in `bench.py run`). HTTP 429 and 5xx are retried
by the client with backoff. The key comes only from OPENAI_API_KEY in the environment; without it the
client sends a dummy key (ollama needs none).

Default --base-url is ollama's OpenAI endpoint, which ignores num_ctx, so --model should be a variant
made with a Modelfile:
  FROM qwen3.5:4b
  PARAMETER num_ctx 16384
--ctx only goes into the row's note. Rows are labelled with --agent-label (default `ollama_local`); the
model is recorded without the `-ctxNNk` suffix. Already recorded (model, task, try) are skipped, as in
`bench.py run` (by model name, whatever the label).
"""

from __future__ import annotations

import os

os.environ["HUD_API_KEY"] = ""  # nothing may go through the HUD gateway; set before hud reads its settings

import argparse
import asyncio
import json
import re
import shutil
import time

import bench
from grader import _last_json_object
from openai import AsyncOpenAI

from hud.agents.openai_compatible.agent import OpenAIChatAgent
from hud.agents.openai_compatible.tools.filesystem import BashTool
from hud.agents.types import OpenAIChatConfig
from hud.eval.run import rollout
from hud.runtime import SubprocessRuntime
from hud.settings import settings
from hud.types import TextContent, ToolResult

OLLAMA = "http://localhost:11434/v1"
TOOL_CHARS = 4000  # set from --tool-chars


class LocalAgent(OpenAIChatAgent):
    tool_catalog = (BashTool,)

    def _format_result(self, call, result, state):
        cut = []
        for c in result.content:
            if isinstance(c, TextContent) and len(c.text) > TOOL_CHARS:
                c = TextContent(type="text", text=c.text[:TOOL_CHARS]
                                + f"\n[output truncated: {len(c.text) - TOOL_CHARS} more characters not shown]")
            cut.append(c)
        return super()._format_result(call, ToolResult(content=cut, isError=result.isError), state)


async def one_run(task, model: str, base_url: str, max_steps: int, timeout: int):
    # api_key None: the client reads OPENAI_API_KEY itself, so the key never sits in our config
    client = AsyncOpenAI(base_url=base_url, api_key=None if os.environ.get("OPENAI_API_KEY") else "ollama",
                         max_retries=8, timeout=300)  # ponytail: SDK backoff caps at 8s; free tier 429s need it
    agent = LocalAgent(OpenAIChatConfig(model=model, model_client=client,
                                        max_steps=max_steps, timeout_seconds=timeout, tool_timeout_seconds=120))
    try:
        return await rollout(task, agent, runtime=SubprocessRuntime(bench.ROOT / "env.py"), rollout_timeout=timeout + 300)
    finally:
        await client.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="model id (ollama: the -ctxNNk variant)")
    ap.add_argument("--task-ids", required=True)
    ap.add_argument("--tries", type=int, default=2)
    ap.add_argument("--ctx", type=int, help="ollama: num_ctx baked into --model, for the note")
    ap.add_argument("--base-url", default=OLLAMA)
    ap.add_argument("--agent-label", default="ollama_local")
    ap.add_argument("--tool-chars", type=int, default=4000, help="tool output cap the model sees")
    ap.add_argument("--max-steps", type=int, default=40)
    ap.add_argument("--timeout-seconds", type=int, default=1200)
    ap.add_argument("--results-dir", default="results")
    a = ap.parse_args()
    global TOOL_CHARS
    TOOL_CHARS = a.tool_chars
    if a.base_url == OLLAMA and not a.ctx:
        ap.error("--ctx is required for ollama")
    where = f"ollama {a.model}, num_ctx {a.ctx}" if a.base_url == OLLAMA else \
        f"{a.model} via a hosted OpenAI compatible API, provider default reasoning settings"
    import tasks
    res = bench.ROOT / a.results_dir
    (res / "traces").mkdir(parents=True, exist_ok=True)
    label = re.sub(r"-ctx\d+k$", "", a.model)
    by_slug = {t.slug: t for t in tasks.tasks}
    for _, tid, missing in bench.plan([label], a.task_ids.split(","), a.tries, bench.load_runs(res)):
        for n in missing:
            t0 = time.time()
            trace = asyncio.run(one_run(by_slug[tid], a.model, a.base_url, a.max_steps, a.timeout_seconds))
            src = settings.trace_dir / f"{trace.trace_id}.jsonl"
            info = bench.read_trace(src) if src.exists() else {}
            if src.exists():
                shutil.copy(src, res / "traces" / src.name)
            stop = trace.stop_reason
            # out of steps is a result (reward 0); out of time is an error run, as `bench.py run` records a
            # claude_cli timeout (the SDK marks it status error), so a slow endpoint does not count as a 0
            is_error = trace.is_error and stop != "max_steps"
            error = f"time limit {a.timeout_seconds} s reached" if stop == "timeout" else bench.scrub(trace.error)
            answer = info.get("answer")
            answer = answer if isinstance(answer, str) or answer is None else json.dumps(answer)
            row = {"model": label, "task_id": tid, "level": bench.level_of(tid), "try": n,
                   "reward": trace.reward if trace.reward is not None else info.get("reward"),
                   "subscores": info.get("subscores"), "answer": answer,
                   "parsed": _last_json_object(answer) if answer else None,
                   "is_error": is_error, "error": error if is_error else None,
                   "steps": info.get("steps"), "tokens": info.get("tokens"), "cost_usd": None,
                   "seconds": info.get("seconds") or round(time.time() - t0, 1),
                   "trace_id": trace.trace_id, "job_id": None, "agent": a.agent_label,
                   "note": f"{where}, bash tool only, tool output cut at {TOOL_CHARS} "
                           f"chars, limits {a.max_steps} steps / {a.timeout_seconds} s, stop: {stop}"}
            with open(res / "runs.jsonl", "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            print(f"{label} {tid} try {n}: reward {row['reward']} {row['subscores']} steps {row['steps']} "
                  f"{row['seconds']}s stop {stop}" + (f" ERROR {row['error']}" if is_error else ""), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
