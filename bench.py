"""Benchmark runner and report for "find the bad deploy". Standard library only.

  python bench.py keys [--force]
  python bench.py run --models a,b --tries 3 [--task-ids easy-01,...] [--agent claude_cli|gateway]
                      [--timeout-seconds 1200] [--max-steps 60] [--max-concurrent 2] [--max-runs 50]
                      [--hud-bin PATH] [--dry-run]
  python bench.py report
  python bench.py external-prepare --task-id hard-01 --dir /tmp/somewhere
  python bench.py external-record --task-id hard-01 --model M --answer '<text or - for stdin>'
                      [--seconds N] [--steps N] [--note "..."]

Every subcommand takes --results-dir (default `results`, relative to this folder), e.g.
`report --results-dir results/v1` for the version 1 rows and keys.

Run it with the HUD venv python (it imports tasks.py for the task list; `hud` is taken from
next to that python unless --hud-bin says otherwise).

--agent claude_cli (default) runs `hud eval ... claude_cli` on the local Claude Code login
(BAD_DEPLOY_CLAUDE_LOGIN=1, HUD_API_KEY empty so nothing goes through the HUD gateway);
--timeout-seconds is its limit, --max-steps is ignored. --agent gateway is the HUD gateway.

external-prepare / external-record are for a model run by hand outside the sandbox: prepare writes only
the night's logs/ into --dir and prints the agent prompt; record grades the pasted answer and appends a
row with agent "external_unsandboxed". The report labels rows of any agent but claude_cli with it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from grader import WEIGHTS, _last_json_object, _score, grade_answer

ROOT = Path(__file__).resolve().parent
HUD = str(Path(sys.executable).with_name("hud"))  # the venv `hud`; override with --hud-bin
TRACES = Path.home() / ".hud" / "traces"
LEVELS = ("easy", "medium", "hard", "expert")
FIELDS = tuple(WEIGHTS)
EXTERNAL = "external_unsandboxed"
ACCOUNT = re.compile(r"\b40[13]\b|credit balance|permission_error|authentication_error|unauthori[sz]ed|"
                     r"invalid (x-)?api.?key|billing|quota", re.I)
# Claude Code login problems (claude_cli agent).
LOGIN_EXPIRED = re.compile(r"\b401\b|token (has )?expired|expired token|not logged in|please run /login|"
                           r"failed to authenticate|authentication_error|invalid (x-)?api.?key", re.I)
LIMIT = re.compile(r"rate.?limit|usage limit|limit reached|limit (will )?reset|\b429\b|overloaded", re.I)


def account_problem(text: str, agent: str) -> str | None:
    """What to do when `text` looks like an account/login error that will fail every run, else None."""
    if not text:
        return None
    if agent == "claude_cli" and LOGIN_EXPIRED.search(text):
        return ("the Claude login looks expired or missing. Run `claude` once on the host to refresh the login "
                "(or `claude /login`), then rerun the same command; it resumes where it stopped.")
    if agent == "claude_cli" and LIMIT.search(text):
        return ("the Claude account hit a rate or usage limit. Wait until the limit resets, then rerun the same "
                "command; it resumes where it stopped.")
    if ACCOUNT.search(text):
        return ("looks like an account/auth problem (credits, key, permission). Fix it, then rerun the same "
                "command; it resumes where it stopped.")
    return None


def scrub(text):
    """Error text goes into tracked files: drop the HUD team name (holds a username) and home path."""
    if not text:
        return text
    text = re.sub(r"team '[^']*'", "team '<redacted>'", str(text))
    return text.replace(str(Path.home()), "~")


def level_of(task_id: str) -> str:
    return task_id.split("-")[0]


def all_tasks():
    import tasks  # imports env and the hud SDK; only needed when no --task-ids
    return [(t.slug, t.args["seed"], t.args["level"]) for t in tasks.tasks]


def load_runs(res: Path) -> list[dict]:
    p = res / "runs.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def load_keys(res: Path) -> dict:
    d = res / "keys"
    return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))} if d.exists() else {}


# ---------------------------------------------------------------- keys

def save_key(res: Path, slug: str, key: dict) -> None:
    (res / "keys").mkdir(parents=True, exist_ok=True)
    (res / "keys" / f"{slug}.json").write_text(json.dumps(key, indent=2, sort_keys=True, default=str) + "\n")


def cmd_keys(res: Path, force: bool) -> None:
    from generate import generate_night
    for slug, seed, level in all_tasks():
        out = res / "keys" / f"{slug}.json"
        if out.exists() and not force:
            print(f"{slug}: cached")
            continue
        t = time.time()
        with tempfile.TemporaryDirectory(prefix="bench-key-", dir="/tmp") as d:
            key = generate_night(seed, level, Path(d))
        save_key(res, slug, key)
        print(f"{slug}: seed {seed} {level}, traps={key.get('traps', '?')} ({time.time() - t:.1f}s)")


# ---------------------------------------------------------------- external (run by hand, outside the sandbox)

def cmd_external_prepare(res: Path, task_id: str, out_dir: str) -> str:
    """Write only the night's logs/ into out_dir, cache the key, print and return the agent prompt."""
    out = Path(out_dir).expanduser().resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit(f"--dir must be outside the project folder: {out}")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit(f"--dir must not exist or be empty: {out}")
    import env  # the PROMPT and night wording the sandboxed runs get
    from generate import generate_night
    seed, level = next(((s, lv) for slug, s, lv in all_tasks() if slug == task_id), (None, None))
    if seed is None:
        raise SystemExit(f"unknown task id {task_id}")
    with tempfile.TemporaryDirectory(prefix="bench-ext-") as d:
        key = generate_night(seed, level, Path(d))
        out.mkdir(parents=True, exist_ok=True)
        shutil.move(str(Path(d) / "logs"), str(out / "logs"))  # nothing else from the generator's dir
    # every name under logs/ must be <service>/<host>.log[.k][.gz]: a fixed scheme carries nothing about the
    # seed or the answer (a substring test on the seed trips on small seeds, e.g. 1 in "gw-01.log.1")
    name = re.compile(r"(gateway|auth|cart|payments|search|notify)(/(gw|auth|cart|payments|search|notify)-\d\d\.log(\.\d+)?(\.gz)?)?")
    bad = [p for p in (out / "logs").rglob("*") if not name.fullmatch(p.relative_to(out / "logs").as_posix())]
    if bad:
        shutil.rmtree(out / "logs")
        raise SystemExit(f"refusing: a log file name gives the task away ({bad[0].name}); removed {out / 'logs'}")
    save_key(res, task_id, key)
    prompt = env.PROMPT.format(night=env._night_words(key), prompt_time=key["prompt_time"])
    prompt = prompt.replace("/logs", f"{out}/logs")
    print(prompt)
    return prompt


