"""Benchmark runner and report for "find the bad deploy". Standard library only.

  python bench.py keys [--force]
  python bench.py run --models a,b --tries 3 [--task-ids easy-01,...] [--max-steps 60]
                      [--max-concurrent 4] [--max-runs 50] [--dry-run]
  python bench.py report

Run it with the HUD venv python (it imports tasks.py for the task list).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from grader import WEIGHTS, _last_json_object, _score

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"
HUD = "hud"
TRACES = Path.home() / ".hud" / "traces"
LEVELS = ("easy", "medium", "hard")
FIELDS = tuple(WEIGHTS)
# Lure keys that are an alternative wrong value for another answer field.
LURE_FIELD = {"failed_requests_lines": "failed_requests", "version_first": "version", "version_last": "version"}
ACCOUNT = re.compile(r"\b40[13]\b|credit balance|permission_error|authentication_error|unauthori[sz]ed|"
                     r"invalid (x-)?api.?key|billing|quota", re.I)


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

def cmd_keys(res: Path, force: bool) -> None:
    from generate import generate_night
    (res / "keys").mkdir(parents=True, exist_ok=True)
    for slug, seed, level in all_tasks():
        out = res / "keys" / f"{slug}.json"
        if out.exists() and not force:
            print(f"{slug}: cached")
            continue
        t = time.time()
        with tempfile.TemporaryDirectory(prefix="bench-key-", dir="/tmp") as d:
            key = generate_night(seed, level, Path(d))
        out.write_text(json.dumps(key, indent=2, sort_keys=True, default=str) + "\n")
        print(f"{slug}: seed {seed} {level}, traps={key.get('traps', '?')} ({time.time() - t:.1f}s)")


# ---------------------------------------------------------------- traces

def read_trace(path: Path) -> dict:
    """Pull answer, steps, tokens, cost, seconds, status and subscores out of one trace file."""
    out = {"answer": None, "steps": 0, "tokens": None, "cost_usd": None, "seconds": None,
           "status": None, "error": None, "subscores": None, "reward": None}
    tok = {"prompt": 0, "completion": 0, "cached": 0}
    seen_tok = False
    last_agent_text = None
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        span = json.loads(line)
        p = (span.get("attributes") or {}).get("hud.payload") or {}
        if span.get("name") == "trace":
            out["status"], out["error"], out["reward"] = p.get("status"), p.get("error"), p.get("reward")
            subs = (p.get("evaluation_result") or {}).get("subscores") or []
            out["subscores"] = {s["name"]: s["value"] for s in subs} or None
            try:
                from datetime import datetime
                a, b = (datetime.fromisoformat(span[k].replace("Z", "+00:00")) for k in ("start_time", "end_time"))
                out["seconds"] = round((b - a).total_seconds(), 1)
            except (KeyError, ValueError, AttributeError):
                pass
        elif p.get("source") == "agent":
            out["steps"] += 1
            if p.get("content"):
                last_agent_text = p["content"]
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


def eval_cmd(model, task, n, max_steps, max_concurrent) -> list[str]:
    return [HUD, "eval", "tasks.py", model, "--gateway", "--max-steps", str(max_steps), "--task-ids", task,
            "--group", str(n), "--max-concurrent", str(max_concurrent), "--yes", "--json"]


def cmd_run(res: Path, models, tries, task_ids, max_steps, max_concurrent, max_runs, dry_run) -> int:
    task_ids = task_ids or [s for s, _, _ in all_tasks()]
    runs = load_runs(res)
    todo = plan(models, task_ids, tries, runs)
    total = sum(len(m) for _, _, m in todo)
    print(f"{total} runs to do ({len(models)} models x {len(task_ids)} tasks x {tries} tries, "
          f"{len(models) * len(task_ids) * tries - total} already recorded)")
    if dry_run:
        for m, t, missing in todo:
            print(" ".join(eval_cmd(m, t, len(missing), max_steps, max_concurrent)), f"  # tries {missing}")
        return 0
    if total > max_runs:
        print(f"REFUSING: {total} runs exceeds --max-runs {max_runs}. Raise --max-runs or narrow the matrix.")
        return 2
    for d in ("raw", "traces"):
        (res / d).mkdir(parents=True, exist_ok=True)
    tally = defaultdict(list)  # model -> rewards of non error runs this session
    errors = 0
    for m, t, missing in todo:
        cmd = eval_cmd(m, t, len(missing), max_steps, max_concurrent)
        print("$", " ".join(cmd), flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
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
            if ACCOUNT.search(tail):
                print("STOP: looks like an account/auth problem (credits, key, permission). Fix it, then rerun; "
                      "finished runs are kept.")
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
            rows.append({
                "model": m, "task_id": r.get("slug") or t, "level": level_of(r.get("slug") or t),
                "try": tries_left.pop(0) if tries_left else None,
                "reward": r.get("reward", info.get("reward")), "subscores": info.get("subscores"),
                "answer": answer if isinstance(answer, str) or answer is None else json.dumps(answer),
                "parsed": parsed, "is_error": is_error, "error": scrub(err) if is_error else None,
                "steps": info.get("steps"), "tokens": info.get("tokens"), "cost_usd": info.get("cost_usd"),
                "seconds": info.get("seconds") or round((time.time() - t0) / max(len(out["runs"]), 1), 1),
                "trace_id": r.get("trace_id"), "job_id": out.get("job_id"),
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
        if rows and all(r["is_error"] for r in rows) and any(ACCOUNT.search(r["error"] or "") for r in rows):
            print(f"STOP: every run in this batch failed with an account/auth error:\n  {rows[0]['error']}\n"
                  "Fix credits or the API key, then rerun the same command; it resumes where it stopped.")
            return 1
    return 0


# ---------------------------------------------------------------- report

def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


def lure_rows(key: dict) -> dict[tuple[str, str], list]:
    """(trap, answer field) -> lure values for that field (several when a trap has alternatives)."""
    out = defaultdict(list)
    for trap, lure in (key.get("lures") or {}).items():
        for k, v in (lure or {}).items():
            out[(trap, LURE_FIELD.get(k, k))].append(v)
    return out


def build_report(runs: list[dict], keys: dict) -> dict:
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
        for (trap, field), lures in lure_rows(key).items():
            s = traps.setdefault(f"{trap} / {field}", {}).setdefault(r["model"], {"n": 0, "lure": 0, "right": 0})
            s["n"] += 1
            s["lure"] += any(_score(field, parsed.get(field), v) for v in lures)
            s["right"] += _score(field, parsed.get(field), key.get(field))
    for t in traps.values():
        for s in t.values():
            s["lure_share"], s["right_share"] = s["lure"] / s["n"], s["right"] / s["n"]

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

    return {"models": models, "by_level": by_level, "fields": fields, "traps": traps, "spread": spread,
            "usage": usage, "keys_with_lures": sum(1 for k in keys.values() if k.get("lures")), "keys": len(keys),
            "errors": [{k: r.get(k) for k in ("model", "task_id", "try", "error", "trace_id")} for r in errs]}


def render(rep: dict) -> str:
    ms = rep["models"]
    L = ["# Find the bad deploy: results", "",
         "Error runs are listed at the end and excluded from every mean.", "",
         "## Mean reward per level", "", "Cell: mean reward (runs, share of perfect 1.0 runs).", "",
         "| model | " + " | ".join((*LEVELS, "all")) + " |", "|---" * (len(LEVELS) + 2) + "|"]
    for m in ms:
        L.append(f"| {m} | " + " | ".join(
            f"{_f(c['mean'])} ({c['n']}, {_pct(c['perfect'])})" for c in (rep["by_level"][m][lv] for lv in (*LEVELS, "all"))) + " |")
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
    k = sub.add_parser("keys")
    k.add_argument("--force", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--models", required=True)
    r.add_argument("--tries", type=int, default=3)
    r.add_argument("--task-ids", default="")
    r.add_argument("--max-steps", type=int, default=60)
    r.add_argument("--max-concurrent", type=int, default=4)
    r.add_argument("--max-runs", type=int, default=50, help="refuse to start if the plan needs more runs (default 50)")
    r.add_argument("--dry-run", action="store_true")
    sub.add_parser("report")
    a = ap.parse_args(argv)
    if a.cmd == "keys":
        cmd_keys(RES, a.force)
    elif a.cmd == "run":
        if a.max_concurrent > 4:
            print("note: this machine takes at most 4 concurrent runs")
        return cmd_run(RES, [m for m in a.models.split(",") if m], a.tries,
                       [t for t in a.task_ids.split(",") if t], a.max_steps, a.max_concurrent, a.max_runs, a.dry_run)
    else:
        cmd_report(RES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
