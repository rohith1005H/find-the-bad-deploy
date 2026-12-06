"""bench.py offline: report numbers, lure matching, resume plan, early stop on account errors."""

import io
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

import bench

KEY_A = {  # easy-01: innocent_deploy + retries + slow_burn
    "service": "payments", "version": "4.12.3", "start": "02:31", "failed_requests": 200, "level": "easy",
    "traps": ["innocent_deploy", "retries", "slow_burn"],
    "lures": {
        "innocent_deploy": {"service": "cart", "version": "2.3.0"},
        "retries": {"failed_requests": 260, "failed_requests_lines": 300},
        "slow_burn": {"start": "02:20"},
        "card_declined": {"failed_requests": 240},
        "gz_files": {"start": "02:40", "failed_requests": 150},
        "loudest_service": {"service": "search"},
    },
}
KEY_B = {  # hard-01: wrong_clock + two_versions
    "service": "cart", "version": "7.1.0", "start": "03:10", "failed_requests": 100, "level": "hard",
    "traps": ["wrong_clock", "two_versions"],
    "lures": {
        "wrong_clock": {"start": "03:15"},
        "two_versions": {"version_first": "7.0.9", "version_last": "7.1.1"},
        "card_declined": {"failed_requests": 130},
        "gz_files": {"start": "03:20", "failed_requests": 70},
        "loudest_service": {"service": "search"},
    },
}


def row(model, task, t, answer, reward, subs=None, is_error=False, error=None, **kw):
    return {"model": model, "task_id": task, "level": task.split("-")[0], "try": t, "reward": reward,
            "subscores": subs, "parsed": answer, "is_error": is_error, "error": error, "steps": kw.get("steps"),
            "tokens": kw.get("tokens"), "cost_usd": kw.get("cost"), "seconds": kw.get("seconds"), "trace_id": "x"}


def ok_subs(**wrong):
    return {f: 0 if f in wrong else 1 for f in bench.FIELDS}


