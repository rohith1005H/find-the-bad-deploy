"""bench.py offline: report numbers, lure matching, resume plan, early stop on account errors."""

import json
import subprocess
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
    assert "| m1 | 0.600 (2, 50%) | n/a (0, n/a) | 0.300 (1, 0%) | 0.500 (3, 33%) |" in md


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


def _fake_eval(runs_by_call, calls):
    def fake(cmd, **kw):
        calls.append(cmd)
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
    rc = bench.cmd_run(tmp_path, ["m1", "m2"], 3, ["easy-01", "hard-01"], 60, 4, 50, False)
    assert rc == 1 and len(calls) == 1
    assert "--group" in calls[0] and calls[0][calls[0].index("--group") + 1] == "3"
    assert "STOP" in capsys.readouterr().out
    rows = bench.load_runs(tmp_path)
    assert [r["try"] for r in rows] == [1, 2, 3] and all(r["is_error"] for r in rows)
    assert "someone-org" not in rows[0]["error"] and "<redacted>" in rows[0]["error"]
    assert len(bench.plan(["m1", "m2"], ["easy-01", "hard-01"], 3, rows)) == 4  # errors are retried


def test_run_records_and_resumes(tmp_path, monkeypatch):
    traces = tmp_path / "traces-src"
    traces.mkdir()
    spans = [
        {"name": "step.agent", "attributes": {"hud.payload": {"source": "agent", "content": "looking",
                                                               "usage": {"prompt_tokens": 100, "completion_tokens": 10}}}},
        {"name": "step.agent", "attributes": {"hud.payload": {"source": "agent", "content": "{\"service\": \"payments\"}",
                                                               "usage": {"prompt_tokens": 200, "completion_tokens": 20,
                                                                         "cost_usd": 0.5}}}},
        {"name": "step.task", "attributes": {"hud.payload": {"source": "task", "task_call": {
            "phase": "evaluate", "arguments": {"answer": "ok: {\"service\": \"payments\", \"start\": \"02:31\"}"}}}}},
        {"name": "trace", "start_time": "2026-12-06T03:42:45.0Z", "end_time": "2026-12-06T03:43:15.5Z",
         "attributes": {"hud.payload": {"status": "completed", "reward": 0.5, "evaluation_result": {"subscores": [
             {"name": f, "value": v} for f, v in zip(bench.FIELDS, (1, 0, 1, 0))]}}}},
    ]
    (traces / "tA.jsonl").write_text("".join(json.dumps(s) + "\n" for s in spans))
    monkeypatch.setattr(bench, "TRACES", traces)
    calls = []
    good = {"job_id": "j", "runs": [{"slug": "easy-01", "reward": 0.5, "is_error": False, "trace_id": "tA"}]}
    monkeypatch.setattr(subprocess, "run", _fake_eval([good, good], calls))
    assert bench.cmd_run(tmp_path, ["m1"], 2, ["easy-01"], 60, 4, 50, False) == 0
    rows = bench.load_runs(tmp_path)
    assert len(calls) == 1 and [r["try"] for r in rows] == [1]  # fake returned 1 of 2 runs
    r = rows[0]
    assert r["parsed"] == {"service": "payments", "start": "02:31"} and r["steps"] == 2 and r["cost_usd"] == 0.5
    assert r["tokens"] == {"prompt": 300, "completion": 30, "cached": 0} and r["seconds"] == 30.5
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
