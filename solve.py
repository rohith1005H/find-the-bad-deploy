"""Reference solver for "find the bad deploy". Reads one night of logs and nothing else.

Works like a careful on-call human (SPEC section 9):
1. read every file, gunzipping .gz;
2. measure each gateway host's clock against the json hosts (payments, notify, search,
   all of which log every request) using rids both saw; an offset beyond +-60 s is a
   wrong clock and gets subtracted;
3. failed checkout = rid whose every gateway checkout line is 5xx; start = minute of the
   earliest corrected finish among them;
4. culprit = the service whose own error lines carry the failed rids' culprit codes;
5. version = the `starting` line whose (host, pid) matches those error lines.

Standard library only. Streams line by line; keeps only small per-rid tables.
"""

from __future__ import annotations

import gzip
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

GW_LINE = re.compile(
    r'^(\S+) - - \[([^\]]+)\] "(\S+) (\S+) HTTP/1\.1" (\d{3}) (\d+) "([^"]*)" "([^"]*)" '
    r"rid=([0-9a-f]{16}) rt=(\d+\.\d{3}) urt=(\S+) up=(\S+)$"
)
CHECKOUT = ("POST", "/api/v1/checkout")
CULPRIT_CODES = {"DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"}
# Lines a json host writes at the end of its hop of a request: the clock partners.
OK_MSGS = {"charge captured", "receipt queued", "search served", "product served"}
WRONG_CLOCK_S = 60.0


def ts(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def hhmm(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M")


def log_root(path) -> Path:
    p = Path(path)
    return p / "logs" if not (p / "gateway").is_dir() and (p / "logs").is_dir() else p


def files_of(root: Path, service: str) -> list[Path]:
    d = root / service
    return sorted(p for p in d.iterdir() if p.is_file()) if d.is_dir() else []


def read_lines(path: Path):
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line:
                yield line


def solve_night(logs_dir) -> dict:
    root = log_root(logs_dir)
    services = sorted(d.name for d in root.iterdir() if d.is_dir())

    # Pass 1: json hosts.
    partner: dict[str, float | None] = {}  # rid -> time of its single ok line; None if seen twice
    startups: dict[tuple[str, int], tuple[float, str, str]] = {}  # (host, pid) -> (time, service, version)
    culprit_lines = []  # (rid, service, host, pid, code)
    json_lines = 0
    for svc in services:
        if svc == "gateway":
            continue
        for path in files_of(root, svc):
            for line in read_lines(path):
                json_lines += 1
                o = json.loads(line)
                rid = o.get("rid")
                if rid and o.get("msg") in OK_MSGS:
                    partner[rid] = None if rid in partner else ts(o["time"])
                elif "version" in o and str(o.get("msg", "")).startswith("starting "):
                    startups[(o["host"], o["pid"])] = (ts(o["time"]), o["service"], o["version"])
                elif rid and o.get("error_code") in CULPRIT_CODES:
                    culprit_lines.append((rid, o["service"], o["host"], o["pid"], o["error_code"]))

    # Pass 2: gateway access lines.
    diffs: dict[str, list[float]] = defaultdict(list)  # host -> gateway printed minus partner printed
    checkouts: dict[str, list[tuple[float, str, int]]] = defaultdict(list)  # rid -> [(printed, host, status)]
    gw_lines = unparsed = 0
    for path in files_of(root, "gateway"):
        host = path.name.split(".log")[0]
        for line in read_lines(path):
            gw_lines += 1
            m = GW_LINE.match(line)
            if not m:
                unparsed += 1
                continue
            t, rid = ts(m[2]), m[9]
            if (m[3], m[4]) == CHECKOUT:
                checkouts[rid].append((t, host, int(m[5])))
            elif partner.get(rid) is not None:
                diffs[host].append(t - partner[rid])

    # Clocks: median offset per host; the normal hop latency (median over sane hosts) is
    # taken off a wrong clock's median so only the skew is subtracted.
    medians = {h: statistics.median(v) for h, v in diffs.items()}
    sane = [m for m in medians.values() if abs(m) <= WRONG_CLOCK_S]
    latency = statistics.median(sane) if sane else 0.0
    offset = {h: (m - latency if abs(m) > WRONG_CLOCK_S else 0.0) for h, m in medians.items()}

    def true_t(t: float, host: str) -> float:
        return t - offset.get(host, 0.0)

    # Failed checkouts and start.
    failed = {rid: ls for rid, ls in checkouts.items() if all(s >= 500 for _, _, s in ls)}
    any_5xx = [rid for rid, ls in checkouts.items() if any(s >= 500 for _, _, s in ls)]
    declined = [rid for rid, ls in checkouts.items() if any(s == 402 for _, _, s in ls)]
    if failed:
        t0, t0_rid, t0_host = min((true_t(t, h), rid, h) for rid, ls in failed.items() for t, h, _ in ls)
    else:
        t0, t0_rid, t0_host = None, None, None

    # Culprit service and version, from the failed rids' culprit-code error lines.
    mine = [c for c in culprit_lines if c[0] in failed]
    by_service = Counter(c[1] for c in mine)
    service = by_service.most_common(1)[0][0] if by_service else ""
    pids = Counter((c[2], c[3]) for c in mine if c[1] == service)
    by_version = Counter()
    for k, n in pids.items():
        if k in startups:
            by_version[startups[k][2]] += n
    version = by_version.most_common(1)[0][0] if by_version else ""

    checkout_5xx_lines = sum(1 for ls in checkouts.values() for _, _, s in ls if s >= 500)
    return {
        "service": service,
        "version": version,
        "start": hhmm(t0) if t0 is not None else "",
        "failed_requests": len(failed),
        "notes": {
            "clock": {
                h: {
                    "median_gateway_minus_partner_s": round(medians[h], 3),
                    "shared_rids": len(diffs[h]),
                    "offset_subtracted_s": round(offset[h], 3),
                    "wrong_clock": abs(medians[h]) > WRONG_CLOCK_S,
                }
                for h in sorted(medians)
            },
            "deploys_seen": [
                f"{iso(t)} {svc} {host} pid={pid} version={v}"
                for (host, pid), (t, svc, v) in sorted(startups.items(), key=lambda kv: kv[1][0])
            ],
            "start": {"t0_true": iso(t0) if t0 else None, "t0_rid": t0_rid, "t0_gateway_host": t0_host},
            "counts": {
                "json_lines": json_lines,
                "gateway_lines": gw_lines,
                "gateway_unparsed": unparsed,
                "checkout_rids": len(checkouts),
                "checkout_lines": sum(len(ls) for ls in checkouts.values()),
                "checkout_5xx_lines": checkout_5xx_lines,
                "rids_with_any_5xx": len(any_5xx),
                "failed_rids": len(failed),
                "recovered_rids": len(any_5xx) - len(failed),
                "declined_rids": len(declined),
            },
            "culprit": {
                "error_lines_on_failed_rids_by_service": dict(by_service),
                "codes": dict(Counter(c[4] for c in mine)),
                "host_pid_lines": {f"{h}:{p}": n for (h, p), n in sorted(pids.items())},
                "versions_by_pid_match": dict(by_version),
            },
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python solve.py <logs_dir>")
    print(json.dumps(solve_night(sys.argv[1]), indent=2))
