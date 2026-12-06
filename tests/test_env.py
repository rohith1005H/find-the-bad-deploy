"""End to end through a real env process, no agent: start the task, send an answer, grade."""

import pytest

from conftest import as_answer, row, run, served

FIELDS = ("service", "version", "start", "failed_requests")


async def _grade_many(answers):
    r = row()
    out = []
    async with served(r) as client:
        for answer in answers:
            started = await client.start_task(r.id, r.args)
            assert "/logs" in started["prompt"]
            out.append(await client.grade({"answer": answer}))
    return out


def test_scores(key):
    right = {f: key[f] for f in FIELDS}
    wrong = {"service": "nope", "version": "0.0.0", "start": "12:00", "failed_requests": key["failed_requests"] * 3 + 100}
    half = {**right, "version": "0.0.0", "start": "12:00"}  # service 0.3 + count 0.2
    fenced = "here you go:\n```json\n" + as_answer(right) + "\n```"
    grades = run(_grade_many([as_answer(right), as_answer(wrong), as_answer(half), fenced, "no idea"]))
    assert [g["score"] for g in grades] == pytest.approx([1.0, 0.0, 0.5, 1.0, 0.0])
    names = {s["name"]: s["value"] for s in grades[2]["subscores"]}
    assert names == {"service": 1.0, "version": 0.0, "start": 0.0, "failed_requests": 1.0}
    assert {s["name"]: s["weight"] for s in grades[0]["subscores"]} == pytest.approx(
        {"service": 0.3, "version": 0.3, "start": 0.2, "failed_requests": 0.2})


def test_prompt_names_the_night():
    from env import PROMPT, _night_words as _night
    assert _night({"culprit": {"t0": "2026-11-12T02:31:05.123Z"}, "window": {"start": "2026-11-11T22:10:00Z"}}) \
        == "on the night of 12 nov"
    assert _night({"window": {"start": "2026-11-03T22:10:00Z"}}) == "on the night of 3 nov"
    assert _night({}) == "last night"
    assert PROMPT.format(night="on the night of 12 nov", prompt_time="around 2am").startswith(
        "hey, need a hand. support says a bunch of customers couldn't check out on the night of 12 nov, around 2am UTC.")
