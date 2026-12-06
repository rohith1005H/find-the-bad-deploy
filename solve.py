"""Reference solver for "find the bad deploy", version 2. Reads one night of logs and nothing else.

Works like a careful on-call engineer (SPEC.next.md section 9.2):
1. read every file (gunzip .gz); measure each gateway host's clock against the json hosts that log
   every request (payments, notify, search) over shared rids; beyond +-60 s is a wrong clock, subtract it;
2. attempt table from checkout gateway lines (rid, idem, corrected finish, status, up), joined by rid to
   the auth/cart/payments json lines to learn which hosts each attempt went through;
3. cluster the 5xx attempts by corrected finish, a gap of 10 min or more starts a new cluster;
4. in each cluster count, per auth/cart/payments host, the 5xx attempts routed through it; a host whose
   sibling has none of them while it carries most of them is the bad host, its cluster is the one we
   answer for; clusters without such a host are dropped (an outage hits every host). If no cluster has
   one (both hosts of the service bad), fall back to the cluster carrying a host-level fault code;
5. version = the `starting` line of the process (host, pid) that wrote the bad host's lines on those
   failing attempts, cross checked against that host's latest `starting` before the cluster;
6. start = minute of the earliest corrected 5xx finish in that cluster whose checkout (idem) never got 200;
7. failed_requests = checkouts with a 5xx in that cluster and no 200 at any time in the night.

Standard library only. Streams line by line; keeps small per-rid tables.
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
    r"rid=([0-9a-f]{16})(?: idem=(\S+))? rt=(\d+\.\d{3}) urt=(\S+) up=(\S+)$"
)
CHECKOUT = ("POST", "/api/v1/checkout")
ROUTED = ("auth", "cart", "payments")  # services a checkout passes through, one host each per attempt
# Codes a service writes about its own failure (v1 culprit codes); used only when no single host stands out.
HOST_FAULT_CODES = {"DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"}
OK_MSGS = {"charge captured", "receipt queued", "search served", "product served"}  # clock partners
WRONG_CLOCK_S = 60.0
CLUSTER_GAP_S = 600.0
# A host is the bad one when its sibling has no 5xx in the cluster, it has at least MIN_HOST_5XX of them
# (all landing on one of two hosts by chance: 0.5**9 < 0.2%) and it is on the path of most of them.
MIN_HOST_5XX = 10
MIN_HOST_SHARE = 0.5
ADDR_PURITY = 0.9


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
    startups: dict[str, list[tuple[float, int, str, str]]] = defaultdict(list)  # host -> [(t, pid, version, commit)]
    hosts_of: dict[str, set[str]] = defaultdict(set)
    hops: dict[str, list[tuple[str, str, int, str | None]]] = defaultdict(list)  # rid -> [(svc, host, pid, code)]
    json_lines = 0
    for svc in services:
        if svc == "gateway":
            continue
        for path in files_of(root, svc):
            hosts_of[svc].add(path.name.split(".log")[0])  # one file per host, even a host that logged nothing
            for line in read_lines(path):
                json_lines += 1
                o = json.loads(line)
                host, msg, rid = o["host"], o.get("msg", ""), o.get("rid")
                hosts_of[o["service"]].add(host)
                if rid and msg in OK_MSGS:
                    partner[rid] = None if rid in partner else ts(o["time"])
                if "version" in o and msg.startswith("starting "):
                    startups[host].append((ts(o["time"]), o["pid"], o["version"], o.get("commit", "")))
                if rid and o["service"] in ROUTED:
                    hops[rid].append((o["service"], host, o["pid"], o.get("error_code")))
    for v in startups.values():
        v.sort()

    # Pass 2: gateway access lines.
    diffs: dict[str, list[float]] = defaultdict(list)  # gw host -> gateway printed minus partner printed
    addr_votes: dict[str, Counter] = defaultdict(Counter)  # up address -> (svc, host) seen on the same rid
    addr_svc: dict[str, Counter] = defaultdict(Counter)  # up address -> svc seen on the same rid
    attempts = []  # [rid, key, gw host, printed finish, rt, status, up address]
    gw_lines = unparsed = 0
    for path in files_of(root, "gateway"):
        host = path.name.split(".log")[0]
        for line in read_lines(path):
            gw_lines += 1
            m = GW_LINE.match(line)
            if not m:
                unparsed += 1
                continue
            t, rid, up = ts(m[2]), m[9], m[13]
            addr = None if up == "-" else up.rsplit(":", 1)[0]
            if addr and rid in hops:
                seen = {(s, h) for s, h, _, _ in hops[rid] if s in ("auth", "cart")}
                addr_svc[addr].update({s for s, _ in seen})
                addr_votes[addr].update(seen)
            if (m[3], m[4]) == CHECKOUT:
                attempts.append((rid, m[10] or rid, host, t, float(m[11]), int(m[5]), addr))
            elif partner.get(rid) is not None:
                diffs[host].append(t - partner[rid])

    # Clocks (v1): median offset per gateway host; the normal hop latency (median over sane hosts) is
    # taken off a wrong clock's median so only the skew is subtracted.
    medians = {h: statistics.median(v) for h, v in diffs.items()}
    sane = [x for x in medians.values() if abs(x) <= WRONG_CLOCK_S]
    latency = statistics.median(sane) if sane else 0.0
    offset = {h: (x - latency if abs(x) > WRONG_CLOCK_S else 0.0) for h, x in medians.items()}

    # Address -> host, learned: on rids whose gateway `up` is A, the host at A logs every time its
    # service logs (purity 1), while the other services' lines spread over their hosts.
    addr_host: dict[str, tuple[str, str]] = {}
    for addr, votes in addr_votes.items():
        (s, h), n = max(votes.items(), key=lambda kv: (kv[1] / addr_svc[addr][kv[0][0]], kv[1]))
        if n >= 3 and n / addr_svc[addr][s] >= ADDR_PURITY:
            addr_host[addr] = (s, h)

    # Attempt table: corrected finish, routing.
    table = []  # (finish, rid, key, status, route {svc: host}, gw host)
    for rid, key, gw, t, rt, status, addr in attempts:
        route = {}
        if addr in addr_host:
            s, h = addr_host[addr]
            route[s] = h
        for s, h, _, _ in hops.get(rid, ()):
            route.setdefault(s, h)
        table.append((t - offset.get(gw, 0.0), rid, key, status, route, gw))
    table.sort(key=lambda a: a[0])
    ok_keys = {a[2] for a in table if a[3] == 200}
    declined_keys = {a[2] for a in table if a[3] == 402}

    def sibling(h: str) -> str | None:
        for s, hs in hosts_of.items():
            if h in hs and len(hs) == 2:
                return next(x for x in hs if x != h)
        return None

    # Clusters of 5xx attempts.
    clusters: list[list] = []
    for a in (a for a in table if a[3] >= 500):
        if clusters and a[0] - clusters[-1][-1][0] < CLUSTER_GAP_S:
            clusters[-1].append(a)
        else:
            clusters.append([a])

    cl_notes = []
    for i, cl in enumerate(clusters):
        first, last = cl[0][0], cl[-1][0]
        routed, n5xx = Counter(), Counter()
        for a in table:
            if first <= a[0] <= last:
                for s, h in a[4].items():
                    routed[h] += 1
                    n5xx[h] += a[3] >= 500
        hosts = sorted(h for s in ROUTED for h in hosts_of.get(s, ()))
        qual = [h for h in hosts
                if sibling(h) and n5xx[h] >= MIN_HOST_5XX and n5xx[h] >= MIN_HOST_SHARE * len(cl)
                and n5xx[sibling(h)] == 0]
        qual.sort(key=lambda h: (-n5xx[h], -n5xx[h] / max(routed[h], 1), h))
        codes = Counter(c for a in cl for s, _, _, c in hops.get(a[1], ()) if c in HOST_FAULT_CODES)
        why = (f"host {qual[0]} has {n5xx[qual[0]]} of {len(cl)} 5xx attempts, sibling {sibling(qual[0])} 0"
               if qual else "no host carries most 5xx attempts while its sibling has none")
        cl_notes.append({
            "index": i, "first": iso(first), "last": iso(last), "attempts_5xx": len(cl),
            "keys_any_5xx": len({a[2] for a in cl}),
            "failed_keys": len({a[2] for a in cl} - ok_keys),
            "hosts": {h: {"routed": routed[h], "5xx": n5xx[h]} for h in hosts},
            "qualifying_hosts": qual, "host_fault_codes": dict(codes), "why": why,
        })

    # Deploy cluster.
    chosen = [n for n in cl_notes if n["qualifying_hosts"]]
    how = "qualifying host"
    if not chosen:  # both hosts of the service bad: the cluster where a service logs its own fault code
        chosen = [n for n in cl_notes if n["host_fault_codes"]]
        how = "host fault code fallback (no single host stands out)"
    chosen.sort(key=lambda n: -n["attempts_5xx"])
    for n in cl_notes:
        n["verdict"] = "dropped: " + n["why"]
    if not chosen:
        return {"service": "", "version": "", "start": "", "failed_requests": 0,
                "notes": {"clock": offset, "clusters": cl_notes, "error": "no deploy cluster found"}}
    dc = chosen[0]
    dc["verdict"] = f"answer ({how})"
    cl = clusters[dc["index"]]
    rids_5xx = {a[1] for a in cl}
    first5xx = cl[0][0]

    # Service, host, process, version.
    vnote = {}
    if dc["qualifying_hosts"]:
        host = dc["qualifying_hosts"][0]
        service = next(s for s, hs in hosts_of.items() if host in hs)
        pids = Counter(p for r in rids_5xx for s, h, p, _ in hops.get(r, ()) if h == host)
        by_pid = {st[1]: st for st in startups.get(host, [])}
        latest = [st for st in startups.get(host, []) if st[0] <= first5xx]
        latest = latest[-1] if latest else None
        pid = pids.most_common(1)[0][0] if pids else None
        st = by_pid.get(pid) or latest
        version = st[2] if st else ""
        vnote = {
            "blamed_host": host, "pids_on_failing_lines": dict(pids), "process_pid": pid,
            "startup_line": f"{iso(st[0])} {host} pid={st[1]} version={st[2]} commit={st[3]}" if st else None,
            "startup_by": "pid of failing lines" if pid in by_pid else "latest startup before first 5xx",
            "latest_startup_before_first_5xx": (f"{iso(latest[0])} pid={latest[1]} version={latest[2]}"
                                                if latest else None),
            "agree": bool(st and latest and st == latest),
        }
    else:
        lines = [(s, h, p) for r in rids_5xx for s, h, p, c in hops.get(r, ()) if c in HOST_FAULT_CODES]
        service = Counter(s for s, _, _ in lines).most_common(1)[0][0]
        procs = Counter((h, p) for s, h, p in lines if s == service)
        by_version = Counter()
        for (h, p), n in procs.items():
            for st in startups.get(h, []):
                if st[1] == p:
                    by_version[st[2]] += n
        version = by_version.most_common(1)[0][0] if by_version else ""
        vnote = {"blamed_service": service, "fault_code_lines_by_process": {f"{h}:{p}": n for (h, p), n in procs.items()},
                 "versions_by_pid_match": dict(by_version)}

    # Start and count.
    failed = {a[2] for a in cl} - ok_keys
    t0 = min(a for a in cl if a[2] in failed)[0:2] if failed else None
    rescued = {a[2] for a in cl} & ok_keys
    by_key = defaultdict(list)
    for a in table:
        if a[2] in rescued:
            by_key[a[2]].append(a)
    # late rescue (notes only): the 200 finishes more than a minute after the 5xx before it (quick retries take seconds)
    late = {k for k, ks in by_key.items()
            if any(n[3] == 200 and p[3] >= 500 and n[0] - p[0] > 60 for p, n in zip(ks, ks[1:]))}

    return {
        "service": service,
        "version": version,
        "start": hhmm(t0[0]) if t0 else "",
        "failed_requests": len(failed),
        "notes": {
            "clock": {
                h: {"median_gateway_minus_partner_s": round(medians[h], 3), "shared_rids": len(diffs[h]),
                    "offset_subtracted_s": round(offset[h], 3), "wrong_clock": abs(medians[h]) > WRONG_CLOCK_S}
                for h in sorted(medians)
            },
            "address_map": {a: f"{s}/{h}" for a, (s, h) in sorted(addr_host.items())},
            "clusters": cl_notes,
            "version": vnote,
            "start": {"t0_true": iso(t0[0]) if t0 else None, "t0_rid": t0[1] if t0 else None},
            "deploys_seen": [f"{iso(t)} {h} pid={p} version={v}"
                             for t, h, p, v in sorted((t, h, p, v) for h, ls in startups.items() for t, p, v, _ in ls)],
            "counts": {
                "json_lines": json_lines, "gateway_lines": gw_lines, "gateway_unparsed": unparsed,
                "checkout_attempts": len(table), "checkout_keys": len({a[2] for a in table}),
                "rids_5xx_night": sum(a[3] >= 500 for a in table),
                "rids_5xx_cluster": len(cl),
                "failed_rids": sum(a[2] in failed for a in cl),
                "keys_any_5xx_cluster": len({a[2] for a in cl}),
                "keys_rescued": len(rescued), "keys_rescued_late": len(late),
                "failed_keys": len(failed), "declined_keys": len(declined_keys),
            },
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python solve.py <logs_dir>")
    print(json.dumps(solve_night(sys.argv[1]), indent=2))
