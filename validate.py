"""Validator for "find the bad deploy": generate nights, lint them, check SPEC section 7.

    python validate.py --seeds 0-11 --levels easy,medium,hard [--json out.json]

Per night: generate twice in a child process (determinism, seconds, peak RSS), lint every
line, check guarantees G1..G12 and the trap on/off story rules (SPEC 4, 5.3, 5.4, 6.x) from the logs plus the key, recompute the simple lures
straight from the logs, and run solve.py through grader.py. At most 2 nights on disk at a
time, in temp dirs under /tmp, removed after. Exit code 1 if any hard check fails.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from grader import grade_answer
from solve import hhmm, solve_night, ts

ROOT = Path(__file__).resolve().parent
HOSTS = {
    "gateway": ["gw-01", "gw-02"], "auth": ["auth-01", "auth-02"], "cart": ["cart-01", "cart-02"],
    "payments": ["payments-01", "payments-02"], "search": ["search-01", "search-02"], "notify": ["notify-01"],
}
POOL_MAX = {"auth": 16, "cart": 30, "payments": 20, "search": 24, "notify": 8}
CULPRIT_CODES = {"DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"}
BG = None  # background line: no rid, no status
ANY = set(POOL_MAX)
# code -> (level, services, logger, allowed statuses; BG = background)
CODES = {
    "DB_POOL_TIMEOUT": ("error", {"auth", "cart", "payments"}, "db.pool", {503}),
    "TOKEN_VERIFY_FAILED": ("error", {"auth"}, "token", {500}),
    "CART_DECODE_FAILED": ("error", {"cart"}, "cart.store", {500}),
    "PSP_AUTH_FAILED": ("error", {"payments"}, "client.psp", {502}),
    "UPSTREAM_TIMEOUT": ("error", {"cart"}, "client.payments", {504}),
    "UPSTREAM_ERROR": ("error", {"cart"}, "client.payments", {502}),
    "CARD_DECLINED": ("warn", {"payments"}, "http", {402}),
    "TOKEN_CACHE_TIMEOUT": ("warn", {"auth"}, "token.cache", {200}),
    "LOGIN_RATE_LIMITED": ("warn", {"auth"}, "http", {429}),
    "CART_ITEM_STALE": ("warn", {"cart"}, "cart.store", {200}),
    "PSP_SLOW": ("warn", {"payments"}, "client.psp", {200}),
    "SMTP_SLOW": ("warn", {"notify"}, "smtp", {451}),
    "SLOW_QUERY": ("warn", {"search"}, "query", {200}),
    "QUERY_TIMEOUT": ("error", {"search"}, "query", {503}),
    "INDEX_SYNC_FAILED": ("error", {"search"}, "index", {BG}),
    "SHARD_COLD": ("warn", {"search"}, "index", {200, BG}),
    "CACHE_MISS_HIGH": ("warn", {"search"}, "cache", {BG}),
    "WARMUP_SLOW": ("warn", ANY, "main", {BG}),
    "TOKEN_CACHE_COLD": ("warn", {"auth"}, "token.cache", {200}),
    "JWKS_REFRESH_FAILED": ("error", {"auth"}, "token", {BG}),
    "PRICE_CACHE_COLD": ("warn", {"cart"}, "cart.store", {200}),
    "PRICE_SYNC_FAILED": ("error", {"cart"}, "cart.sync", {BG}),
    "PSP_CONN_RESET": ("warn", {"payments"}, "client.psp", {200}),
    "FX_RATES_SYNC_FAILED": ("error", {"payments"}, "fx", {BG}),
    "TEMPLATE_CACHE_COLD": ("warn", {"notify"}, "templates", {202}),
    "TEMPLATE_SYNC_FAILED": ("error", {"notify"}, "templates", {BG}),
}
OK_LINES = {  # (service, op pattern) -> (msg, status)
    ("payments", r"POST /charge"): ("charge captured", 200),
    ("notify", r"POST /v1/receipts"): ("receipt queued", 202),
    ("search", r"GET /v1/search"): ("search served", 200),
    ("search", r"GET /v1/products/(\{id\}|\d{6})"): ("product served", 200),
}
BASE_KEYS = ["time", "level", "service", "host", "pid", "logger", "msg"]
TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z"
GW = re.compile(
    rf'^(\d{{1,3}}(?:\.\d{{1,3}}){{3}}) - - \[({TIME})\] "([A-Z]+) (\S+) HTTP/1\.1" (\d{{3}}) (\d+) '
    r'"([^"]*)" "([^"]*)" rid=([0-9a-f]{16}) rt=(\d+\.\d{3}) urt=(-|\d+\.\d{3}) up=(-|10\.0\.\d+\.\d+:8080)$'
)
GW_PATHS = [  # (method, path regex, allowed statuses)
    ("GET", r"/api/v1/search\?q=[^\s\"]+", {200, 503}),
    ("GET", r"/api/v1/products/\d{6}", {200}),
    ("GET", r"/api/v1/cart", {200}),
    ("POST", r"/api/v1/cart/items", {200}),
    ("POST", r"/api/v1/login", {200, 401, 429}),
    ("POST", r"/api/v1/checkout", {200, 402, 500, 502, 503, 504}),
]
BOT_PATHS = {"/.env", "/wp-login.php", "/.git/config", "/admin/config.php", "/phpmyadmin/",
             "/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php"}
BYTES = {402: 143, 404: 153, 401: 61, 429: 72, 500: 96, 502: 112, 503: 104, 504: 98}
LEAKS = ["seed", "trap", "culprit", "innocent", "lure", "answer", "bad deploy", "incident"]
# G9: whole words (plural too), case insensitive, so "failure" does not trip "lure".
LEAK_RE = re.compile(r"\b(" + "|".join(LEAKS) + r")s?\b", re.I)
FILE_NAME = re.compile(r"^(.+?)\.log(?:\.(\d+))?(\.gz)?$")
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
LURE_FIELD = {"service": "service", "version": "version", "version_first": "version", "version_last": "version",
              "start": "start", "failed_requests": "failed_requests", "failed_requests_lines": "failed_requests"}
CHILD = (
    "import json,resource,sys,time; sys.path.insert(0,sys.argv[4]); import generate; t=time.time(); "
    "k=generate.generate_night(int(sys.argv[1]),sys.argv[2],sys.argv[3]); "
    "print(json.dumps({'key':k,'secs':time.time()-t,'rss_mb':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024}))"
)


def mdiff(a: str, b: str) -> int:
    """Minutes between two "HH:MM", wrapping midnight. 9999 if unparseable."""
    try:
        d = abs((int(a[:2]) * 60 + int(a[3:5])) - (int(b[:2]) * 60 + int(b[3:5]))) % 1440
    except (TypeError, ValueError):
        return 9999
    return min(d, 1440 - d)


def grade(ans: dict, key: dict) -> float:
    return grade_answer(json.dumps(ans), key)["reward"]


def generate(seed: int, level: str, out: Path) -> dict:
    p = subprocess.run([sys.executable, "-c", CHILD, str(seed), level, str(out), str(ROOT)],
                       capture_output=True, text=True, cwd=ROOT)
    if p.returncode:
        raise RuntimeError(f"generate_night({seed}, {level!r}) failed:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


class Lint:
    def __init__(self):
        self.kinds: Counter = Counter()
        self.examples: dict[str, str] = {}

    def __call__(self, kind: str, where: str):
        self.kinds[kind] += 1
        self.examples.setdefault(kind, where[:300])


def check_json(o: dict, raw: str, svc: str, host: str, lint: Lint, where: str):
    keys = list(o)
    if keys[:7] != BASE_KEYS:
        return lint("json base keys/order", where)
    if json.dumps(o, separators=(",", ":"), ensure_ascii=False) != raw:
        lint("json not compact dumps form", where)
    if o["service"] != svc or o["host"] != host:
        lint("service/host differ from path", where)
    if not re.fullmatch(TIME, str(o["time"])):
        lint("bad time format", where)
    if not (isinstance(o["pid"], int) and 1000 <= o["pid"] <= 99999):
        lint("pid not 4-5 digits", where)
    if o["level"] not in ("info", "warn", "error"):
        lint("bad level", where)
    extra, msg, code = keys[7:], o["msg"], o.get("error_code")
    if "event" in o:
        lint("event field", where)
    if "attempt" in o and "rid" not in o:
        lint("attempt without rid", where)
    if "version" in o and not msg.startswith("starting "):
        lint("version off startup 1", where)
    if "rid" in o:
        if not re.fullmatch(r"[0-9a-f]{16}", str(o["rid"])):
            lint("bad rid", where)
        if o.get("attempt") not in (1, 2, 3):
            lint("attempt not 1..3", where)
        if svc == "search" and o.get("attempt") != 1:
            lint("search attempt != 1", where)
        if not isinstance(o.get("dur_ms"), float) or round(o["dur_ms"], 1) != o["dur_ms"]:
            lint("dur_ms not 1-decimal float", where)
        if code is None:
            if extra != ["rid", "attempt", "op", "status", "dur_ms"] or o["level"] != "info" or o["logger"] != "http":
                return lint("request ok line shape", where)
            for (s, op), (m, st) in OK_LINES.items():
                if s == svc and re.fullmatch(op, str(o["op"])):
                    if (msg, o["status"]) != (m, st):
                        lint("request ok msg/status", where)
                    break
            else:
                lint(f"ok request line on {svc}", where)
        else:
            want = ["rid", "attempt", "op", "status", "dur_ms"] + (["peer"] if "peer" in o else []) + ["err", "error_code"]
            if extra != want:
                lint("request problem line shape", where)
            check_code(o, code, svc, o.get("status"), lint, where)
    elif code is not None:
        if extra != (["peer"] if "peer" in o else []) + ["err", "error_code"]:
            lint("background problem line shape", where)
        check_code(o, code, svc, BG, lint, where)
    elif o["logger"] == "health" and msg == "heartbeat":
        if extra != ["uptime_s", "inflight", "pool_active", "pool_idle"]:
            lint("heartbeat shape", where)
        elif o["pool_active"] + o["pool_idle"] != POOL_MAX[svc]:
            lint("heartbeat pool sum != max", where)
    elif re.fullmatch(r"received SIGTERM, draining \d+ inflight requests", msg) and o["logger"] == "main":
        if extra:
            lint("shutdown shape", where)
    elif msg == f"starting {svc}" and o["logger"] == "main":
        if extra != ["version", "commit"] or not VERSION.match(str(o["version"])) \
                or not re.fullmatch(r"[0-9a-f]{7}", str(o["commit"])):
            lint("startup 1 shape", where)
    elif msg == f"db pool ready, max={POOL_MAX[svc]} min_idle=2" and o["logger"] == "db.pool":
        if extra:
            lint("startup 2 shape", where)
    elif msg == "listening on :8080" and o["logger"] == "http":
        if extra:
            lint("startup 3 shape", where)
    elif re.fullmatch(r"config reloaded, [a-z_.0-9]+=false", msg) and o["logger"] == "config":
        if extra:
            lint("config reload shape", where)
    else:
        lint("unknown json line type", where)
    if o["level"] == "info" and code is not None:
        lint("info line with error_code", where)


def check_code(o, code, svc, status, lint, where):
    if code not in CODES:
        return lint("unknown error_code", where)
    level, services, logger, statuses = CODES[code]
    if o["level"] != level or svc not in services or o["logger"] != logger:
        lint(f"{code} level/service/logger", where)
    if status not in statuses:
        lint(f"{code} status/background", where)


def check_gateway(m, lint: Lint, where: str):
    method, path, status, nbytes, ref, ua = m[3], m[4], int(m[5]), int(m[6]), m[7], m[8]
    rt, urt, up = m[10], m[11], m[12]
    if status == 404:
        if path not in BOT_PATHS or up != "-" or urt != "-" or rt != "0.000" or ref != "-":
            lint("bot line shape", where)
    else:
        for meth, pat, statuses in GW_PATHS:
            if meth == method and re.fullmatch(pat, path):
                if status not in statuses:
                    lint(f"status {status} on {pat}", where)
                break
        else:
            lint("unknown gateway path", where)
        if up == "-" or urt == "-":
            lint("non-bot line without upstream", where)
        if ua.startswith("ShopApp/"):
            if ref != "-":
                lint("app UA with referer", where)
        elif ua.startswith("Mozilla/"):
            want = "https://shop.example.in/cart" if path == "/api/v1/checkout" else "https://shop.example.in/"
            if ref != want:
                lint("web UA referer", where)
        else:
            lint("unknown non-bot UA", where)
    if status == 200:
        lo, hi = (480, 540) if path == "/api/v1/checkout" else (200, 9000)
        if not lo <= nbytes <= hi:
            lint("200 bytes out of range", where)
    elif BYTES.get(status) != nbytes:
        lint(f"bytes for {status}", where)


def scan(logs: Path, key: dict) -> tuple[dict, Lint]:
    """One streaming pass over logs/: lint plus the facts the guarantee checks need."""
    lint = Lint()
    wc = key.get("wrong_clock") or {}
    offset = {wc["host"]: wc["offset_ms"] / 1000} if wc else {}
    t0_true = ts(key["culprit"]["t0"]) if key.get("culprit", {}).get("t0") else None
    f = {"checkouts": defaultdict(list), "lines": Counter(), "warn_err": Counter(), "startups": [],
         "culprit_err": [], "first_error": {}, "cart_upstream": [], "ua_versions": set(),
         "json_rids_near_t0": set(), "g8_rids": set(), "non_checkout_5xx_bad": 0, "leaks": Counter(),
         "leaks_substring": Counter(), "max_attempt": 0, "reloads": []}
    if sorted(d.name for d in logs.iterdir()) != sorted(HOSTS):
        lint("service dirs != the 6 services", str(sorted(p.name for p in logs.iterdir())))
    for svc in [s for s in HOSTS if s != "gateway"] + ["gateway"]:
        by_host = defaultdict(dict)
        for p in sorted((logs / svc).iterdir()) if (logs / svc).is_dir() else []:
            m = FILE_NAME.match(p.name)
            if not p.is_file() or not m or m[1] not in HOSTS[svc]:
                lint("unexpected file under logs/", str(p))
                continue
            k = int(m[2] or 0)
            if (k >= 2) != bool(m[3]) or (m[2] is not None and k == 0):
                lint("rotation: .log.1 plain, .log.2+ gz", str(p))
            by_host[m[1]][k] = p
        for host in HOSTS[svc]:
            files = by_host.get(host, {})
            if sorted(files) != list(range(len(files))) or not files:
                lint("rotation: missing/non-contiguous files", f"{svc}/{host}: {sorted(files)}")
            hours = {}
            for k, p in sorted(files.items()):
                hours[k] = scan_file(p, svc, host, k, f, lint, offset, t0_true)
            if hours and 0 in hours and hours[0] is not None:
                h0 = ts(hours[0] + ":00:00.000Z")
                for k, hr in hours.items():
                    if hr is None or ts(hr + ":00:00.000Z") != h0 - 3600 * k:
                        lint("rotation: file hour != .log hour - k", f"{svc}/{host}.log.{k} hour {hr}")
    return f, lint


def scan_file(p: Path, svc, host, k, f, lint: Lint, offset, t0_true):
    raw = p.read_bytes()
    if p.name.endswith(".gz"):
        data = gzip.decompress(raw)
        if gzip.compress(data, compresslevel=6, mtime=0) != raw:
            lint("gz not byte-reproducible (level 6, mtime 0)", str(p))
    else:
        data = raw
    text = data.decode("utf-8")
    if text and not text.endswith("\n") or "\r" in text:
        lint("line endings", str(p))
    if LEAK_RE.search(str(p.relative_to(p.parents[1]))):
        f["leaks"][str(p)] += 1
    hour, prev, gz = None, "", p.name.endswith(".gz")
    for i, line in enumerate(text.splitlines()):
        where = f"{p.name}:{i + 1}: {line}"
        for w in LEAK_RE.findall(line):
            f["leaks"][w.lower()] += 1
        low = line.lower()  # info only: what the old plain-substring reading would have flagged
        for w in LEAKS:
            if w in low:
                f["leaks_substring"][w] += 1
        f["lines"][svc] += 1
        if svc == "gateway":
            m = GW.match(line)
            if not m:
                lint("gateway line shape", where)
                continue
            check_gateway(m, lint, where)
            t_str, rid, status = m[2], m[9], int(m[5])
            t = ts(t_str)
            f["ua_versions"].update(re.findall(r"\d+(?:\.\d+)+", m[8]))
            if (m[3], m[4]) == ("POST", "/api/v1/checkout"):
                f["checkouts"][rid].append((t, host, status, float(m[10]), gz))
            elif status >= 500 and not (status == 503 and m[4].startswith("/api/v1/search")):
                f["non_checkout_5xx_bad"] += 1
            if host in offset and t0_true and abs(t - offset[host] - t0_true) <= 1800 \
                    and rid in f["json_rids_near_t0"]:
                f["g8_rids"].add(rid)
        else:
            try:
                o = json.loads(line)
            except ValueError:
                lint("json line does not parse", where)
                continue
            check_json(o, line, svc, host, lint, where)
            t_str = str(o.get("time", ""))
            try:
                t = ts(t_str)
            except ValueError:
                continue
            lvl, code, rid = o.get("level"), o.get("error_code"), o.get("rid")
            if lvl in ("warn", "error"):
                f["warn_err"][svc] += 1
            if lvl == "error" and (svc not in f["first_error"] or t < f["first_error"][svc][0]):
                f["first_error"][svc] = (t, line)
            if "version" in o:
                f["startups"].append((t, svc, host, o.get("pid"), str(o["version"])))
            if o.get("logger") == "config":
                f["reloads"].append((t, svc, host))
            if rid:
                f["max_attempt"] = max(f["max_attempt"], o.get("attempt") or 0)
            if code in CULPRIT_CODES:
                f["culprit_err"].append((t, svc, rid, line))
            if code in ("UPSTREAM_TIMEOUT", "UPSTREAM_ERROR"):
                f["cart_upstream"].append(t)
            if rid and t0_true and abs(t - t0_true) <= 3600:
                f["json_rids_near_t0"].add(rid)
        if t_str < prev:
            lint("time order inside file", where)
        prev = t_str
        hr = t_str[:13]
        if hour is None:
            hour = hr
        elif hr != hour:
            lint("file spans more than one printed hour", where)
    return hour


def check_night(seed: int, level: str, tmp: Path) -> dict:
    row = {"seed": seed, "level": level, "fails": [], "info": {}}
    fail = row["fails"].append
    a, b = tmp / "a", tmp / "b"
    ga = generate(seed, level, a)
    key = ga["key"]
    row.update(traps=key.get("traps", []), gen_s=round(ga["secs"], 2), rss_mb=round(ga["rss_mb"]),
               key={k: key.get(k) for k in ("service", "version", "start", "failed_requests")},
               story={"mode": key.get("culprit", {}).get("mode"), "end": key.get("culprit", {}).get("end"),
                      "innocent": (key.get("innocent") or {}).get("service"), "redraws": key.get("redraws")})
    logs = a / "logs"
    # G1 determinism
    gb = generate(seed, level, b)
    if tree_hash(logs) != tree_hash(b / "logs") or gb["key"] != key:
        fail("G1 determinism: logs or key differ between two runs")
    shutil.rmtree(b, ignore_errors=True)
    if any(p.name == "answer.json" for p in logs.rglob("*")):
        fail("G9 key under logs/")
    # G12 solver
    ans = solve_night(logs)
    row["solver"] = {k: ans[k] for k in ("service", "version", "start", "failed_requests")}
    row["reward"] = grade(row["solver"], key)
    row["solver_notes"] = ans["notes"]
    if row["reward"] != 1.0:
        fail(f"G12 solver reward {row['reward']}: solver {row['solver']} key {row['key']}")
    # lint + facts
    f, lint = scan(logs, key)
    row["lint"] = {k: {"n": n, "example": lint.examples[k]} for k, n in lint.kinds.items()}
    for k, n in lint.kinds.items():
        fail(f"lint {k} x{n}: {lint.examples[k][:160]}")
    total = sum(f["lines"].values())
    row["lines"] = total
    # G2 size / time / memory
    if not 150_000 <= total <= 250_000:
        fail(f"G2 total lines {total} not in 150k..250k")
    if ga["secs"] >= 30 or ga["rss_mb"] >= 500:
        fail(f"G2 generation {ga['secs']:.1f}s / {ga['rss_mb']:.0f}MB over 30s / 500MB")
    # failed set from the logs
    wc = key.get("wrong_clock") or {}
    off = {wc["host"]: wc["offset_ms"] / 1000} if wc else {}
    co = f["checkouts"]
    failed = {r for r, ls in co.items() if all(s >= 500 for _, _, s, _, _ in ls)}
    any5 = {r for r, ls in co.items() if any(s >= 500 for _, _, s, _, _ in ls)}
    declined = {r for r, ls in co.items() if any(s == 402 for _, _, s, _, _ in ls)}
    lines5 = [(t, h, r, rt, gz) for r, ls in co.items() for t, h, s, rt, gz in ls if s >= 500]
    if key.get("failed_rids") is not None and sorted(failed) != key["failed_rids"]:
        fail(f"key failed_rids != logs ({len(key['failed_rids'])} vs {len(failed)})")
    if len(failed) != key["failed_requests"]:
        fail(f"key failed_requests {key['failed_requests']} != logs {len(failed)}")
    # G3
    if not 120 <= key["failed_requests"] <= 800:
        fail(f"G3 failed_requests {key['failed_requests']} not in 120..800")
    # G4 fairness of start
    start, svc = key["start"], key["service"]
    readings = {}
    if lines5:
        readings["b_any_5xx_corrected"] = hhmm(min(t - off.get(h, 0) for t, h, _, _, _ in lines5))
        readings["e_any_5xx_arrival"] = hhmm(min(t - off.get(h, 0) - rt for t, h, _, rt, _ in lines5))
    readings["a_key_t0"] = hhmm(ts(key["culprit"]["t0"])) if key.get("culprit", {}).get("t0") else None
    if svc in f["first_error"]:
        readings["c_first_culprit_error"] = hhmm(f["first_error"][svc][0])
    if svc == "payments" and f["cart_upstream"]:
        readings["d_first_cart_upstream"] = hhmm(min(f["cart_upstream"]))
    row["info"]["g4"] = readings
    for name, v in readings.items():
        if mdiff(v, start) > 1:
            fail(f"G4 {name} {v} vs key {start}")
    # G11 story
    culprit_rids = Counter(r for _, s, r, _ in f["culprit_err"] if s == svc)
    if Counter(r for _, _, r, _, _ in lines5) != culprit_rids:
        fail("G11 5xx checkout lines per rid != culprit-code error lines per rid")
    if any(s != svc for _, s, _, _ in f["culprit_err"]):
        fail("G11 culprit codes on a non-culprit service")
    if declined & any5:
        fail(f"G11 {len(declined & any5)} rids mix 402 and 5xx")
    if any(len(co[r]) != 1 for r in declined):
        fail("G11 a 402 rid was retried")
    if f["non_checkout_5xx_bad"]:
        fail(f"G11 {f['non_checkout_5xx_bad']} non-checkout 5xx outside search 503")
    if svc in f["first_error"] and json.loads(f["first_error"][svc][1]).get("error_code") not in CULPRIT_CODES:
        fail(f"G11 early warning: culprit's first error line is not a culprit code: {f['first_error'][svc][1][:160]}")
    if f["culprit_err"]:
        first = min(f["culprit_err"], key=lambda c: c[0])
        if first[2] not in failed:
            fail(f"G11 first affected attempt's rid {first[2]} is not failed")
    # G7 gz evidence
    if failed:
        t0_line = min((t - off.get(h, 0), gz) for r in failed for t, h, _, _, gz in co[r])
        if not t0_line[1]:
            fail("G7 gateway line at T0 not in a .gz file")
        gz_only = sum(all(gz for *_, gz in co[r]) for r in failed)
        row["info"]["failed_rids_gz_only"] = gz_only
        if gz_only < 0.1 * len(failed):
            fail(f"G7 only {gz_only}/{len(failed)} failed rids all in .gz")
    # G8 clock discoverable
    if "wrong_clock" in row["traps"]:
        row["info"]["g8_shared_rids"] = len(f["g8_rids"])
        if len(f["g8_rids"]) < 50:
            fail(f"G8 only {len(f['g8_rids'])} shared rids near T0 on the skewed gateway")
    # G9 leaks
    if f["leaks"]:
        fail(f"G9 leak words under logs/: {dict(f['leaks'])}")
    row["info"]["g9_substring_hits"] = dict(f["leaks_substring"])
    # G10 versions
    seen = defaultdict(set)
    for _, s, _, _, v in f["startups"]:
        seen[v].add(s)
    for v, ss in seen.items():
        m = VERSION.match(v)
        if len(ss) > 1:
            fail(f"G10 version {v} on {sorted(ss)}")
        if not m or not (1 <= int(m[1]) <= 6 and 3 <= int(m[2]) <= 20):
            fail(f"G10 version {v} outside majors 1-6 / minors 3-20")
        if v in f["ua_versions"]:
            fail(f"G10 version {v} equals a UA version")
    lures = row["lures"] = key.get("lures", {})
    end_min = int(key["window"]["end"][14:16]) if key.get("window") else -1
    if not 10 <= end_min <= 50:
        fail(f"story 4: window end minute {end_min} not in 10..50")
    # Trap on/off story (SPEC 5.3, 5.4, 6.1 to 6.5), from the logs plus key T0
    traps, t0 = row["traps"], ts(key["culprit"]["t0"])
    culprit_starts = sorted((t, v) for t, s, _, _, v in f["startups"] if s == svc)
    bad_starts = [t for t, v in culprit_starts if v == key["version"]]
    td = min(bad_starts) if bad_starts else None
    if td is None:
        fail(f"story: no startup of key version {key['version']} on {svc}")
    else:
        row["info"]["t0_minus_td_s"] = round(t0 - td)
        if "slow_burn" in traps and t0 - td < 420:
            fail(f"story 6.5: slow_burn on but T0 - T_d = {t0 - td:.0f}s < 420")
        if "slow_burn" not in traps and t0 - td > 180:
            fail(f"story 6.5: slow_burn off but T0 - T_d = {t0 - td:.0f}s > 180")
    if "two_versions" in traps:
        if not culprit_starts or culprit_starts[0][1] == key["version"] or len({v for _, v in culprit_starts}) < 2:
            fail(f"story 6.4: two_versions on but culprit startups {[v for _, v in culprit_starts]}")
    else:
        if {v for _, v in culprit_starts} != {key["version"]}:
            fail(f"story 6.4: two_versions off but culprit startups {[v for _, v in culprit_starts]}")
        if {h for _, s, h in f["reloads"] if s == svc} != set(HOSTS[svc]):
            fail("story 5.3: kill_switch end without a config reload on every culprit host")
    inn_svc = lures.get("innocent_deploy", {}).get("service")
    near = sorted({s for t, s, *_ in f["startups"] if s not in (svc, inn_svc)
                   and (abs(t - t0) < 3600 or (td is not None and abs(t - td) < 3600))})
    if near:
        fail(f"story 5.4/6.1: non-culprit, non-innocent deploy within 60 min of T0 or T_d: {near}")
    if "retries" not in traps and (f["max_attempt"] > 1 or any(len(co[r]) != 1 for r in failed)):
        fail("story 6.2: retries off but an attempt > 1 or a failed rid with several gateway lines")
    if "wrong_clock" in traps and not -420_000 <= (key.get("wrong_clock") or {}).get("offset_ms", 0) <= -200_000:
        fail(f"story 3.4: wrong clock offset {key.get('wrong_clock')} outside -420000..-200000 ms")
    # Cross checks: lures recomputed from the logs
    nongz = defaultdict(list)
    for r, ls in co.items():
        for t, h, s, _, gz in ls:
            if not gz:
                nongz[r].append((t - off.get(h, 0), s))
    nongz_failed = {r: ls for r, ls in nongz.items() if all(s >= 500 for _, s in ls)}
    loud = f["warn_err"].most_common()
    logs_lures = {
        ("retries", "failed_requests"): len(any5),
        ("retries", "failed_requests_lines"): len(lines5),
        ("card_declined", "failed_requests"): len(failed) + len(declined),
        ("wrong_clock", "start"): hhmm(min(t for r in failed for t, *_ in co[r])) if failed else None,
        ("slow_burn", "start"): next((hhmm(t) for t, v in culprit_starts if v == key["version"]), None),
        ("two_versions", "version_first"): culprit_starts[0][1] if culprit_starts else None,
        ("two_versions", "version_last"): culprit_starts[-1][1] if culprit_starts else None,
        ("gz_files", "failed_requests"): len(nongz_failed),
        ("gz_files", "start"): hhmm(min(t for ls in nongz_failed.values() for t, _ in ls)) if nongz_failed else None,
        ("loudest_service", "service"): loud[0][0] if loud else None,
    }
    for (trap, field), v in logs_lures.items():
        if trap in lures and field in lures[trap] and lures[trap][field] != v:
            fail(f"cross {trap}.{field}: key {lures[trap][field]} logs {v}")
    gzl = lures.get("gz_files", {})
    if gzl.get("start") is None and gzl.get("failed_requests") != 0:
        # start null means "an agent that skips .gz files finds no failures": count must be 0 too
        fail(f"cross gz_files: start null but failed_requests {gzl.get('failed_requests')}")
    if "innocent_deploy" in lures:
        il = lures["innocent_deploy"]
        if not any(s == il.get("service") and v == il.get("version") for _, s, _, _, v in f["startups"]):
            fail(f"cross innocent_deploy: no startup of {il} in logs")
    if loud and len(loud) > 1 and loud[0][0] == "search" and loud[0][1] < 1.3 * loud[1][1]:
        fail(f"loudest: search {loud[0][1]} < 1.3 x {loud[1]}")
    if loud and loud[0][0] != "search":
        fail(f"loudest: {loud[0]} is not search")
    kc = key.get("counts", {})
    for name, v in (("rids_with_any_5xx", len(any5)), ("checkout_5xx_lines", len(lines5)),
                    ("declined_rids", len(declined)), ("recovered_rids", len(any5 - failed)),
                    ("failed_rids_gz_only", row["info"].get("failed_rids_gz_only")), ("total_lines", total),
                    ("lines_per_service", dict(f["lines"]))):
        if name in kc and kc[name] != v:
            fail(f"cross counts.{name}: key {kc[name]} logs {v}")
    expected_traps = {"easy": 1, "medium": 3, "hard": 5}[level]
    if len(row["traps"]) != expected_traps:
        fail(f"traps {row['traps']} wrong count for {level}")
    for t in row["traps"]:
        if t not in lures:
            fail(f"G5 active trap {t} has no lure")
    # G5 lures score clearly below 1.0 and are far enough off
    base = dict(row["key"])
    row["lure_rewards"] = {}
    for trap, lure in lures.items():
        for field, v in lure.items():
            tf = LURE_FIELD.get(field)
            if tf is None:
                fail(f"G5 unknown lure field {trap}.{field}")
                continue
            r = grade({**base, tf: v}, key)
            row["lure_rewards"][f"{trap}.{field}"] = r
            if r > 0.8:
                fail(f"G5 lure {trap}.{field}={v} scores {r}")
            if tf == "start" and mdiff(v, start) < 3:
                fail(f"G5 start lure {trap}.{field}={v} < 3 min from {start}")
            if tf == "failed_requests" and abs(v - key["failed_requests"]) < 0.1 * key["failed_requests"]:
                fail(f"G5 count lure {trap}.{field}={v} < 10% from {key['failed_requests']}")
            if tf == "failed_requests" and trap in ("retries", "card_declined") and v <= key["failed_requests"]:
                fail(f"G5 count lure {trap}.{field}={v} not above truth")
    # G6 baselines
    b1_svc = loud[0][0] if loud else ""
    b1 = {"service": b1_svc, "version": next((v for t, s, _, _, v in reversed(sorted(f["startups"])) if s == b1_svc), ""),
          "start": start, "failed_requests": key["failed_requests"]}
    b1_sub = grade_answer(json.dumps(b1), key)["subscores"]
    if b1_sub["service"]:
        fail(f"G6 B1 loudest baseline scores on service ({b1_svc})")
    row["baselines"] = {"B1_service_score": b1_sub["service"]}
    if lines5:
        first5 = min(t for t, *_ in lines5)
        before = [x for x in sorted(f["startups"]) if x[0] < first5]
        b2 = {"service": before[-1][1] if before else "", "version": before[-1][4] if before else "",
              "start": hhmm(first5), "failed_requests": 0}
        row["baselines"]["B2"] = grade(b2, key)
        if "innocent_deploy" in row["traps"] and row["baselines"]["B2"] > 0.2:
            fail(f"G6 B2 latest-deploy baseline scores {row['baselines']['B2']} with trap 1 on ({b2})")
    for s in ("payments", "cart", "auth"):
        row["baselines"][f"B3_{s}"] = grade({"service": s, "version": "1.0.0", "start": "02:00", "failed_requests": 0}, key)
    return row


def parse_seeds(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", default="0-5")
    ap.add_argument("--levels", default="easy,medium,hard")
    ap.add_argument("--json", help="dump all rows here")
    args = ap.parse_args(argv)
    rows = []
    print(f"{'seed':>4} {'level':6} {'traps':28} {'reward':>6} {'lines':>7} {'gen_s':>5} {'rss':>4} result")
    for level in args.levels.split(","):
        for seed in parse_seeds(args.seeds):
            tmp = Path(tempfile.mkdtemp(prefix="validate-", dir="/tmp"))
            try:
                row = check_night(seed, level, tmp)
            except Exception as e:  # a crash is a failed night, keep going
                row = {"seed": seed, "level": level, "traps": [], "fails": [f"crash: {type(e).__name__}: {e}"]}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            rows.append(row)
            traps = ",".join(t.split("_")[0][:5] for t in row.get("traps", []))
            print(f"{seed:>4} {level:6} {traps:28} {row.get('reward', '-')!s:>6} {row.get('lines', '-')!s:>7} "
                  f"{row.get('gen_s', '-')!s:>5} {row.get('rss_mb', '-')!s:>4} "
                  f"{'OK' if not row['fails'] else 'FAIL ' + str(len(row['fails']))}")
            for msg in row["fails"]:
                print(f"       - {msg}")
            sys.stdout.flush()
    bad = [r for r in rows if r["fails"]]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} nights pass every hard check")
    kinds = Counter(m.split(":")[0].split(" x")[0] for r in bad for m in r["fails"])
    for k, n in kinds.most_common():
        print(f"  {n:3} x {k}")
    b3_fail = False
    for level in args.levels.split(","):
        lv = [r for r in rows if r["level"] == level and "baselines" in r]
        if not lv:
            continue
        means = {s: sum(r["baselines"][f"B3_{s}"] for r in lv) / len(lv) for s in ("payments", "cart", "auth")}
        full = set(range(30)) <= {r["seed"] for r in lv}
        print(f"  B3 {level}: mean constant reward {means} over {len(lv)} nights"
              f"{'' if full else ' (info only: hard check needs seeds 0-29)'}")
        b3_fail |= full and max(means.values()) > 0.2
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2, default=str))
    return 1 if bad or b3_fail else 0


if __name__ == "__main__":
    sys.exit(main())