@pytest.fixture
def res(tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "easy-01.json").write_text(json.dumps(KEY_A))
    (tmp_path / "keys" / "hard-01.json").write_text(json.dumps(KEY_B))
    right_a = {f: KEY_A[f] for f in bench.FIELDS}
    rows = [
        # model m1 on easy-01: perfect, then falls for innocent deploy + retries lines (306 within 2% of 300)
        row("m1", "easy-01", 1, right_a, 1.0, ok_subs(), steps=10, tokens={"prompt": 1000, "completion": 100, "cached": 0},
            cost=0.01, seconds=30),
        row("m1", "easy-01", 2, {"service": "cart", "version": "v2.3.0", "start": "02:31", "failed_requests": 306},
            0.2, ok_subs(service=1, version=1, failed_requests=1), steps=20,
            tokens={"prompt": 3000, "completion": 300, "cached": 0}, cost=0.03, seconds=50),
        # m1 on hard-01: falls for wrong clock (03:16 within 1 min of 03:15) and two_versions last; declined count
        row("m1", "hard-01", 1, {"service": "cart", "version": "7.1.1", "start": "03:16", "failed_requests": 130},
            0.3, ok_subs(version=1, start=1, failed_requests=1)),
        # m2: slow burn start, gz count, loudest service
        row("m2", "easy-01", 1, {"service": "search", "version": "4.12.3", "start": "02:20", "failed_requests": 151},
            0.3, ok_subs(service=1, start=1, failed_requests=1)),
        # an error run (excluded) and an error superseded by a later success
        row("m2", "hard-01", 1, None, 0.0, is_error=True, error="Error code: 403 - no credit balance"),
        row("m2", "hard-01", 1, {"service": "cart", "version": "7.1.0", "start": "03:10", "failed_requests": 100},
            1.0, None),  # no subscores: recomputed from parsed answer
    ]
    (tmp_path / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return tmp_path


def test_report_numbers(res):
    rep = bench.cmd_report(res)
    assert (res / "RESULTS.md").exists() and json.loads((res / "results.json").read_text())["models"] == ["m1", "m2"]
    bl = rep["by_level"]
    assert bl["m1"]["easy"] == {"mean": pytest.approx(0.6), "n": 2, "perfect": 0.5}
    assert bl["m1"]["hard"]["mean"] == pytest.approx(0.3) and bl["m1"]["all"]["n"] == 3
    assert bl["m1"]["medium"] == {"mean": None, "n": 0, "perfect": None}
    assert bl["m2"]["all"] == {"mean": pytest.approx(0.65), "n": 2, "perfect": 0.5}
    assert rep["fields"]["m1"] == pytest.approx({"service": 2 / 3, "version": 1 / 3, "start": 2 / 3, "failed_requests": 1 / 3})
    assert rep["fields"]["m2"]["service"] == pytest.approx(0.5)  # recomputed subscores for the null one count
    assert len(rep["errors"]) == 1 and rep["errors"][0]["model"] == "m2"

    t = rep["traps"]
    lure = lambda name, m: (t[name][m]["n"], t[name][m]["lure"], t[name][m]["right"])
    assert lure("innocent_deploy / service", "m1") == (2, 1, 1)
    assert lure("innocent_deploy / version", "m1") == (2, 1, 1)  # "v2.3.0" matches lure 2.3.0
    assert lure("retries / failed_requests", "m1") == (2, 1, 1)  # 306 hits the 300 lines lure, not the 260 rids one
    assert lure("slow_burn / start", "m2") == (1, 1, 0)
    assert lure("wrong_clock / start", "m1") == (1, 1, 0)
    assert lure("two_versions / version", "m1") == (1, 1, 0)  # version_last hit
    assert lure("card_declined / failed_requests", "m1") == (3, 1, 1)  # hard-01 130
    assert lure("gz_files / failed_requests", "m2") == (2, 1, 1)  # 151 within 2% of 150
    assert lure("loudest_service / service", "m2") == (2, 1, 1)

    sp = rep["spread"]
    assert sp["easy-01"]["n"] == 3 and sp["easy-01"]["min"] == 0.2 and sp["easy-01"]["max"] == 1.0
    assert not sp["easy-01"]["no_signal"]
    u = rep["usage"]["m1"]
    assert u["mean_steps"] == 15 and u["mean_prompt_tokens"] == 2000 and u["total_cost_usd"] == pytest.approx(0.04)
    assert rep["usage"]["m2"]["total_cost_usd"] is None
    md = (res / "RESULTS.md").read_text()
    assert "| m1 | 0.600 (2, 50%) | n/a (0, n/a) | 0.300 (1, 0%) | n/a (0, n/a) | 0.500 (3, 33%) |" in md  # expert column empty


def test_no_signal_and_missing_lures(tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "easy-01.json").write_text(json.dumps({"service": "payments", "version": "1", "start": "02:00",
                                                                "failed_requests": 5}))  # stub key: no traps/lures
    rows = [row("m1", "easy-01", i, {"service": "x"}, 0.0, ok_subs(service=1, version=1, start=1, failed_requests=1))
            for i in (1, 2)]
    (tmp_path / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    rep = bench.cmd_report(tmp_path)
    assert rep["spread"]["easy-01"]["no_signal"] and rep["traps"] == {}
    assert "No lures available (0 of 1" in (tmp_path / "RESULTS.md").read_text()


def test_plan_resumes():
    runs = [row("m1", "easy-01", 1, {}, 1.0), row("m1", "easy-01", 2, None, 0, is_error=True),
            row("m2", "easy-01", 3, {}, 0.5)]
    assert bench.plan(["m1", "m2"], ["easy-01", "hard-01"], 3, runs) == [
        ("m1", "easy-01", [2, 3]), ("m1", "hard-01", [1, 2, 3]),
        ("m2", "easy-01", [1, 2]), ("m2", "hard-01", [1, 2, 3])]
    assert bench.plan(["m1"], ["easy-01"], 1, runs) == []


def _fake_eval(runs_by_call, calls, envs=None):
    def fake(cmd, **kw):
        calls.append(cmd)
        if envs is not None:
            envs.append(kw.get("env"))
        out = runs_by_call[len(calls) - 1]
        return SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")
    return fake


def test_early_stop_on_account_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bench, "TRACES", tmp_path / "no-traces")
    err = "Error code: 403 - team 'someone-org-123' has no credit balance"
    out = {"job_id": "j", "runs": [{"slug": "easy-01", "reward": 0.0, "is_error": True, "trace_error": err,
                                    "trace_id": f"t{i}"} for i in range(3)]}
    calls = []
    monkeypatch.setattr(subprocess, "run", _fake_eval([out] * 10, calls))
    rc = bench.cmd_run(tmp_path, ["m1", "m2"], 3, ["easy-01", "hard-01"], 60, 4, 50, False, agent="gateway")
    assert rc == 1 and len(calls) == 1
    assert "--group" in calls[0] and calls[0][calls[0].index("--group") + 1] == "3"
    assert "STOP" in capsys.readouterr().out
    rows = bench.load_runs(tmp_path)
    assert [r["try"] for r in rows] == [1, 2, 3] and all(r["is_error"] for r in rows)
    assert {r["agent"] for r in rows} == {"gateway"}
    assert "someone-org" not in rows[0]["error"] and "<redacted>" in rows[0]["error"]
    assert len(bench.plan(["m1", "m2"], ["easy-01", "hard-01"], 3, rows)) == 4  # errors are retried


def test_run_records_and_resumes(tmp_path, monkeypatch):
    traces = tmp_path / "traces-src"
    traces.mkdir()
    agent = lambda at, content, u: {"name": "step.agent", "attributes": {"hud.payload": {
        "source": "agent", "started_at": at, "content": content, "tool_calls": [], "usage": u}}}
    u1, u2 = {"prompt_tokens": 100, "completion_tokens": 10, "cached_tokens": 50}, {"prompt_tokens": 200, "completion_tokens": 20}
    spans = [  # shape of a real claude_cli trace: one model turn emits a span per text/tool call, same usage
        agent("T1", "", u1), agent("T1", "", u1),
        agent("T2", "", u2), agent("T2", "{\"service\": \"payments\"}", u2),
        {"name": "step.task", "attributes": {"hud.payload": {"source": "task", "task_call": {
            "phase": "evaluate", "arguments": {"answer": "ok: {\"service\": \"payments\", \"start\": \"02:31\"}"}}}}},
        {"name": "trace", "start_time": "2026-12-06T03:42:45.0Z", "end_time": "2026-12-06T03:43:15.5Z",
         "attributes": {"hud.payload": {"status": "completed", "reward": 0.5,
                                        "metadata": {"subtype": "success", "num_turns": 3, "total_cost_usd": 0.5,
                                                     "duration_ms": 18548}, "evaluation_result": {"subscores": [
             {"name": f, "value": v} for f, v in zip(bench.FIELDS, (1, 0, 1, 0))]}}}},
    ]
    (traces / "tA.jsonl").write_text("".join(json.dumps(s) + "\n" for s in spans))
    monkeypatch.setattr(bench, "TRACES", traces)
    calls, envs = [], []
    good = {"job_id": "j", "runs": [{"slug": "easy-01", "reward": 0.5, "is_error": False, "trace_id": "tA"}]}
    monkeypatch.setattr(subprocess, "run", _fake_eval([good, good], calls, envs))
    assert bench.cmd_run(tmp_path, ["m1"], 2, ["easy-01"], 60, 4, 50, False) == 0
    rows = bench.load_runs(tmp_path)
    assert len(calls) == 1 and [r["try"] for r in rows] == [1]  # fake returned 1 of 2 runs
    assert envs[0]["BAD_DEPLOY_CLAUDE_LOGIN"] == "1" and envs[0]["HUD_API_KEY"] == ""
    r = rows[0]
    assert r["parsed"] == {"service": "payments", "start": "02:31"} and r["agent"] == "claude_cli"
    assert r["steps"] == 3 and r["cost_usd"] == 0.5  # from the trace metadata
    assert r["tokens"] == {"prompt": 300, "completion": 30, "cached": 50} and r["seconds"] == 30.5  # turns deduped
    assert r["subscores"] == {"service": 1, "version": 0, "start": 1, "failed_requests": 0}
    assert (tmp_path / "traces" / "tA.jsonl").exists() and list((tmp_path / "raw").glob("*.json"))
    # resume: only try 2 is left
    assert bench.cmd_run(tmp_path, ["m1"], 2, ["easy-01"], 60, 4, 50, False) == 0
    assert calls[1][calls[1].index("--group") + 1] == "1" and [r["try"] for r in bench.load_runs(tmp_path)] == [1, 2]
    assert bench.cmd_run(tmp_path, ["m1"], 2, ["easy-01"], 60, 4, 50, False) == 0 and len(calls) == 2


def test_max_runs_refused(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(subprocess, "run", _fake_eval([], calls))
    assert bench.cmd_run(tmp_path, ["m1", "m2"], 3, ["easy-01", "hard-01"], 60, 4, 11, False) == 2
    assert calls == [] and "REFUSING" in capsys.readouterr().out


def test_eval_cmd():
    cli = bench.eval_cmd("claude-haiku-5-5", "easy-01", 3, 60, 2, "claude_cli", 900, "hud")
    assert cli == ["hud", "eval", "tasks.py", "claude_cli", "--model", "claude-haiku-5-5", "--task-ids", "easy-01",
                   "--group", "3", "--max-concurrent", "2", "--yes", "--json",
                   "--config", 'disallowed_tools=["WebSearch","WebFetch"]', "--config", "timeout_seconds=900"]
    assert bench.show(cli, "claude_cli").startswith("BAD_DEPLOY_CLAUDE_LOGIN=1 HUD_API_KEY= hud eval")
    gw = bench.eval_cmd("gpt-x", "easy-01", 1, 60, 4, "gateway", 900, "hud")
    assert gw[:6] == ["hud", "eval", "tasks.py", "gpt-x", "--gateway", "--max-steps"] and "--config" not in gw
    assert bench.eval_env("gateway") is None
    assert bench.HUD.endswith("/hud") and "/home/" not in open(bench.__file__).read()


@pytest.mark.parametrize("err,word", [
    ("API Error: 401 {\"type\":\"error\",\"error\":{\"type\":\"authentication_error\"}}", "refresh the login"),
    ("OAuth token has expired. Please obtain a new token or refresh your existing token.", "refresh the login"),
    ("Not logged in · Please run /login", "refresh the login"),
    ("Claude AI usage limit reached|1796529253", "limit resets"),
    ("API Error: 429 rate_limit_error", "limit resets"),
])
def test_early_stop_on_claude_login(tmp_path, monkeypatch, capsys, err, word):
    monkeypatch.setattr(bench, "TRACES", tmp_path / "no-traces")
    out = {"job_id": "j", "runs": [{"slug": "easy-01", "reward": 0.0, "is_error": True, "trace_error": err,
                                    "trace_id": f"t{i}"} for i in range(2)]}
    calls = []
    monkeypatch.setattr(subprocess, "run", _fake_eval([out] * 10, calls))
    assert bench.cmd_run(tmp_path, ["m1"], 2, ["easy-01", "hard-01"], 60, 2, 50, False) == 1 and len(calls) == 1
    assert word in capsys.readouterr().out


def test_login_error_graded_as_answer_is_an_error(tmp_path, monkeypatch, capsys):
    traces = tmp_path / "traces-src"
    traces.mkdir()
    spans = [{"name": "step.task", "attributes": {"hud.payload": {"source": "task", "task_call": {
                 "phase": "evaluate", "arguments": {"answer": "Invalid API key · Please run /login"}}}}},
             {"name": "trace", "attributes": {"hud.payload": {"status": "completed", "reward": 0.0}}}]
    (traces / "tL.jsonl").write_text("".join(json.dumps(s) + "\n" for s in spans))
    monkeypatch.setattr(bench, "TRACES", traces)
    out = {"job_id": "j", "runs": [{"slug": "easy-01", "reward": 0.0, "is_error": False, "trace_id": "tL"}]}
    monkeypatch.setattr(subprocess, "run", _fake_eval([out] * 3, []))
    assert bench.cmd_run(tmp_path, ["m1"], 1, ["easy-01", "hard-01"], 60, 2, 50, False) == 1
    assert bench.load_runs(tmp_path)[0]["is_error"] and "claude" in capsys.readouterr().out


def test_no_json_output_login_hint(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: SimpleNamespace(
        returncode=1, stdout="", stderr="Error: OAuth token has expired"))
    assert bench.cmd_run(tmp_path, ["m1"], 1, ["easy-01"], 60, 2, 50, False) == 1
    assert "Run `claude` once on the host" in capsys.readouterr().out


KEY_V2 = {  # version 2 shapes: new trap names, bare count lures, a mode, one shape the report cannot read
    "service": "cart", "version": "3.2.0", "start": "01:40", "failed_requests": 400, "level": "hard",
    "mode": "contract_cart", "traps": ["canary", "decoy_deploy", "retries"],
    "lures": {
        "nearest_deploy": {"service": "payments", "version": "5.1.0"},
        "canary_deploy_start": {"start": "00:05"},
        "count_rids": {"failed_requests": 900},
        "count_keys_any_5xx": 520,  # bare value named for its field
        "outage": {"service": "auth", "version": "2.0.1", "start": "00:30", "hosts": ["a", "b"]},
        "weird": ["x"],
    },
}


def test_generic_lures_and_mode_breakdown(tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "hard-02.json").write_text(json.dumps(KEY_V2))
    (tmp_path / "keys" / "easy-01.json").write_text(json.dumps({**KEY_A, "mode": "leak"}))
    rows = [row("m1", "hard-02", 1, {"service": "payments", "version": "5.1.0", "start": "01:40", "failed_requests": 525},
                0.2, ok_subs(service=1, version=1, failed_requests=1)),
            row("m1", "hard-02", 2, {f: KEY_V2[f] for f in bench.FIELDS}, 1.0, ok_subs()),
            row("m1", "easy-01", 1, {f: KEY_A[f] for f in bench.FIELDS}, 1.0, ok_subs())]
    (tmp_path / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    rep = bench.cmd_report(tmp_path)
    t = rep["traps"]
    assert (t["nearest_deploy / service"]["m1"]["lure"], t["nearest_deploy / version"]["m1"]["lure"]) == (1, 1)
    assert t["count_keys_any_5xx / failed_requests"]["m1"] == pytest.approx(
        {"n": 2, "lure": 1, "right": 1, "lure_share": 0.5, "right_share": 0.5})
    assert t["count_rids / failed_requests"]["m1"]["lure"] == 0 and "outage / start" in t
    assert rep["unknown_lures"] == ["outage.hosts", "weird"]
    assert rep["by_mode"]["m1"] == {"hard": {"contract_cart": {"mean": pytest.approx(0.6), "n": 2}},
                                    "easy": {"leak": {"mean": 1.0, "n": 1}}}
    md = (tmp_path / "RESULTS.md").read_text()
    assert "| m1 | hard | contract_cart | 0.600 | 2 |" in md and "`outage.hosts`, `weird`" in md
    assert bench.lure_rows({"lures": {"x": None, "y": {"flavour": 1}}}) == ({}, ["x", "y.flavour"])


def test_results_dir_option(res, monkeypatch, capsys):
    assert bench.main(["report", "--results-dir", str(res)]) == 0 and (res / "RESULTS.md").exists()
    calls = []
    monkeypatch.setattr(subprocess, "run", _fake_eval([], calls))
    assert bench.main(["run", "--models", "m1", "--task-ids", "easy-01,hard-01", "--tries", "2", "--dry-run",
                       "--results-dir", str(res)]) == 0
    assert "1 runs to do" in capsys.readouterr().out and calls == []  # only m1 hard-01 try 2 is missing


def _fake_night(out_dir, extra=None):
    logs = out_dir / "logs" / "gateway"
    logs.mkdir(parents=True)
    for name in ("gw-01.log", "gw-01.log.1") + ((extra,) if extra else ()):
        (logs / name).write_text("ts=2026-11-12T02:31:05Z status=502\n")
    (out_dir / "answer.json").write_text("{}")  # the generator may drop other files next to logs/: never copied
    return {**KEY_B, "seed": 1, "prompt_time": "around 3am", "culprit": {"t0": "2026-11-12T03:10:00Z"}}


def test_external_prepare(tmp_path, monkeypatch, capsys):
    import env  # the real prompt (imports the real generate first, so env keeps it)
    # seed 1 sits inside "gw-01.log.1" as a substring; names that follow the fixed log scheme are still fine
    monkeypatch.setattr(bench, "all_tasks", lambda: [("easy-01", 1101, "easy"), ("hard-01", 1, "hard")])
    monkeypatch.setitem(sys.modules, "generate", SimpleNamespace(generate_night=lambda seed, level, d: _fake_night(d)))
    res, night = tmp_path / "res", tmp_path / "night"
    prompt = bench.cmd_external_prepare(res, "hard-01", str(night))
    files = sorted(str(p.relative_to(night)) for p in night.rglob("*"))
    assert files == ["logs", "logs/gateway", "logs/gateway/gw-01.log", "logs/gateway/gw-01.log.1"]
    assert json.loads((res / "keys" / "hard-01.json").read_text())["service"] == "cart"
    want = env.PROMPT.format(night="on the night of 12 nov", prompt_time="around 3am").replace("/logs", f"{night}/logs")
    assert prompt == want and f"in {night}/logs (one folder" in prompt and " /logs" not in prompt
    assert prompt in capsys.readouterr().out
    with pytest.raises(SystemExit, match="empty"):
        bench.cmd_external_prepare(res, "hard-01", str(night))  # not empty now
    with pytest.raises(SystemExit, match="outside"):
        bench.cmd_external_prepare(res, "hard-01", str(bench.ROOT / "nights" / "x"))
    with pytest.raises(SystemExit, match="unknown task"):
        bench.cmd_external_prepare(res, "hard-09", str(tmp_path / "other"))
    monkeypatch.setitem(sys.modules, "generate",
                        SimpleNamespace(generate_night=lambda seed, level, d: _fake_night(d, "seed-1-hard.log")))
    with pytest.raises(SystemExit, match="gives the task away"):
        bench.cmd_external_prepare(res, "hard-01", str(tmp_path / "third"))
    assert not (tmp_path / "third" / "logs").exists()


def test_external_record_and_report(res, monkeypatch):
    with pytest.raises(SystemExit, match="external-prepare"):
        bench.cmd_external_record(res, "medium-01", "gem", "{}")
    ans = 'it was cart. {"service": "cart", "version": "7.1.0", "start": "03:15", "failed_requests": 100}'
    r1 = bench.cmd_external_record(res, "hard-01", "gem", ans, seconds=300, steps=40, note="by hand")
    assert (r1["try"], r1["reward"], r1["agent"], r1["note"]) == (1, 0.8, "external_unsandboxed", "by hand")
    assert r1["subscores"]["start"] == 0 and r1["parsed"]["service"] == "cart"
    monkeypatch.setattr(sys, "stdin", io.StringIO("no json at all"))
    assert bench.main(["external-record", "--results-dir", str(res), "--task-id", "hard-01", "--model", "gem",
                       "--answer", "-"]) == 0
    assert bench.cmd_external_record(res, "hard-01", "m2", ans)["try"] == 2  # m2 already had try 1
    rows = bench.load_runs(res)
    assert [(r["model"], r["try"], r["reward"]) for r in rows[-3:]] == [("gem", 1, 0.8), ("gem", 2, 0.0), ("m2", 2, 0.8)]
    rep = bench.cmd_report(res)
    g, m2x = "gem (external_unsandboxed)", "m2 (external_unsandboxed)"
    assert rep["models"] == [g, "m1", "m2", m2x]
    assert rep["by_level"][g]["hard"] == {"mean": pytest.approx(0.4), "n": 2, "perfect": 0.0}
    assert rep["by_level"]["m2"]["all"]["n"] == 2  # sandboxed m2 numbers untouched by its external row
    assert rep["traps"]["wrong_clock / start"][g]["lure"] == 1
    md = (res / "RESULTS.md").read_text()
    for section in md.split("\n## ")[1:]:
        if section.startswith(("Mean reward per level\n", "Per field", "Traps", "Cost")):
            assert g in section, section[:40]
