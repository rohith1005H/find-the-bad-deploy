"""STUB generate.py: placeholder until the real generator lands. Will be overwritten.

Writes a tiny fake night in the right layout and returns its answer key.
"""

import gzip
import json
import random
from pathlib import Path


def generate_night(seed: int, level: str, out_dir) -> dict:
    rng = random.Random(f"{seed}-{level}")
    logs = Path(out_dir) / "logs"
    bad_ver = f"4.{rng.randint(10, 19)}.{rng.randint(0, 9)}"
    start_min = rng.randint(5, 50)
    start = f"02:{start_min:02d}"
    failed = 0
    gw, pay = [], []
    pay.append(json.dumps({"ts": "2026-12-02T01:58:00Z", "level": "info", "msg": "deploy finished", "service": "payments", "version": bad_ver}))
    pay.append(json.dumps({"ts": "2026-12-02T01:30:00Z", "level": "info", "msg": "deploy finished", "service": "payments", "version": "4.9.0"}))
    for i in range(40):
        minute = start_min - 5 + i
        ts = f"2026-12-02T02:{minute:02d}:{rng.randint(0, 59):02d}Z" if minute < 60 else f"2026-12-02T03:{minute - 60:02d}:00Z"
        bad = minute >= start_min and i % 2 == 0
        status = 502 if bad else 200
        failed += bad
        gw.append(f'10.0.0.{i} - - [{ts}] "POST /api/checkout HTTP/1.1" {status} 120 rid=r{i:04d}')
        if bad:
            pay.append(json.dumps({"ts": ts, "level": "error", "msg": "charge failed: NullPointer in ledger client", "request_id": f"r{i:04d}", "version": bad_ver}))
    for svc, lines in (("gateway", gw), ("payments", pay)):
        d = logs / svc
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{svc}-1.log").write_text("\n".join(lines[len(lines) // 2:]) + "\n")
        (d / f"{svc}-1.log.1").write_text("\n".join(lines[:len(lines) // 2]) + "\n")
    with gzip.open(logs / "payments" / "payments-2.log.2.gz", "wt") as f:
        f.write(json.dumps({"ts": "2026-12-02T00:10:00Z", "level": "info", "msg": "healthy", "version": "4.9.0"}) + "\n")
    return {"service": "payments", "version": bad_ver, "start": start, "failed_requests": failed,
            "seed": seed, "level": level, "prompt_time": "around 2am"}
