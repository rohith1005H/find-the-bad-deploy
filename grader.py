"""Deterministic grader for "find the bad deploy". Standard library only."""

from __future__ import annotations

import json
import re

WEIGHTS = {"service": 0.3, "version": 0.3, "start": 0.2, "failed_requests": 0.2}
_TIME = re.compile(r"(?:^|T|\s)(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?(?:\s*UTC)?$", re.I)


def _last_json_object(text: str) -> dict | None:
    """The last top level JSON object in ``text`` (prose and code fences allowed around it)."""
    if not isinstance(text, str):
        return None
    decoder = json.JSONDecoder()
    found = None
    i = text.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        found = obj
        i = text.find("{", end)
    return found if isinstance(found, dict) else None


def _minutes(value) -> int | None:
    if not isinstance(value, str):
        return None
    m = _TIME.search(value.strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h < 24 and mi < 60 else None


def _whole(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            value = float(value.strip().replace(",", ""))
        except ValueError:
            return None
    if isinstance(value, float) and value == value and value not in (float("inf"), float("-inf")) and value.is_integer():
        return int(value)
    return None


def _version(value) -> str | None:
    if not isinstance(value, str):
        return None
    v = value.strip()
    return v[1:] if v[:1] in ("v", "V") else v


def _score(field: str, got, want) -> int:
    try:
        if field == "service":
            return int(isinstance(got, str) and got.strip().lower() == str(want).strip().lower())
        if field == "version":
            g = _version(got)
            return int(g is not None and g == _version(str(want)))
        if field == "start":
            g, w = _minutes(got), _minutes(want)
            if g is None or w is None:
                return 0
            d = abs(g - w) % 1440
            return int(min(d, 1440 - d) <= 1)
        if field == "failed_requests":
            g, w = _whole(got), _whole(want)
            return int(g is not None and w is not None and abs(g - w) <= 0.02 * w)
    except Exception:
        return 0
    return 0


def grade_answer(answer_text: str, key: dict) -> dict:
    parsed = _last_json_object(answer_text)
    if parsed is None:
        return {"reward": 0.0, "subscores": dict.fromkeys(WEIGHTS, 0), "parsed": None}
    subscores = {f: _score(f, parsed.get(f), key.get(f)) for f in WEIGHTS}
    reward = round(sum(WEIGHTS[f] * s for f, s in subscores.items()), 6)
    return {"reward": reward, "subscores": subscores, "parsed": parsed}
