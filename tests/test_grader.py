import json

import pytest

from grader import grade_answer

KEY = {"service": "payments", "version": "4.12.1", "start": "02:14", "failed_requests": 1000,
       "seed": 1, "level": "easy", "prompt_time": "around 2am"}
RIGHT = {"service": "payments", "version": "4.12.1", "start": "02:14", "failed_requests": 1000}


def g(obj, key=KEY):
    return grade_answer(obj if isinstance(obj, str) else json.dumps(obj), key)


def test_right_answer_scores_one():
    r = g(RIGHT)
    assert r["reward"] == 1.0
    assert r["subscores"] == {"service": 1, "version": 1, "start": 1, "failed_requests": 1}
    assert r["parsed"] == RIGHT


@pytest.mark.parametrize(("field", "bad", "reward"), [
    ("service", "checkout", 0.7),
    ("version", "4.12.0", 0.7),
    ("start", "02:16", 0.8),
    ("failed_requests", 1021, 0.8),
])
def test_each_single_wrong_field(field, bad, reward):
    r = g({**RIGHT, field: bad})
    assert r["reward"] == pytest.approx(reward)
    assert r["subscores"][field] == 0
    assert sum(r["subscores"].values()) == 3


@pytest.mark.parametrize(("value", "ok"), [
    (" Payments ", True), ("PAYMENTS", True), ("payment", False), (None, False), (5, False),
])
def test_service_normalisation(value, ok):
    assert g({**RIGHT, "service": value})["subscores"]["service"] == int(ok)


@pytest.mark.parametrize(("value", "ok"), [
    ("v4.12.1", True), ("V4.12.1", True), (" 4.12.1 ", True), ("vv4.12.1", False), ("4.12", False), (4.12, False),
])
def test_version_normalisation(value, ok):
    assert g({**RIGHT, "version": value})["subscores"]["version"] == int(ok)


@pytest.mark.parametrize(("value", "ok"), [
    ("02:14", True), ("2:14", True), ("02:13", True), ("02:15", True), ("02:12", False), ("02:16", False),
    ("02:14:59", True), ("02:15:30", True), ("2026-12-03T02:14:00Z", True), ("2026-12-03 02:15:00+00:00", True),
    ("02:14 UTC", True), ("25:00", False), ("0214", False), ("", False), (214, False), (None, False),
])
def test_start_formats_and_tolerance(value, ok):
    assert g({**RIGHT, "start": value})["subscores"]["start"] == int(ok)


@pytest.mark.parametrize(("key_start", "answer", "ok"), [
    ("00:00", "23:59", True), ("23:59", "00:00", True), ("00:00", "23:58", False), ("23:59", "00:01", False),
])
def test_start_wraps_midnight(key_start, answer, ok):
    assert g({**RIGHT, "start": answer}, {**KEY, "start": key_start})["subscores"]["start"] == int(ok)


@pytest.mark.parametrize(("value", "ok"), [
    (1000, True), (1020, True), (980, True), (1021, False), (979, False),
    (1000.0, True), ("1000", True), ("1,000", True), (" 1020 ", True), ("1000.0", True),
    (1000.5, False), ("1000.5", False), (True, False), ("lots", False), (None, False), ([1000], False),
])
def test_failed_requests_tolerance_and_types(value, ok):
    assert g({**RIGHT, "failed_requests": value})["subscores"]["failed_requests"] == int(ok)


def test_small_count_needs_exact():
    key = {**KEY, "failed_requests": 7}
    assert g({**RIGHT, "failed_requests": 7}, key)["subscores"]["failed_requests"] == 1
    assert g({**RIGHT, "failed_requests": 8}, key)["subscores"]["failed_requests"] == 0


def test_half_right():
    r = g({**RIGHT, "version": "9.9.9", "start": "05:00"})
    assert r["reward"] == pytest.approx(0.5)


@pytest.mark.parametrize("text", [
    "", "no idea", "[1, 2, 3]", "\"payments\"", "{not json}", "null", "{\"service\": ", None, 42,
])
def test_junk_scores_zero_and_never_raises(text):
    r = grade_answer(text, KEY)
    assert r["reward"] == 0.0
    assert r["parsed"] is None
    assert set(r["subscores"]) == {"service", "version", "start", "failed_requests"}


def test_missing_and_extra_fields_only_hit_that_field():
    r = g({"service": "payments", "version": "4.12.1", "note": "x"})
    assert r["reward"] == pytest.approx(0.6)


def test_json_in_prose_and_code_fence():
    text = ("Looked at the gateway logs. Here's the answer:\n\n```json\n"
            + json.dumps(RIGHT, indent=2) + "\n```\nlet me know if you need more.")
    assert g(text)["reward"] == 1.0


def test_last_json_object_wins():
    text = ("first guess: " + json.dumps({**RIGHT, "service": "cart"})
            + "\nactually, final: " + json.dumps(RIGHT))
    assert g(text)["reward"] == 1.0
    text = json.dumps(RIGHT) + "\nscratch that: " + json.dumps({**RIGHT, "service": "cart"})
    assert g(text)["reward"] == pytest.approx(0.7)


def test_nested_object_is_not_mistaken_for_the_answer():
    text = json.dumps({**RIGHT, "evidence": {"host": "pay-3", "count": 1}})
    assert g(text)["reward"] == 1.0


def test_trailing_broken_json_falls_back_to_last_good_one():
    assert g(json.dumps(RIGHT) + "\n{\"service\": oops}")["reward"] == 1.0