def cmd_external_record(res: Path, task_id: str, model: str, answer: str, seconds=None, steps=None,
                        note=None) -> dict:
    """Grade a hand run answer against the cached key and append it to runs.jsonl."""
    kp = res / "keys" / f"{task_id}.json"
    if not kp.exists():
        raise SystemExit(f"no cached key {kp}: run external-prepare for {task_id} first")
    g = grade_answer(answer, json.loads(kp.read_text()))
    done = [r.get("try") or 0 for r in load_runs(res) if r["model"] == model and r["task_id"] == task_id]
    row = {"model": model, "task_id": task_id, "level": level_of(task_id), "try": max(done, default=0) + 1,
           "reward": g["reward"], "subscores": g["subscores"], "answer": answer, "parsed": g["parsed"],
           "is_error": False, "error": None, "steps": steps, "tokens": None, "cost_usd": None, "seconds": seconds,
           "trace_id": None, "job_id": None, "agent": EXTERNAL, "note": note}
    res.mkdir(parents=True, exist_ok=True)
    with open(res / "runs.jsonl", "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    print(f"{model} {task_id} try {row['try']}: reward {row['reward']} {row['subscores']}")
    return row


# ---------------------------------------------------------------- traces

def read_trace(path: Path) -> dict:
    """Pull answer, steps, tokens, cost, seconds, status and subscores out of one trace file."""
    out = {"answer": None, "steps": 0, "tokens": None, "cost_usd": None, "seconds": None,
           "status": None, "error": None, "subscores": None, "reward": None}
    tok = {"prompt": 0, "completion": 0, "cached": 0}
    seen_tok = False
    last_agent_text = None
    turns = set()  # one model call can emit several agent spans (text, then each tool call) with the same usage
    meta = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        span = json.loads(line)
        p = (span.get("attributes") or {}).get("hud.payload") or {}
        if span.get("name") == "trace":
            out["status"], out["error"], out["reward"] = p.get("status"), p.get("error"), p.get("reward")
            meta = p.get("metadata") or {}  # claude_cli: num_turns, total_cost_usd, duration_ms, subtype
            subs = (p.get("evaluation_result") or {}).get("subscores") or []
            out["subscores"] = {s["name"]: s["value"] for s in subs} or None
            try:
                from datetime import datetime
                a, b = (datetime.fromisoformat(span[k].replace("Z", "+00:00")) for k in ("start_time", "end_time"))
                out["seconds"] = round((b - a).total_seconds(), 1)
            except (KeyError, ValueError, AttributeError):
                pass
        elif p.get("source") == "agent":
            if p.get("content"):
                last_agent_text = p["content"]
            turn = p.get("started_at") or len(turns)
            if turn in turns:
                continue
            turns.add(turn)
            u = p.get("usage") or {}
            for k, src in (("prompt", "prompt_tokens"), ("completion", "completion_tokens"), ("cached", "cached_tokens")):
                if u.get(src) is not None:
                    tok[k] += u[src]
                    seen_tok = True
            if u.get("cost_usd") is not None:
                out["cost_usd"] = (out["cost_usd"] or 0) + u["cost_usd"]
        elif (p.get("task_call") or {}).get("phase") == "evaluate":
            out["answer"] = (p["task_call"].get("arguments") or {}).get("answer")
    if out["answer"] is None:
        out["answer"] = last_agent_text
    out["steps"] = meta.get("num_turns") or len(turns)
    if meta.get("total_cost_usd") is not None:
        out["cost_usd"] = meta["total_cost_usd"]
    if meta.get("is_error") and out["status"] != "error":  # CLI result was an error (login, limit) but got graded
        out["status"], out["error"] = "error", out["error"] or str(meta.get("result") or meta.get("subtype"))
    if seen_tok:
        out["tokens"] = tok
    return out


# ---------------------------------------------------------------- run

def plan(models, task_ids, tries, runs) -> list[tuple[str, str, list[int]]]:
    """(model, task, missing tries) for every combination not yet recorded as a non error run."""
    done = {(r["model"], r["task_id"], r["try"]) for r in runs if not r["is_error"]}
    out = []
    for m in models:
        for t in task_ids:
            missing = [i for i in range(1, tries + 1) if (m, t, i) not in done]
            if missing:
                out.append((m, t, missing))
    return out


CLAUDE_ENV = {"BAD_DEPLOY_CLAUDE_LOGIN": "1", "HUD_API_KEY": ""}  # empty key: the SDK would use the gateway


def eval_cmd(model, task, n, max_steps, max_concurrent, agent="claude_cli", timeout_seconds=1200,
             hud=None) -> list[str]:
    hud = hud or HUD
    tail = ["--task-ids", task, "--group", str(n), "--max-concurrent", str(max_concurrent), "--yes", "--json"]
    if agent == "gateway":
        return [hud, "eval", "tasks.py", model, "--gateway", "--max-steps", str(max_steps), *tail]
    return [hud, "eval", "tasks.py", "claude_cli", "--model", model, *tail,
            "--config", 'disallowed_tools=["WebSearch","WebFetch"]', "--config", f"timeout_seconds={timeout_seconds}"]


def eval_env(agent) -> dict | None:
    """Env for the child process only; None = inherit."""
    return {**os.environ, **CLAUDE_ENV} if agent == "claude_cli" else None


def show(cmd, agent) -> str:
    prefix = " ".join(f"{k}={v}" for k, v in CLAUDE_ENV.items()) + " " if agent == "claude_cli" else ""
    return prefix + shlex.join(cmd)


def cmd_run(res: Path, models, tries, task_ids, max_steps, max_concurrent, max_runs, dry_run,
            agent="claude_cli", timeout_seconds=1200, hud=None) -> int:
    ev = lambda m, t, n: eval_cmd(m, t, n, max_steps, max_concurrent, agent, timeout_seconds, hud)
    task_ids = task_ids or [s for s, _, _ in all_tasks()]
    runs = load_runs(res)
    todo = plan(models, task_ids, tries, runs)
    total = sum(len(m) for _, _, m in todo)
    print(f"{total} runs to do ({len(models)} models x {len(task_ids)} tasks x {tries} tries, "
          f"{len(models) * len(task_ids) * tries - total} already recorded)")
    if dry_run:
        for m, t, missing in todo:
            print(show(ev(m, t, len(missing)), agent), f"  # tries {missing}")
        return 0
    if total > max_runs:
        print(f"REFUSING: {total} runs exceeds --max-runs {max_runs}. Raise --max-runs or narrow the matrix.")
        return 2
    for d in ("raw", "traces"):
        (res / d).mkdir(parents=True, exist_ok=True)
    tally = defaultdict(list)  # model -> rewards of non error runs this session
    errors = 0
    for m, t, missing in todo:
        cmd = ev(m, t, len(missing))
        print("$", show(cmd, agent), flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=eval_env(agent))
        stamp = time.strftime("%Y%m%d-%H%M%S")
        raw_path = res / "raw" / f"{stamp}__{m}__{t}.json"
        raw_path.write_text(proc.stdout or "")
        try:
            out = json.loads(proc.stdout)
        except (json.JSONDecodeError, TypeError):
            out = _last_json_object(proc.stdout or "")
        if not out or "runs" not in out:
            tail = scrub((proc.stderr or proc.stdout or "")[-1500:])
            (res / "raw" / f"{stamp}__{m}__{t}.stderr.txt").write_text(tail)
            print(f"STOP: hud eval exit {proc.returncode} without JSON output.\n{tail}")
            hint = account_problem(tail, agent)
            if hint:
                print(f"STOP: {hint}")
            return 1
        rows, tries_left = [], list(missing)
        for r in out["runs"]:
            tr = TRACES / f"{r.get('trace_id')}.jsonl"
            info = read_trace(tr) if tr.exists() else {}
            if tr.exists():
                shutil.copy(tr, res / "traces" / tr.name)
            err = r.get("trace_error") or info.get("error")
            is_error = bool(r.get("is_error")) or info.get("status") == "error"
            answer = info.get("answer")
            parsed = _last_json_object(answer if isinstance(answer, str) else json.dumps(answer)) if answer else None
            if (not is_error and not parsed and agent == "claude_cli" and isinstance(answer, str) and len(answer) < 500
                    and (LOGIN_EXPIRED.search(answer) or LIMIT.search(answer))):
                is_error, err = True, answer  # the CLI printed a login/limit error and it got graded as the answer
            rows.append({
                "model": m, "task_id": r.get("slug") or t, "level": level_of(r.get("slug") or t),
                "try": tries_left.pop(0) if tries_left else None,
                "reward": r.get("reward", info.get("reward")), "subscores": info.get("subscores"),
                "answer": answer if isinstance(answer, str) or answer is None else json.dumps(answer),
                "parsed": parsed, "is_error": is_error, "error": scrub(err) if is_error else None,
                "steps": info.get("steps"), "tokens": info.get("tokens"), "cost_usd": info.get("cost_usd"),
                "seconds": info.get("seconds") or round((time.time() - t0) / max(len(out["runs"]), 1), 1),
                "trace_id": r.get("trace_id"), "job_id": out.get("job_id"), "agent": agent,
            })
        with open(res / "runs.jsonl", "a") as f:
            for row in rows:
                f.write(json.dumps(row, sort_keys=True) + "\n")
        for row in rows:
            errors += row["is_error"]
            if not row["is_error"]:
                tally[m].append(row["reward"] or 0)
            print(f"  {m} {row['task_id']} try {row['try']}: "
                  + (f"ERROR {(row['error'] or '')[:120]}" if row["is_error"] else f"reward {row['reward']}"))
        print("  tally: " + "; ".join(f"{k} {len(v)} ok mean {sum(v) / len(v):.3f}" for k, v in tally.items() if v)
              + f"; errors {errors}", flush=True)
        hint = rows and all(r["is_error"] for r in rows) and next(
            (h for r in rows if (h := account_problem(r["error"], agent))), None)
        if hint:
            print(f"STOP: every run in this batch failed:\n  {rows[0]['error']}\n{hint}")
            return 1
    return 0


# ---------------------------------------------------------------- report

def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


# Name fragments that map an extra lure field (count_rids, version_first, ...) onto an answer field.
LURE_WORDS = (("version", ("version",)), ("failed_requests", ("count", "failed", "request")),
              ("start", ("start", "minute")), ("service", ("service",)))


def lure_field(name: str) -> str | None:
    n = name.lower()
    return n if n in FIELDS else next((f for f, words in LURE_WORDS if any(w in n for w in words)), None)


def lure_rows(key: dict) -> tuple[dict[tuple[str, str], list], list[str]]:
    """((trap, answer field) -> lure values, several when a trap has alternatives; unknown lure shapes).

    A lure is a dict of answer fields (extra names like count_rids or version_last map onto one), or a
    bare value named for its field (count_rids: 512). Anything else is listed as unknown, not scored.
    """
    out, unknown = defaultdict(list), []
    for trap, lure in (key.get("lures") or {}).items():
        items = lure.items() if isinstance(lure, dict) else [(trap, lure)]
        for k, v in items:
            f = lure_field(str(k))
            if f and (v is None or isinstance(v, (str, int, float))) and not isinstance(v, bool):
                out[(trap, f)].append(v)
            else:
                unknown.append(f"{trap}.{k}" if isinstance(lure, dict) else trap)
    return out, unknown


def label(r: dict) -> str:
    """Model name, marked with the agent mode for anything but the sandboxed claude_cli default."""
    agent = r.get("agent") or "claude_cli"
    return r["model"] if agent == "claude_cli" else f"{r['model']} ({agent})"


def build_report(runs: list[dict], keys: dict) -> dict:
    runs = [{**r, "model": label(r)} for r in runs]  # every table splits rows by agent mode
    ok, seen = [], set()
    for r in reversed(runs):  # latest non error run per (model, task, try)
        k = (r["model"], r["task_id"], r["try"])
        if not r["is_error"] and k not in seen:
            seen.add(k)
            ok.append(r)
    ok.reverse()
    errs = [r for r in runs if r["is_error"]]
    models = sorted({r["model"] for r in runs})

    by_level = {}
    for m in models:
        mine = [r for r in ok if r["model"] == m]
        by_level[m] = {}
        for lv in (*LEVELS, "all"):
            rs = [r["reward"] or 0 for r in mine if lv == "all" or r["level"] == lv]
            by_level[m][lv] = {"mean": _mean(rs), "n": len(rs),
                               "perfect": _mean([x >= 1 - 1e-9 for x in rs])}

    def subs(r):
        s = r.get("subscores")
        if s is None and r["task_id"] in keys:  # recompute from the answer if the trace had none
            s = {f: _score(f, (r.get("parsed") or {}).get(f), keys[r["task_id"]].get(f)) for f in FIELDS}
        return s or {}

    fields = {m: {f: _mean([float(subs(r).get(f, 0)) for r in ok if r["model"] == m]) for f in FIELDS} for m in models}

    traps = {}  # (trap, field) -> model -> stats
    for r in ok:
        key = keys.get(r["task_id"])
        if not key:
            continue
        parsed = r.get("parsed") or {}
        for (trap, field), lures in lure_rows(key)[0].items():
            s = traps.setdefault(f"{trap} / {field}", {}).setdefault(r["model"], {"n": 0, "lure": 0, "right": 0})
            s["n"] += 1
            s["lure"] += any(_score(field, parsed.get(field), v) for v in lures)
            s["right"] += _score(field, parsed.get(field), key.get(field))
    for t in traps.values():
        for s in t.values():
            s["lure_share"], s["right_share"] = s["lure"] / s["n"], s["right"] / s["n"]

    unknown = sorted({u for k in keys.values() for u in lure_rows(k)[1]})

    by_mode = {}  # model -> level -> mode -> stats, from the key's mode (version 2 keys only)
    for r in ok:
        mode = (keys.get(r["task_id"]) or {}).get("mode")
        if mode:
            by_mode.setdefault(r["model"], {}).setdefault(r["level"], {}).setdefault(mode, []).append(r["reward"] or 0)
    by_mode = {m: {lv: {md: {"mean": _mean(v), "n": len(v)} for md, v in d.items()} for lv, d in x.items()}
               for m, x in by_mode.items()}

    spread = {}
    for tid in sorted({r["task_id"] for r in ok}):
        rs = [r["reward"] or 0 for r in ok if r["task_id"] == tid]
        spread[tid] = {"n": len(rs), "mean": _mean(rs), "min": min(rs), "max": max(rs),
                       "no_signal": len(rs) > 1 and min(rs) == max(rs),
                       "traps": (keys.get(tid) or {}).get("traps")}

    usage = {}
    for m in models:
        mine = [r for r in ok if r["model"] == m]
        tok = [r["tokens"] for r in mine if r.get("tokens")]
        costs = [r["cost_usd"] for r in mine if r.get("cost_usd") is not None]
        usage[m] = {"runs": len(mine),
                    "mean_steps": _mean([r["steps"] for r in mine if r.get("steps")]),
                    "mean_prompt_tokens": _mean([t["prompt"] for t in tok]),
                    "mean_completion_tokens": _mean([t["completion"] for t in tok]),
                    "total_cost_usd": sum(costs) if costs else None,
                    "mean_seconds": _mean([r["seconds"] for r in mine if r.get("seconds") is not None])}

    return {"models": models, "by_level": by_level, "by_mode": by_mode, "fields": fields, "traps": traps,
            "unknown_lures": unknown, "spread": spread,
            "usage": usage, "keys_with_lures": sum(1 for k in keys.values() if k.get("lures")), "keys": len(keys),
            "errors": [{k: r.get(k) for k in ("model", "task_id", "try", "error", "trace_id")} for r in errs]}


def render(rep: dict) -> str:
    ms = rep["models"]
    L = ["# Find the bad deploy: results", "",
         "Error runs are listed at the end and excluded from every mean. A model name followed by an agent in "
         "brackets, e.g. `(external_unsandboxed)`, was not run on the sandboxed claude_cli harness.", "",
         "## Mean reward per level", "", "Cell: mean reward (runs, share of perfect 1.0 runs).", "",
         "| model | " + " | ".join((*LEVELS, "all")) + " |", "|---" * (len(LEVELS) + 2) + "|"]
    for m in ms:
        L.append(f"| {m} | " + " | ".join(
            f"{_f(c['mean'])} ({c['n']}, {_pct(c['perfect'])})" for c in (rep["by_level"][m][lv] for lv in (*LEVELS, "all"))) + " |")
    L += ["", "## Mean reward per level and mode", ""]
    if rep["by_mode"]:
        L += ["| model | level | mode | mean | runs |", "|---|---|---|---|---|"]
        for m in ms:
            for lv in LEVELS:
                for md, c in sorted(rep["by_mode"].get(m, {}).get(lv, {}).items()):
                    L.append(f"| {m} | {lv} | {md} | {_f(c['mean'])} | {c['n']} |")
    else:
        L.append("No `mode` in the keys of these runs.")
    L += ["", "## Per field accuracy", "", "| model | " + " | ".join(FIELDS) + " |", "|---" * (len(FIELDS) + 1) + "|"]
    for m in ms:
        L.append(f"| {m} | " + " | ".join(_pct(rep["fields"][m][f]) for f in FIELDS) + " |")
    L += ["", "## Traps", "",
          "Runs on nights where the trap (or always on catch/scenery) was present. *fell for* = the answer field "
          "matches that trap's lure (grader tolerance); *right* = the field matches the key.", ""]
    if not rep["traps"]:
        L.append(f"No lures available ({rep['keys_with_lures']} of {rep['keys']} cached keys carry `lures`).")
    else:
        L += ["| trap / field | model | runs | fell for | right |", "|---|---|---|---|---|"]
        for name in sorted(rep["traps"]):
            for m, s in sorted(rep["traps"][name].items()):
                L.append(f"| {name} | {m} | {s['n']} | {_pct(s['lure_share'])} | {_pct(s['right_share'])} |")
    if rep["unknown_lures"]:
        L += ["", "Unknown lure shapes (not scored): " + ", ".join(f"`{u}`" for u in rep["unknown_lures"]) + "."]
    L += ["", "## Spread per task", "", "Across all models and tries. **no signal** = every run scored the same.", "",
          "| task | traps | runs | mean | min | max | |", "|---|---|---|---|---|---|---|"]
    for tid, s in rep["spread"].items():
        traps = ", ".join(s["traps"]) if s["traps"] else ("none" if s["traps"] == [] else "?")
        L.append(f"| {tid} | {traps} | {s['n']} | {_f(s['mean'])} | {_f(s['min'], 2)} | {_f(s['max'], 2)} | "
                 f"{'**no signal**' if s['no_signal'] else ''} |")
    L += ["", "## Cost, tokens, steps, time", "",
          "| model | runs | mean steps | mean prompt tokens | mean completion tokens | total cost USD | mean seconds |",
          "|---|---|---|---|---|---|---|"]
    for m in ms:
        u = rep["usage"][m]
        L.append(f"| {m} | {u['runs']} | {_f(u['mean_steps'], 1)} | {_f(u['mean_prompt_tokens'], 0)} | "
                 f"{_f(u['mean_completion_tokens'], 0)} | {_f(u['total_cost_usd'], 4)} | {_f(u['mean_seconds'], 1)} |")
    L += ["", f"## Error runs ({len(rep['errors'])})", ""]
    if rep["errors"]:
        L += ["| model | task | try | error |", "|---|---|---|---|"]
        for e in rep["errors"]:
            L.append(f"| {e['model']} | {e['task_id']} | {e['try']} | {(e['error'] or '').replace('|', '/')[:160]} |")
    else:
        L.append("None.")
    return "\n".join(L) + "\n"


def cmd_report(res: Path) -> dict:
    rep = build_report(load_runs(res), load_keys(res))
    (res / "results.json").write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    (res / "RESULTS.md").write_text(render(rep))
    print(f"wrote {res / 'RESULTS.md'} and {res / 'results.json'}")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--results-dir", default="results", help="relative to this folder (default results)")
    k = sub.add_parser("keys", parents=[common])
    k.add_argument("--force", action="store_true")
    r = sub.add_parser("run", parents=[common])
    r.add_argument("--models", required=True)
    r.add_argument("--tries", type=int, default=3)
    r.add_argument("--task-ids", default="")
    r.add_argument("--agent", choices=("claude_cli", "gateway"), default="claude_cli")
    r.add_argument("--timeout-seconds", type=int, default=1200, help="claude_cli time limit per run")
    r.add_argument("--max-steps", type=int, default=60, help="gateway only; CLI agents ignore it")
    r.add_argument("--max-concurrent", type=int, default=None, help="default 2 (claude_cli) or 4 (gateway)")
    r.add_argument("--hud-bin", default=None, help="hud executable (default: next to this python)")
    r.add_argument("--max-runs", type=int, default=50, help="refuse to start if the plan needs more runs (default 50)")
    r.add_argument("--dry-run", action="store_true")
    sub.add_parser("report", parents=[common])
    p = sub.add_parser("external-prepare", parents=[common])
    p.add_argument("--task-id", required=True)
    p.add_argument("--dir", required=True, help="outside the project; must not exist or be empty")
    e = sub.add_parser("external-record", parents=[common])
    e.add_argument("--task-id", required=True)
    e.add_argument("--model", required=True)
    e.add_argument("--answer", required=True, help="the agent's final reply; - reads it from stdin")
    e.add_argument("--seconds", type=float, default=None)
    e.add_argument("--steps", type=int, default=None)
    e.add_argument("--note", default=None)
    a = ap.parse_args(argv)
    res = ROOT / a.results_dir  # an absolute --results-dir stays as given
    if a.cmd == "keys":
        cmd_keys(res, a.force)
    elif a.cmd == "run":
        conc = a.max_concurrent or (2 if a.agent == "claude_cli" else 4)
        if conc > 4:
            print("note: this machine takes at most 4 concurrent runs")
        return cmd_run(res, [m for m in a.models.split(",") if m], a.tries, [t for t in a.task_ids.split(",") if t],
                       a.max_steps, conc, a.max_runs, a.dry_run, a.agent, a.timeout_seconds, a.hud_bin)
    elif a.cmd == "external-prepare":
        cmd_external_prepare(res, a.task_id, a.dir)
    elif a.cmd == "external-record":
        answer = sys.stdin.read() if a.answer == "-" else a.answer
        cmd_external_record(res, a.task_id, a.model, answer, a.seconds, a.steps, a.note)
    else:
        cmd_report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
