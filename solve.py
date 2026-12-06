"""Reference solver for "find the bad deploy", version 2. Reads one night of logs and nothing else.

Works like a careful on-call engineer (SPEC.next.md 9.2, with the AM2 chain that also covers expert
nights; one chain for every level, it is never told the level):
1. read every file (gunzip .gz). Clocks: for every (gateway host g, json host j) pair with >= 20 shared
   rids, d(g,j) = median(g printed finish - j printed line time). o_g = median over j of d(g,j); o_j =
   median over g of (o_g - d(g,j)). Beyond +-60 s is a wrong clock: subtract it from that host's times;
2. attempt table from checkout gateway lines (rid, idem, corrected finish, status, up, user agent),
   joined by rid to the auth/cart/payments json lines to learn which hosts each attempt went through;
3. candidate attempts: 5xx attempts of checkouts (idem) that never get 200, minus every checkout of a
   client (gateway user agent) that behaves like a broken integration: all of its failed checkouts sit
   in one window of at most 15 min, none of its checkouts in that window succeeds, its other checkouts
   succeed, and its failures hit both hosts of a service that writes an error code on them. Cluster the
   candidates by corrected finish, a gap of 10 min or more starts a new cluster;
4. purity across the cross table: in each cluster the bad host h is the auth/cart/payments host that
   (i) every candidate attempt of the cluster goes through, at least 25 of them, and (ii) for every other
   two host service whose host is known on every candidate attempt (cart and payments when the failing
   path reaches payments), both of its hosts o carry at least 12 of them (cell (o, h) of the cross
   table). So h is needed (no failure avoids it) and enough (it fails whichever host of the other
   service the attempt took). "The host with most failures" is not used: a freshly deployed host on
   the affine path carries most failures, but its sibling carries failures too. Clusters without such a
   host are dropped (an outage hits every host). If no cluster has one (both hosts of the service bad),
   fall back to the cluster carrying a host-level fault code;
5. version = the `starting` line of the process (host, pid) that wrote the bad host's lines on those
   failing attempts, cross checked against that host's latest `starting` before the cluster;
6. start = minute of the earliest corrected finish in that cluster;
7. failed_requests = checkouts in that cluster (each has a 5xx there and no 200 at any time).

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
WRONG_CLOCK_S = 60.0
MIN_SHARED_RIDS = 20
CLUSTER_GAP_S = 600.0
CLIENT_WINDOW_S = 900.0  # a client whose failures all sit in 15 min, with clean checkouts around them
# Step 4 (purity): every candidate of the cluster goes through the bad host (at least MIN_HOST_5XX), and
# each host of every other fully known service carries at least MIN_CELL of them.
MIN_HOST_5XX = 25
MIN_CELL = 12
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
    startups: dict[str, list[tuple[float, int, str, str]]] = defaultdict(list)  # host -> [(t, pid, version, commit)]
    hosts_of: dict[str, set[str]] = defaultdict(set)
    hops: dict[str, list[tuple[str, str, int, str | None]]] = defaultdict(list)  # rid -> [(svc, host, pid, code)]
    seen_at: dict[str, list[tuple[str, float]]] = defaultdict(list)  # rid -> [(json host, printed time)]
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
                if "version" in o and msg.startswith("starting "):
                    startups[host].append((ts(o["time"]), o["pid"], o["version"], o.get("commit", "")))
                if rid:
                    seen_at[rid].append((host, ts(o["time"])))
                    if o["service"] in ROUTED:
                        hops[rid].append((o["service"], host, o["pid"], o.get("error_code")))

    # Pass 2: gateway access lines.
    diffs: dict[tuple[str, str], list[float]] = defaultdict(list)  # (gw, json host) -> gw printed - json printed
    addr_votes: dict[str, Counter] = defaultdict(Counter)  # up address -> (svc, host) seen on the same rid
    addr_svc: dict[str, Counter] = defaultdict(Counter)  # up address -> svc seen on the same rid
    attempts = []  # [rid, key, gw host, printed finish, status, up address, user agent]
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
            for j, tj in seen_at.get(rid, ()):
                diffs[host, j].append(t - tj)
            addr = None if up == "-" else up.rsplit(":", 1)[0]
            if addr and rid in hops:
                seen = {(s, h) for s, h, _, _ in hops[rid] if s in ("auth", "cart")}
                addr_svc[addr].update({s for s, _ in seen})
                addr_votes[addr].update(seen)
            if (m[3], m[4]) == CHECKOUT:
                attempts.append((rid, m[10] or rid, host, t, int(m[5]), addr, m[8]))

    # Clocks: per pair median, gateway offset = median over json hosts (one skewed json host cannot move
    # it), json offset = median over gateways after correcting them. The normal hop latency (median over
    # sane gateways) is taken off a wrong gateway clock so only the skew is subtracted.
    d = {p: statistics.median(v) for p, v in diffs.items() if len(v) >= MIN_SHARED_RIDS}
    gws = sorted({g for g, _ in d})
    o_g = {g: statistics.median(x for (g2, _), x in d.items() if g2 == g) for g in gws}
    sane = [x for x in o_g.values() if abs(x) <= WRONG_CLOCK_S]
    latency = statistics.median(sane) if sane else 0.0
    offset = {g: (x - latency if abs(x) > WRONG_CLOCK_S else 0.0) for g, x in o_g.items()}
    o_j = {}
    for j in sorted({j for _, j in d}):
        o_j[j] = statistics.median(offset[g] + latency - x for (g, j2), x in d.items() if j2 == j)
        offset[j] = o_j[j] if abs(o_j[j]) > WRONG_CLOCK_S else 0.0
    for h, sts in startups.items():
        startups[h] = sorted((t - offset.get(h, 0.0), *rest) for t, *rest in sts)

    # Address -> host, learned: on rids whose gateway `up` is A, the host at A logs every time its
    # service logs (purity 1), while the other services' lines spread over their hosts.
    addr_host: dict[str, tuple[str, str]] = {}
    for addr, votes in addr_votes.items():
        (s, h), n = max(votes.items(), key=lambda kv: (kv[1] / addr_svc[addr][kv[0][0]], kv[1]))
        if n >= 3 and n / addr_svc[addr][s] >= ADDR_PURITY:
            addr_host[addr] = (s, h)

    # Attempt table: corrected finish, routing.
    table = []  # (finish, rid, key, status, route {svc: host}, gw host, user agent)
    for rid, key, gw, t, status, addr, ua in attempts:
        route = {}
        if addr in addr_host:
            s, h = addr_host[addr]
            route[s] = h
        for s, h, _, _ in hops.get(rid, ()):
            route.setdefault(s, h)
        table.append((t - offset.get(gw, 0.0), rid, key, status, route, gw, ua))
    table.sort(key=lambda a: a[0])
    ok_keys = {a[2] for a in table if a[3] == 200}
    declined_keys = {a[2] for a in table if a[3] == 402}
    failed_all = {a[2] for a in table if a[3] >= 500} - ok_keys

    # Step 3: a client (user agent) is a broken integration when its failed checkouts all sit in one
    # window of at most 15 min, none of its checkouts in that window succeeds, it succeeds elsewhere, and
    # its failures hit both hosts of a service that writes an error code on them.
    by_ua = defaultdict(list)
    for a in table:
        by_ua[a[6]].append(a)
    clients, broken = {}, set()
    for ua, atts in by_ua.items():
        fa = [a for a in atts if a[2] in failed_all and a[3] >= 500]
        if not fa:
            continue
        lo, hi = fa[0][0], fa[-1][0]
        ok_in = sum(1 for a in atts if a[3] == 200 and lo <= a[0] <= hi)
        ok_out = sum(1 for a in atts if a[3] == 200) - ok_in
        code_hosts = {(s, h) for a in fa for s, h, _, c in hops.get(a[1], ()) if c}
        both = sorted(s for s in hosts_of if len(hosts_of[s]) == 2 and all((s, h) in code_hosts for h in hosts_of[s]))
        is_broken = hi - lo <= CLIENT_WINDOW_S and ok_in == 0 and ok_out > 0 and bool(both)
        clients[ua] = {"failed_checkouts": len({a[2] for a in fa}), "window": [iso(lo), iso(hi)],
                       "ok_in_window": ok_in, "ok_elsewhere": ok_out, "both_hosts_of": both, "excluded": is_broken}
        if is_broken:
            broken.add(ua)
    excluded_keys = {a[2] for a in table if a[6] in broken}
    cand = [a for a in table if a[3] >= 500 and a[2] in failed_all - excluded_keys]
    cand_keys = failed_all - excluded_keys

    # Clusters of candidate attempts.
    clusters: list[list] = []
    for a in cand:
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
        for a in cl:
            for s, h in a[4].items():
                n5xx[h] += 1
        hosts = sorted(h for s in ROUTED for h in hosts_of.get(s, ()))
        # services whose host is known on every candidate attempt (two hosts each): the cross table's axes
        known = [s for s in ROUTED if len(hosts_of.get(s, ())) == 2 and all(s in a[4] for a in cl)]
        svc_of = {h: s for s in known for h in hosts_of[s]}
        qual = [h for h in hosts
                if h in svc_of and n5xx[h] == len(cl) >= MIN_HOST_5XX
                and all(n5xx[o] >= MIN_CELL for s2 in known if s2 != svc_of[h] for o in hosts_of[s2])]
        # cross table (notes): cells of the known services' hosts over the span, failed = candidates, ok = 200s
        cross = Counter()
        if len(known) == 2:
            for a in table:
                if first <= a[0] <= last and all(s in a[4] for s in known) and (a[3] == 200 or a[3] >= 500):
                    cell = " x ".join(a[4][s] for s in known)
                    cross[cell, "failed"] += a[3] >= 500 and a[2] in cand_keys
                    cross[cell, "ok"] += a[3] == 200
        codes = Counter(c for a in cl for s, _, _, c in hops.get(a[1], ()) if c in HOST_FAULT_CODES)
        why = (f"host {qual[0]}: all {len(cl)} failed attempts go through it, and each host of "
               f"{[s for s in known if s != svc_of[qual[0]]] or 'no other fully known service'} carries "
               f"{[n5xx[o] for s in known if s != svc_of[qual[0]] for o in sorted(hosts_of[s])]} of them"
               if qual else "no host is on every failed attempt with failures under both hosts of the other service")
        cl_notes.append({
            "index": i, "first": iso(first), "last": iso(last), "attempts_5xx": len(cl),
            "failed_keys": len({a[2] for a in cl}),
            "hosts": {h: {"routed": routed[h], "5xx": n5xx[h]} for h in hosts},
            "cross_table": {f"{c} {k}": v for (c, k), v in sorted(cross.items())},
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
                "notes": {"clock": offset, "clients": clients, "clusters": cl_notes, "error": "no deploy cluster found"}}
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

    # Start and count: every candidate's checkout already has no 200 anywhere in the night.
    failed = {a[2] for a in cl}
    t0 = cl[0]
    rescued = {a[2] for a in table if a[3] >= 500 and cl[0][0] <= a[0] <= cl[-1][0]} & ok_keys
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
        "start": hhmm(t0[0]),
        "failed_requests": len(failed),
        "notes": {
            "clock": {
                h: {"offset_measured_s": round(o_g.get(h, o_j.get(h, 0.0)), 3), "offset_subtracted_s": round(offset[h], 3),
                    "wrong_clock": offset[h] != 0.0}
                for h in sorted(offset)
            },
            "address_map": {a: f"{s}/{h}" for a, (s, h) in sorted(addr_host.items())},
            "clients": clients,
            "clusters": cl_notes,
            "version": vnote,
            "start": {"t0_true": iso(t0[0]), "t0_rid": t0[1]},
            "deploys_seen": [f"{iso(t)} {h} pid={p} version={v}"
                             for t, h, p, v in sorted((t, h, p, v) for h, ls in startups.items() for t, p, v, _ in ls)],
            "counts": {
                "json_lines": json_lines, "gateway_lines": gw_lines, "gateway_unparsed": unparsed,
                "checkout_attempts": len(table), "checkout_keys": len({a[2] for a in table}),
                "rids_5xx_night": sum(a[3] >= 500 for a in table),
                "failed_keys_night": len(failed_all), "excluded_client_keys": len(excluded_keys & failed_all),
                "rids_5xx_cluster": len(cl),
                "keys_rescued_in_cluster_span": len(rescued), "keys_rescued_late": len(late),
                "failed_keys": len(failed), "declined_keys": len(declined_keys),
            },
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python solve.py <logs_dir>")
    print(json.dumps(solve_night(sys.argv[1]), indent=2))
