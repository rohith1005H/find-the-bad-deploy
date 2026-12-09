"""agy_agent.py turns the CLI's stream-json events into trace steps and fails a run without a SUCCESS result."""

import json
from types import SimpleNamespace

import pytest

import agy_agent


def _feed(events):
    run = SimpleNamespace(steps=[], trace=SimpleNamespace(content=None, extra={}))
    run.record = run.steps.append
    ev = agy_agent.AgyEvents(run)
    for e in events:
        ev.consume(json.dumps(e) + "\n")
    return run, ev


def _step(index, kind, state="DONE", **more):
    return {"event": "step_update", "step_update": {"step_index": index, "state": state, "step_type": kind, **more}}


def test_stream_becomes_steps():
    usage = {"input_tokens": 100, "output_tokens": 7, "cache_read_tokens": 40}
    cmd = {"name": "run_command", "parameters": {"CommandLine": "ls /logs"}}
    run, ev = _feed([
        {"event": "init", "init": {"model": "m"}},
        _step(0, "user_input"),
        _step(1, "agent_response", usage=usage),
        _step(2, "tool", "ACTIVE", tool_name="run_command", tool_info=cmd),
        _step(2, "tool", tool_name="run_command", tool_info={**cmd, "output": "gateway"}),
        _step(3, "agent_response", "ACTIVE", text_delta='{"service": '),
        _step(3, "agent_response", text_delta='"cart"}', usage=usage),
        {"event": "result", "result": {"status": "SUCCESS", "response": '{"service": "cart"}', "num_turns": 1}},
    ])
    first, tool, last = run.steps
    assert (first.content, first.usage.prompt_tokens, first.usage.cached_tokens) == ("", 140, 40)
    assert tool.call.arguments == {"CommandLine": "ls /logs"} and tool.result.content[0].text == "gateway"
    assert last.content == run.trace.content == '{"service": "cart"}'
    assert len({s.started_at for s in (first, last)}) == 2  # bench.read_trace counts model calls by start time
    assert "num_turns" not in run.trace.extra  # read_trace would take the CLI's turn count (1) for the steps
    ev.finish(0, "")


def test_no_success_result_is_an_error():
    with pytest.raises(RuntimeError, match="quota"):
        _feed([{"event": "result", "result": {"status": "ERROR", "error": "quota exhausted"}}])[1].finish(0, "")
    with pytest.raises(RuntimeError, match="boom"):
        _feed([])[1].finish(1, "boom")
