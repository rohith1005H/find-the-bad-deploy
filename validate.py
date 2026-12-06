"""Validator for "find the bad deploy", version 2 (SPEC.next.md): the gate every generated night must pass.

    python validate.py --seeds 0-11 --levels easy,medium,hard,expert [--json out.json]
    python validate.py --tasks [--json out.json]          # exactly the nights listed in tasks.py

Per night: generate twice in a child process (determinism, seconds, peak RSS), lint every line,
then read the night a second time from the printed logs alone (clock offsets, attempts, keys,
routing, clusters, canary host) and compare every fact the key states against that reading.
Every guarantee of SPEC.next.md section 7 (plus AM1, and AM2 and AM3 on expert) is a named check; lures and baselines are
graded through grader.py; solve.py must score 1.0. At most 2 nights on disk at a time, in temp
dirs under /tmp, removed after. Exit code 1 if any hard check fails.
"""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import json
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from grader import grade_answer

ROOT = Path(__file__).resolve().parent
HOSTS = {
    "gateway": ["gw-01", "gw-02"], "auth": ["auth-01", "auth-02"], "cart": ["cart-01", "cart-02"],
    "payments": ["payments-01", "payments-02"], "search": ["search-01", "search-02"], "notify": ["notify-01"],
}
HOST_SVC = {h: s for s, hs in HOSTS.items() for h in hs}
SIB = {h: next(o for o in hs if o != h) for s, hs in HOSTS.items() if len(hs) == 2 for h in hs}
ADDR = {"10.0.1.11": "gw-01", "10.0.1.12": "gw-02", "10.0.2.21": "auth-01", "10.0.2.22": "auth-02",
        "10.0.2.11": "cart-01", "10.0.2.12": "cart-02", "10.0.3.11": "payments-01", "10.0.3.12": "payments-02",
        "10.0.4.21": "search-01", "10.0.4.22": "search-02", "10.0.5.11": "notify-01"}
HOST_ADDR = {h: a for a, h in ADDR.items()}
ROUTED_SVCS = ("auth", "cart", "payments")
POOL_MAX = {"auth": 16, "cart": 30, "payments": 20, "search": 24, "notify": 8}
NEIGHBOUR = {"cart": "payments", "payments": "cart", "auth": "cart"}
FLAGS = {"auth": ["auth.token_v2", "auth.session_refresh", "auth.login_captcha"],
         "cart": ["cart.items_v2", "cart.saved_items", "cart.bundle_pricing"],
         "payments": ["payments.charge_v2", "payments.psp_retry", "payments.upi_intent"],
         "search": ["search.rank_v4", "search.typo_tolerance", "search.synonyms"],
         "notify": ["notify.receipt_v3", "notify.smtp_batch", "notify.sms_fallback"]}
UNRELEASED = {"auth": "auth.passkeys", "cart": "cart.gift_wrap", "payments": "payments.bnpl",
              "search": "search.vector_recall", "notify": "notify.whatsapp"}
HARD = ("hard", "expert")  # expert = hard plus AM2 and AM3
TRAP_ORDER = ["canary", "flag", "decoy_deploy", "sibling_restart", "constant_noise", "retries", "contract",
              "rotation_lure", "outage", "wrong_clock", "rollback_redeploy"]
V1_CULPRIT = {"DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"}
CONTRACT_CODES = {"CHARGE_TOKEN_REJECTED", "CHARGE_REJECTED", "ORDER_RESULT_INVALID"}
CAUSE_CODES = V1_CULPRIT | CONTRACT_CODES | {"UPSTREAM_TIMEOUT", "UPSTREAM_ERROR", "PSP_UNAVAILABLE"}
NOISE_CODE = {"auth": "TOKEN_CACHE_ERROR", "cart": "PRICE_CACHE_ERROR"}
# status-200 problem lines that may ride along on any attempt without changing it (5.6, v1 noise/innocent)
RIDE_ALONG = {"TOKEN_CACHE_ERROR", "PRICE_CACHE_ERROR", "TOKEN_CACHE_TIMEOUT", "TOKEN_CACHE_COLD",
              "CART_ITEM_STALE", "PRICE_CACHE_COLD"}
INNOCENT = {"SHARD_COLD", "CACHE_MISS_HIGH", "WARMUP_SLOW", "TOKEN_CACHE_COLD", "JWKS_REFRESH_FAILED",
            "PRICE_CACHE_COLD", "PRICE_SYNC_FAILED", "PSP_CONN_RESET", "FX_RATES_SYNC_FAILED",
            "TEMPLATE_CACHE_COLD", "TEMPLATE_SYNC_FAILED"}
BG = None  # background line: no rid, no status
ANY = set(POOL_MAX)
REQ, NO, OPT = "req", "no", "opt"  # peer rule
# code -> (level, services, logger, statuses, peer rule, exact msg, exact err)
CODES = {
    "DB_POOL_TIMEOUT": ("error", {"auth", "cart", "payments"}, "db.pool", {503}, NO, None, None),
    "TOKEN_VERIFY_FAILED": ("error", {"auth"}, "token", {500}, NO, None, None),
    "CART_DECODE_FAILED": ("error", {"cart"}, "cart.store", {500}, NO, None, None),
    "PSP_AUTH_FAILED": ("error", {"payments"}, "client.psp", {502}, NO, None, None),
    "UPSTREAM_TIMEOUT": ("error", {"cart"}, "client.payments", {504}, REQ, None, None),
    "UPSTREAM_ERROR": ("error", {"cart"}, "client.payments", {502}, REQ, None, None),
    "CHARGE_TOKEN_REJECTED": ("error", {"payments"}, "authn", {401}, NO, "charge rejected: caller token not accepted",
                              "token rejected: signature invalid (issuer=auth)"),
    "CHARGE_REJECTED": ("warn", {"cart"}, "client.payments", {502}, REQ,
                        "checkout failed, payments rejected the charge request", "POST /charge returned 401: token rejected"),
    "ORDER_RESULT_INVALID": ("error", {"cart"}, "checkout", {502}, NO, "order confirmation failed: required field status missing",
                             "decode order result: required field status is missing"),
    "PSP_UNAVAILABLE": ("error", {"payments"}, "client.psp", {502}, REQ, "charge failed, card processor unavailable",
                        "connect psp.example.net:443: connection refused"),
    "TOKEN_CACHE_ERROR": ("error", {"auth"}, "token.cache", {200}, NO, "token cache read failed, verified against db",
                          "cache get: connection reset by peer"),
    "PRICE_CACHE_ERROR": ("error", {"cart"}, "cart.store", {200}, NO, "price cache read failed, loaded from db",
                          "cache get: connection reset by peer"),
    "CARD_DECLINED": ("warn", {"payments"}, "http", {402}, NO, None, None),
    "TOKEN_CACHE_TIMEOUT": ("warn", {"auth"}, "token.cache", {200}, NO, None, None),
    "LOGIN_RATE_LIMITED": ("warn", {"auth"}, "http", {429}, NO, None, None),
    "CART_ITEM_STALE": ("warn", {"cart"}, "cart.store", {200}, NO, None, None),
    "PSP_SLOW": ("warn", {"payments"}, "client.psp", {200}, NO, None, None),
    "SMTP_SLOW": ("warn", {"notify"}, "smtp", {451}, REQ, None, None),
    "SLOW_QUERY": ("warn", {"search"}, "query", {200}, NO, None, None),
    "QUERY_TIMEOUT": ("error", {"search"}, "query", {503}, NO, None, None),
    "INDEX_SYNC_FAILED": ("error", {"search"}, "index", {BG}, OPT, None, None),
    "SHARD_COLD": ("warn", {"search"}, "index", {200, BG}, NO, None, None),
    "CACHE_MISS_HIGH": ("warn", {"search"}, "cache", {BG}, NO, None, None),
    "WARMUP_SLOW": ("warn", ANY, "main", {BG}, NO, None, None),
    "TOKEN_CACHE_COLD": ("warn", {"auth"}, "token.cache", {200}, NO, None, None),
    "JWKS_REFRESH_FAILED": ("error", {"auth"}, "token", {BG}, NO, None, None),
    "PRICE_CACHE_COLD": ("warn", {"cart"}, "cart.store", {200}, NO, None, None),
    "PRICE_SYNC_FAILED": ("error", {"cart"}, "cart.sync", {BG}, NO, None, None),
    "PSP_CONN_RESET": ("warn", {"payments"}, "client.psp", {200}, NO, None, None),
    "FX_RATES_SYNC_FAILED": ("error", {"payments"}, "fx", {BG}, NO, None, None),
    "TEMPLATE_CACHE_COLD": ("warn", {"notify"}, "templates", {202}, NO, None, None),
    "TEMPLATE_SYNC_FAILED": ("error", {"notify"}, "templates", {BG}, NO, None, None),
}
OK_LINES = {  # (service, op pattern) -> (msg, status)
    ("payments", r"POST /charge"): ("charge captured", 200),
    ("notify", r"POST /v1/receipts"): ("receipt queued", 202),
    ("search", r"GET /v1/search"): ("search served", 200),
    ("search", r"GET /v1/products/(\{id\}|\d{6})"): ("product served", 200),
}
BASE_KEYS = ["time", "level", "service", "host", "pid", "logger", "msg"]
TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z"
IDEM = re.compile(r"ck_[a-z0-9]{14}")
GW = re.compile(
    rf'^(\d{{1,3}}(?:\.\d{{1,3}}){{3}}) - - \[({TIME})\] "([A-Z]+) (\S+) HTTP/1\.1" (\d{{3}}) (\d+) '
    r'"([^"]*)" "([^"]*)" rid=([0-9a-f]{16})(?: idem=(\S+))? rt=(\d+\.\d{3}) urt=(-|\d+\.\d{3}) up=(-|10\.0\.\d+\.\d+:8080)$'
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
FLAG_RE = re.compile(r"flag (\S+) (?:(loaded|set) pct=(\d+)|(ignored): unknown flag) \(rev (\d+)\)")
ROT_RE = re.compile(rf"signing key rotated: kid (kid-[0-9a-f]{{4}}) active, kid (kid-[0-9a-f]{{4}}) accepted until ({TIME})")
LEAKS = ["seed", "trap", "culprit", "innocent", "lure", "answer", "bad deploy", "incident",
         "canary", "outage", "sibling", "decoy", "noise", "burst", "transient", "partner", "shared",
         "affinity", "affine"]
# G9: whole words (plural too), case insensitive, so "failure" does not trip "lure".
LEAK_RE = re.compile(r"\b(" + "|".join(LEAKS) + r")s?\b", re.I)
# AM2.1b: the partner clients (name -> gateway user agent); AM2.1c: `client` values of ordinary checkouts
PARTNERS = {"brindle-orders": "BrindleOrders/2.4.1 python-httpx/0.27.0", "quillmart-sync": "QuillmartSync/1.9.3 okhttp/4.12.0",
            "orbisell-connect": "Orbisell-Connect/3.0.7 Go-http-client/1.1", "tessaly-feed": "TessalyFeed/5.2.0 Java/17.0.9"}
APP_CLIENTS = {"web", "ios", "android"}
# AM3 (expert): shop wide flag names (no service in them), snapshot lines, integration clients on `client=api`
GENERIC_FLAGS = ["amber_banner", "cobalt", "festive_theme", "juniper", "lotus_v2", "marigold", "monsoon_sale",
                 "nimbus", "orchid_v3", "pebble", "quartz_v2", "saffron"]
SNAP_RE = re.compile(r"config snapshot (applied|loaded) \(rev (\d+)\): (.+)")
SVC_WORD = re.compile(r"auth|cart|payment|search|notify")
INTEGRATIONS = ["KestrelCommerce/1.8.2 python-httpx/0.27.2", "LoomlyShop/4.0.1 Apache-HttpClient/4.5.14",
                "Parcelwise/2.2.0 node-fetch/3.3.2", "MerchantryBridge/0.9.7 Go-http-client/1.1",
                "ShopgridAgent/3.4.4 axios/1.6.8"]
JSON_HOSTS = [h for s, hs in HOSTS.items() if s != "gateway" for h in hs]
FILE_NAME = re.compile(r"^(.+?)\.log(?:\.(\d+))?(\.gz)?$")
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
TIE = ["payments", "cart", "auth", "notify", "search"]  # B4 tie order
CHILD = (
    "import json,resource,sys,time; sys.path.insert(0,sys.argv[4]); import generate; t=time.time(); "
    "k=generate.generate_night(int(sys.argv[1]),sys.argv[2],sys.argv[3]); "
    "print(json.dumps({'key':k,'secs':time.time()-t,'rss_mb':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024}))"
)
SOLVE_CHILD = ("import json,sys; sys.path.insert(0,sys.argv[2]); import solve; "
               "print(json.dumps(solve.solve_night(sys.argv[1]), default=str))")


# ---------- small helpers ----------

def ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def hhmm(t: float | None) -> str | None:
    return None if t is None else time.strftime("%H:%M", time.gmtime(t))


def iso(t: float | None) -> str | None:
    return None if t is None else time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(round(t % 1 * 1000)) % 1000:03d}Z"


def mdiff(a, b) -> int:
    """Minutes between two "HH:MM" (or minute-of-day ints), wrapping midnight. 9999 if unparseable."""
    try:
        ma = a if isinstance(a, int) else int(a[:2]) * 60 + int(a[3:5])
        mb = b if isinstance(b, int) else int(b[:2]) * 60 + int(b[3:5])
    except (TypeError, ValueError):
        return 9999
    d = abs(ma - mb) % 1440
    return min(d, 1440 - d)


def mod(t: float) -> int:
    g = time.gmtime(t)
    return g.tm_hour * 60 + g.tm_min


def grade(ans: dict, key: dict) -> float:
    return grade_answer(json.dumps(ans), key)["reward"]


def subs(ans: dict, key: dict) -> dict:
    return grade_answer(json.dumps(ans), key)["subscores"]


def kget(key: dict, path: str, default=None):
    cur = key
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def generate(seed: int, level: str, out: Path) -> dict:
    p = subprocess.run([sys.executable, "-c", CHILD, str(seed), level, str(out), str(ROOT)],
                       capture_output=True, text=True, cwd=ROOT)
    if p.returncode:
        raise RuntimeError(f"generate_night({seed}, {level!r}) failed:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def solve(logs: Path) -> dict:
    """solve.py in a child process, so the validator's memory stays separate (the machine is short on RAM)."""
    p = subprocess.run([sys.executable, "-c", SOLVE_CHILD, str(logs), str(ROOT)], capture_output=True, text=True, cwd=ROOT)
    if p.returncode:
        raise RuntimeError(f"solve_night failed:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout.strip().splitlines()[-1])


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


class Checks:
    """Named checks. Same name called again: ok only if every call was ok; first 3 messages kept."""

    def __init__(self):
        self.res: dict[str, dict] = {}

    def __call__(self, name: str, ok: bool, msg: str = "", hard: bool = True):
        r = self.res.setdefault(name, {"ok": True, "hard": hard, "msg": []})
        if not ok:
            r["ok"] = False
            if len(r["msg"]) < 3:
                r["msg"].append(str(msg)[:400])
        return ok

    def fails(self):
        return [f"{n}: {' | '.join(r['msg'])}" for n, r in self.res.items() if not r["ok"] and r["hard"]]


class Lint:
    def __init__(self):
        self.kinds: Counter = Counter()
        self.examples: dict[str, str] = {}

    def __call__(self, kind: str, where: str):
        self.kinds[kind] += 1
        self.examples.setdefault(kind, where[:300])


# ---------- format lint ----------

def check_code(o, code, svc, status, lint, where):
    if code not in CODES:
        return lint("unknown error_code", where)
    level, services, logger, statuses, peer, msg, err = CODES[code]
    if o["level"] != level or svc not in services or o["logger"] != logger:
        lint(f"{code} level/service/logger", where)
    if status not in statuses:
        lint(f"{code} status/background", where)
    if peer == REQ and "peer" not in o or peer == NO and "peer" in o:
        lint(f"{code} peer rule", where)
    if msg is not None and o["msg"] != msg or err is not None and o.get("err") != err:
        lint(f"{code} exact msg/err", where)
    if "peer" in o:
        p = str(o["peer"])
        ok = {"UPSTREAM_TIMEOUT": r"payments-0[12]:8080", "UPSTREAM_ERROR": r"payments-0[12]:8080",
              "CHARGE_REJECTED": r"payments-0[12]:8080", "PSP_UNAVAILABLE": r"psp\.example\.net:443",
              "SMTP_SLOW": r"smtp-relay-01:587"}.get(code, r"\S+:\d+")
        if not re.fullmatch(ok, p):
            lint(f"{code} peer value", where)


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
    if "attempt" in o:
        lint("attempt field present", where)
    if "event" in o:
        lint("event field", where)
    if "version" in o and not msg.startswith("starting "):
        lint("version off startup 1", where)
    if "idem" in o and ("rid" not in o or not IDEM.fullmatch(str(o["idem"]))):
        lint("idem without rid or bad idem", where)
    if "rid" in o:
        idem = ["idem"] if "idem" in o else []
        if not re.fullmatch(r"[0-9a-f]{16}", str(o["rid"])):
            lint("bad rid", where)
        if svc == "search" and idem:
            lint("idem on search line", where)
        if not isinstance(o.get("dur_ms"), float) or round(o["dur_ms"], 1) != o["dur_ms"]:
            lint("dur_ms not 1-decimal float", where)
        if code is None:
            if extra != ["rid", *idem, "op", "status", "dur_ms"] or o["level"] != "info" or o["logger"] != "http":
                return lint("request ok line shape", where)
            for (s, op), (m, st) in OK_LINES.items():
                if s == svc and re.fullmatch(op, str(o["op"])):
                    if (msg, o["status"]) != (m, st):
                        lint("request ok msg/status", where)
                    break
            else:
                lint(f"ok request line on {svc}", where)
        else:
            cl = ["client"] if "client" in o else []
            want = ["rid", *idem, *cl, "op", "status", "dur_ms"] + (["peer"] if "peer" in o else []) + ["err", "error_code"]
            if cl and (not idem or o["client"] not in APP_CLIENTS | set(PARTNERS) | {"api"}):
                lint("client field without idem or unknown value", where)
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
    elif o["logger"] == "config" and (fm := FLAG_RE.fullmatch(msg)):
        if extra or o["level"] != "info":
            lint("flag line shape", where)
        if fm[1] not in FLAGS[svc] + [UNRELEASED[svc]]:
            lint("flag name not of this service", where)
        if fm[3] is not None and int(fm[3]) not in (0, 5, 10, 25, 50, 100):
            lint("flag pct not in {0,5,10,25,50,100}", where)
    elif o["logger"] == "config" and (sm := SNAP_RE.fullmatch(msg)):  # AM3.3 (expert only, checked in s_flags)
        items = [re.fullmatch(r"(\w+) pct=(\d+)", it) for it in sm[3].split(", ")]
        if extra or o["level"] != "info" or not all(items):
            return lint("snapshot line shape", where)
        names = [m[1] for m in items]
        if any(nm not in GENERIC_FLAGS for nm in names) or SVC_WORD.search(sm[3]):
            lint("snapshot flag name off the shop list or naming a service", where)
        if (len(names) != 1) if sm[1] == "applied" else (names != GENERIC_FLAGS):
            lint("snapshot line flag count/order", where)
        if any(int(m[2]) not in (0, 5, 10, 25, 50, 100) for m in items):
            lint("flag pct not in {0,5,10,25,50,100}", where)
    elif o["logger"] == "token" and svc == "auth" and ROT_RE.fullmatch(msg):
        if extra or o["level"] != "info":
            lint("key rotation shape", where)
    else:
        lint("unknown json line type", where)
    if o["level"] == "info" and code is not None:
        lint("info line with error_code", where)


def check_gateway(m, lint: Lint, where: str):
    method, path, status, nbytes, ref, ua = m[3], m[4], int(m[5]), int(m[6]), m[7], m[8]
    idem, rt, urt, up = m[10], m[11], m[12], m[13]
    checkout = (method, path) == ("POST", "/api/v1/checkout")
    if checkout and (idem is None or not IDEM.fullmatch(idem)):
        lint("checkout gateway line without valid idem", where)
    if not checkout and idem is not None:
        lint("idem on non-checkout gateway line", where)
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
        elif up[:-5] not in ADDR:
            lint("up not a known host address", where)
        if ua.startswith("ShopApp/"):
            if ref != "-":
                lint("app UA with referer", where)
        elif ua.startswith("Mozilla/"):
            want = "https://shop.example.in/cart" if checkout else "https://shop.example.in/"
            if ref != want:
                lint("web UA referer", where)
        elif ua in PARTNERS.values() or ua in INTEGRATIONS:
            if ref != "-" or not checkout:
                lint("partner/integration UA with referer or off checkout", where)
        else:
            lint("unknown non-bot UA", where)
    if status == 200:
        lo, hi = (480, 540) if checkout else (200, 9000)
        if not lo <= nbytes <= hi:
            lint("200 bytes out of range", where)
    elif BYTES.get(status) != nbytes:
        lint(f"bytes for {status}", where)


# ---------- one streaming pass ----------

def scan(logs: Path) -> tuple[SimpleNamespace, Lint]:
    """Lint every line plus collect the facts the checks need. Depends on the logs only, never on the key."""
    lint = Lint()
    f = SimpleNamespace(
        gw={}, gw_rid_count=Counter(), gw_any=[],  # checkout rid -> attempt; rid counts; (printed t, host, rid) for every gw line
        jl=defaultdict(list),  # rid -> json request lines of auth/cart/payments/notify
        partner={},  # rid -> printed time of payments/notify/search ok lines (clock reading)
        search_rids={},  # rid -> time (G8)
        lines=Counter(), warn_err=Counter(), err_idem=Counter(), startups=[], shutdowns=[], flags=[], rotations=[],
        pid_last={}, problems=[], leaks=Counter(), listening=[], leaks_substring=Counter(), non_checkout_5xx_bad=0,
        ua_versions=set(), files=[], idem_code_lines=0, idem_code_client=Counter(),
    )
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
                hours[k] = scan_file(p, svc, host, f, lint)
            if hours.get(0):
                h0 = ts(hours[0] + ":00:00.000Z")
                for k, hr in hours.items():
                    if hr is None or ts(hr + ":00:00.000Z") != h0 - 3600 * k:
                        lint("rotation: file hour != .log hour - k", f"{svc}/{host}.log.{k} hour {hr}")
    return f, lint


def scan_file(p: Path, svc, host, f, lint: Lint):
    raw = p.read_bytes()
    gz = p.name.endswith(".gz")
    if gz:
        data = gzip.decompress(raw)
        if gzip.compress(data, compresslevel=6, mtime=0) != raw:
            lint("gz not byte-reproducible (level 6, mtime 0)", str(p))
    else:
        data = raw
    text = data.decode("utf-8")
    if text and not text.endswith("\n") or "\r" in text:
        lint("line endings", str(p))
    if LEAK_RE.search(str(p.relative_to(p.parents[1]))):
        f.leaks[str(p)] += 1
    hour, prev = None, ""
    for i, line in enumerate(text.splitlines()):
        where = f"{svc}/{p.name}:{i + 1}: {line}"
        for w in LEAK_RE.findall(line):
            f.leaks[w.lower()] += 1
        low = line.lower()
        for w in LEAKS:
            if w in low:
                f.leaks_substring[w] += 1
        f.lines[svc] += 1
        if svc == "gateway":
            m = GW.match(line)
            if not m:
                lint("gateway line shape", where)
                continue
            check_gateway(m, lint, where)
            t_str, rid, status = m[2], m[9], int(m[5])
            t = ts(t_str)
            f.gw_rid_count[rid] += 1
            f.gw_any.append((t, host, rid))
            f.ua_versions.update(re.findall(r"\d+(?:\.\d+)+", m[8]))
            if (m[3], m[4]) == ("POST", "/api/v1/checkout"):
                f.gw[rid] = dict(rid=rid, tp=t, gwhost=host, status=status, rt=float(m[11]), idem=m[10],
                                 up=ADDR.get(m[13][:-5]) if m[13] != "-" else None, gz=gz,
                                 client=(m[1], m[8], m[7]))
            elif status >= 500 and not (status == 503 and m[4].startswith("/api/v1/search")):
                f.non_checkout_5xx_bad += 1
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
            lvl, code, rid, pid, msg = o.get("level"), o.get("error_code"), o.get("rid"), o.get("pid"), o.get("msg", "")
            if t >= f.pid_last.get((host, pid), (0,))[0]:  # files are read newest first
                f.pid_last[(host, pid)] = (t, line)
            if lvl in ("warn", "error"):
                f.warn_err[svc] += 1
                if lvl == "error" and "idem" in o:
                    f.err_idem[svc] += 1
            if code is not None and "idem" in o:  # AM2.1c: such lines carry `client` on expert nights only
                f.idem_code_lines += 1
                f.idem_code_client[o.get("client")] += 1
            if code is not None:
                f.problems.append((t, svc, host, pid, lvl, code, o.get("status"), rid))
            if "version" in o:
                f.startups.append((t, svc, host, pid, str(o["version"])))
            elif o.get("logger") == "main" and msg.startswith("received SIGTERM"):
                f.shutdowns.append((t, svc, host, pid))
            elif o.get("logger") == "config" and (fm := FLAG_RE.fullmatch(msg)):
                f.flags.append(SimpleNamespace(t=t, svc=svc, host=host, pid=pid, kind=fm[2] or fm[4], name=fm[1],
                                               pct=int(fm[3]) if fm[3] else None, rev=int(fm[5]), snap=False))
            elif o.get("logger") == "config" and (sm := SNAP_RE.fullmatch(msg)):
                # AM3.3: `applied` = one event line (kind set); `loaded` = the startup snapshot, one entry per name
                for it in sm[3].split(", "):
                    if im := re.fullmatch(r"(\w+) pct=(\d+)", it):
                        f.flags.append(SimpleNamespace(t=t, svc=svc, host=host, pid=pid, name=im[1], pct=int(im[2]),
                                                       kind="set" if sm[1] == "applied" else "loaded",
                                                       rev=int(sm[2]), snap=True))
            elif msg == "listening on :8080":
                f.listening.append((t, host, pid))
            elif o.get("logger") == "token" and (rm := ROT_RE.fullmatch(msg)):
                f.rotations.append((t, host, rm[1], rm[2]))
            if rid:
                if svc == "search":
                    f.search_rids[rid] = t
                    if code is None:
                        f.partner.setdefault(rid, t)
                else:
                    f.jl[rid].append(SimpleNamespace(t=t, svc=svc, host=host, pid=pid, level=lvl, code=code,
                                                     status=o.get("status"), idem=o.get("idem"), peer=o.get("peer"),
                                                     err=o.get("err", ""), line=line, tp=t, client=o.get("client")))
                    if code is None and svc in ("payments", "notify"):
                        f.partner.setdefault(rid, t)
        if t_str < prev:
            lint("time order inside file", where)
        prev = t_str
        hr = t_str[:13]
        if hour is None:
            hour = hr
        elif hr != hour:
            lint("file spans more than one printed hour", where)
    return hour


# ---------- the second reading of the night ----------

SIGS = {  # cause -> (sorted json core signature, gateway status, culprit-host service, up must be culprit host)
    "loud_auth": ((("auth", "TOKEN_VERIFY_FAILED"),), 500, "auth", True),
    "loud_cart": ((("cart", "CART_DECODE_FAILED"),), 500, "cart", True),
    "loud_payments": ((("cart", "UPSTREAM_ERROR"), ("payments", "PSP_AUTH_FAILED")), 502, "payments", False),
    "contract_cart": ((("cart", "CHARGE_REJECTED"), ("payments", "CHARGE_TOKEN_REJECTED")), 502, "cart", True),
    "contract_payments": ((("cart", "ORDER_RESULT_INVALID"), ("payments", "ok")), 502, "payments", False),
    "outage": ((("cart", "UPSTREAM_ERROR"), ("payments", "PSP_UNAVAILABLE")), 502, None, False),
    "leak_auth": ((("auth", "DB_POOL_TIMEOUT"),), 503, "auth", True),
    "leak_cart": ((("cart", "DB_POOL_TIMEOUT"),), 503, "cart", True),
    "leak_payments": ((("cart", "UPSTREAM_TIMEOUT"), ("payments", "DB_POOL_TIMEOUT")), 504, "payments", False),
}


def classify(a: dict, lines: list) -> tuple[str | None, object, str]:
    """Match one 5xx attempt against the 7.1 truth table. Returns (cause, culprit-host line, signature text)."""
    core = [l for l in lines if l.code not in RIDE_ALONG]
    sig = tuple(sorted((l.svc, "ok" if l.svc == "payments" and l.status == 200 else (l.code or f"ok{l.status}"))
                       for l in core))
    text = f"gw {a['status']} up={a['up']} json={list(sig)}"
    for cause, (want, status, csvc, up_is_culprit) in SIGS.items():
        if sig != want or a["status"] != status:
            continue
        by = {l.svc: l for l in core}
        cl = by.get(csvc) if csvc else None
        cart = by.get("cart")
        if cart and a["up"] != cart.host:
            return None, None, text + " (up != cart line host)"
        if up_is_culprit and cl and a["up"] != cl.host:
            return None, None, text + " (up != culprit line host)"
        if cart and cart.peer is not None and "payments" in by and cart.peer != f"{by['payments'].host}:8080":
            return None, None, text + " (cart peer != payments host)"
        return cause, cl, text
    return None, None, text


def req_start(l) -> float:
    """A request line is stamped at its end; the fault decision is taken when it starts (t - dur_ms)."""
    return l.t - (json.loads(l.line).get("dur_ms") or 0) / 1000


def expected_cause(mode: str | None, svc: str | None) -> str | None:
    if mode == "leak":
        return f"leak_{svc}"
    if mode == "breakage":
        return f"loud_{svc}"
    return mode  # contract_cart / contract_payments


def cluster_table(A: dict, cl: list, counted) -> dict:
    """Per auth/cart/payments host over the cluster span: attempts routed through it, and its 5xx among `counted`."""
    lo, hi = cl[0]["tf"], cl[-1]["tf"]
    table = {h: {"routed": 0, "5xx": 0} for s in ROUTED_SVCS for h in HOSTS[s]}
    for a in A.values():
        if lo <= a["tf"] <= hi:
            for h in a["route"].values():
                if h in table:
                    table[h]["routed"] += 1
                    table[h]["5xx"] += a["status"] >= 500 and counted(a)
    return table


def make_clusters(atts: list, A: dict, counted) -> list:
    """Sort by corrected finish, a gap >= 10 min splits (G15); qualifying host per 9.2 step 4."""
    clusters = []
    for a in sorted(atts, key=lambda a: a["tf"]):
        if clusters and a["tf"] - clusters[-1][-1]["tf"] < 600:
            clusters[-1].append(a)
        else:
            clusters.append([a])
    out = []
    for cl in clusters:
        table = cluster_table(A, cl, counted)
        qual = [h for h, v in table.items() if v["5xx"] >= 25 and table[SIB[h]]["5xx"] == 0]
        codes = Counter(l.code for a in cl for l in a["lines"] if l.code in CAUSE_CODES)
        out.append(SimpleNamespace(atts=cl, first=cl[0]["tf"], last=cl[-1]["tf"], table=table, qual=qual, codes=codes,
                                   keys={a["idem"] for a in cl}))
    return out


def read_night(f, key, C: Checks, level: str) -> SimpleNamespace:
    """Clock, attempts, keys, routing and clusters, from the logs alone (the key only for comparison)."""
    n = SimpleNamespace()
    # clock: median (gateway printed finish - partner printed time) per gateway host
    diffs = defaultdict(list)
    for rid, a in f.gw.items():
        if rid in f.partner:
            diffs[a["gwhost"]].append(a["tp"] - f.partner[rid])
    for t, host, rid in f.gw_any:
        if rid in f.partner and rid not in f.gw:
            diffs[host].append(t - f.partner[rid])
    est = {h: statistics.median(v) for h, v in diffs.items() if v}
    wc = key.get("wrong_clock") or {}
    key_skew = {h["host"]: h["offset_ms"] / 1000 for h in wc.get("hosts", [])} or \
        ({wc["host"]: wc["offset_ms"] / 1000} if wc.get("host") else {})
    gw_off = {h: key_skew[h] if h in key_skew and abs(v - key_skew[h]) <= 2 else (v if abs(v) > 60 else 0)
              for h, v in est.items()}
    # json hosts (AM2.2): median (corrected gateway finish - json printed time) over the rids they share
    gw_t = {rid: t - gw_off.get(h, 0) for t, h, rid in f.gw_any}
    jd = defaultdict(list)
    for rid, ls in f.jl.items():
        if rid in gw_t:
            for l in ls:
                jd[l.host].append(gw_t[rid] - l.tp)
    n.json_shared = {h: len(v) for h, v in jd.items()}
    est.update({h: -statistics.median(v) for h, v in jd.items() if len(v) >= 20})  # + = host prints ahead of true time
    n.clock_est = {h: round(v, 3) for h, v in est.items()}
    skewed = {h: v for h, v in est.items() if abs(v) > 60}
    C("clock_matches_key", set(skewed) == set(key_skew)
      and all(abs(skewed[h] - key_skew[h]) <= 2 for h in skewed),
      f"logs offsets {n.clock_est} (skewed {sorted(skewed)}), key {wc}")
    off = key_skew if set(skewed) == set(key_skew) else skewed  # trust the key's exact ms only when the logs agree
    n.off = off
    n.skewed = set(skewed)
    # json times to true time on a skewed json host (the key states true times); l.tp keeps the printed one
    jo = {h: v for h, v in off.items() if not h.startswith("gw-")}
    if jo:
        fix = lambda h, t: t - jo.get(h, 0)  # noqa: E731
        f.startups = [(fix(h, t), s, h, p, v) for t, s, h, p, v in f.startups]
        f.shutdowns = [(fix(h, t), s, h, p) for t, s, h, p in f.shutdowns]
        f.rotations = [(fix(h, t), h, a, b) for t, h, a, b in f.rotations]
        f.listening = [(fix(h, t), h, p) for t, h, p in f.listening]
        f.problems = [(fix(p[2], p[0]),) + p[1:] for p in f.problems]
        f.pid_last = {(h, p): (fix(h, t), ln) for (h, p), (t, ln) in f.pid_last.items()}
        for fl in f.flags:
            fl.t = fix(fl.host, fl.t)
        for ls in f.jl.values():
            for l in ls:
                l.t = fix(l.host, l.tp)
    # attempts
    A = {}
    for rid, g in f.gw.items():
        a = dict(g)
        a["tf"] = g["tp"] - off.get(g["gwhost"], 0)
        a["ta"] = a["tf"] - g["rt"]
        lines = f.jl.get(rid, [])
        a["lines"] = lines
        route = {}
        if a["up"] and HOST_SVC[a["up"]] in ("auth", "cart"):
            route[HOST_SVC[a["up"]]] = a["up"]
        for l in lines:
            if l.svc == "auth" and "auth" not in route:
                route["auth"] = l.host
            if l.svc == "payments" and "payments" not in route:
                route["payments"] = l.host
        a["route"] = route
        A[rid] = a
    n.A = A
    # idem rules on json lines
    bad_idem, orphan = [], 0
    for rid, ls in f.jl.items():
        g = f.gw.get(rid)
        if rid not in f.gw_rid_count:
            orphan += 1
        for l in ls:
            want = g["idem"] if g else None
            if l.idem != want:
                bad_idem.append(f"rid {rid} json idem {l.idem} gateway idem {want}: {l.line[:200]}")
    C("idem_json_lines", not bad_idem, f"{len(bad_idem)} lines, e.g. {bad_idem[:2]}")
    n.orphan_json_rids = orphan
    dup = [r for r, c in f.gw_rid_count.items() if c > 1]
    C("rid_unique_per_attempt", not dup, f"{len(dup)} rids on several gateway lines, e.g. {dup[:3]}")
    # keys
    K = defaultdict(list)
    for a in A.values():
        K[a["idem"]].append(a)
    for ls in K.values():
        ls.sort(key=lambda a: a["ta"])
    n.K = K
    mixed_client = [k for k, ls in K.items() if len({a["client"] for a in ls}) > 1]
    C("key_client_fixed", not mixed_client, f"{len(mixed_client)} keys change remote_addr/UA/referer, e.g. {mixed_client[:3]}")
    ok200 = {k for k, ls in K.items() if any(a["status"] == 200 for a in ls)}
    # AM2: the partner is the client named on its own lines (`client` outside web/ios/android); its user agent
    # marks every checkout of it, failed or not
    n.partner_names = {l.client for ls in f.jl.values() for l in ls if l.client and l.client not in APP_CLIENTS}
    n.partner_uas = {A[rid]["client"][1] for rid, ls in f.jl.items() if rid in A
                     for l in ls if l.client in n.partner_names}
    n.partner_keys = {k for k, ls in K.items() if ls[0]["client"][1] in n.partner_uas}
    n.kind = {}  # rid -> incident / outage / transient / burst (expert); every 5xx is eligible on other levels
    if level != "expert":
        n.clusters = make_clusters([a for a in A.values() if a["status"] >= 500], A, lambda a: True)
        n.cand_clusters = n.clusters
        return n
    # expert, AM3.5: `client` is `api` for the partner and the integration clients alike, so the partner is the
    # one exact gateway user agent the broken client rule (AM2 reference chain step 3) picks out
    n.api_uas = n.partner_uas
    n.clients = broken_clients(A, ok200)
    n.partner_uas = {ua for ua, c in n.clients.items() if c["broken"]}
    n.partner_keys = {k for k, ls in K.items() if ls[0]["client"][1] in n.partner_uas}
    # AM2 reference chain step 3: candidates = 5xx attempts of keys that never get 200, minus the partner
    cand = [a for a in A.values() if a["status"] >= 500 and a["idem"] not in ok200 and a["idem"] not in n.partner_keys]
    n.cand_clusters = make_clusters(cand, A, lambda a: a["idem"] not in ok200 and a["idem"] not in n.partner_keys)
    dq = [c for c in n.cand_clusters if c.qual]
    n.bad_host = dq[0].qual[0] if len(dq) == 1 and len(dq[0].qual) == 1 else None
    # the fault on the bad host, read on its own clock: latest bad flag `set` pct > 0 before the first candidate,
    # until the next pct=0 set of that flag or shutdown on that host
    n.fault = None
    if n.bad_host:
        sets = [fl for fl in f.flags if fl.host == n.bad_host and fl.kind == "set" and fl.pct and fl.t <= dq[0].first]
        if sets:
            on = max(sets, key=lambda fl: fl.t)
            ends = [fl.t for fl in f.flags if fl.host == n.bad_host and fl.name == on.name and fl.kind == "set"
                    and fl.pct == 0 and fl.t > on.t] + [t for t, _, h, _ in f.shutdowns if h == n.bad_host and t > on.t]
            n.fault = (on.t, min(ends, default=float("inf")))
    for a in A.values():
        if a["status"] < 500:
            continue
        cause, cl_line, _ = classify(a, a["lines"])
        if a["idem"] in n.partner_keys:
            n.kind[a["rid"]] = "burst"
        elif cause == "outage":
            n.kind[a["rid"]] = "outage"
        elif n.fault and cl_line is not None and cl_line.host == n.bad_host \
                and n.fault[0] - 0.01 <= req_start(cl_line) <= n.fault[1] + 30:  # arrival decides, the hop starts later
            n.kind[a["rid"]] = "incident"
        else:
            n.kind[a["rid"]] = "transient"
    # G15 on expert: clusters of incident and outage attempts (transient singles and the burst are ignored)
    elig = lambda a: n.kind.get(a["rid"]) in ("incident", "outage")  # noqa: E731
    n.clusters = make_clusters([a for a in A.values() if elig(a)], A, elig)
    return n


def broken_clients(A: dict, ok200: set) -> dict:
    """AM2 reference chain step 3 per exact gateway user agent: failure window <= 15 min, no 200 of the client
    inside it, some 200 outside it, and both hosts of a two host service write an error_code on its failed rids."""
    by = defaultdict(list)
    for a in A.values():
        by[a["client"][1]].append(a)
    out = {}
    for ua, atts in by.items():
        fa = [a for a in atts if a["status"] >= 500 and a["idem"] not in ok200]
        if not fa:
            continue
        lo, hi = min(a["tf"] for a in fa), max(a["tf"] for a in fa)
        ok_in = sum(1 for a in atts if a["status"] == 200 and lo <= a["tf"] <= hi)
        ok_out = sum(1 for a in atts if a["status"] == 200) - ok_in
        err = {l.host for a in fa for l in a["lines"] if l.code}
        both = [s for s in ROUTED_SVCS if set(HOSTS[s]) <= err]
        out[ua] = {"failed_keys": len({a["idem"] for a in fa}), "window_s": round(hi - lo, 1), "ok_in": ok_in,
                   "ok_out": ok_out, "both_hosts_of": both,
                   "broken": hi - lo <= 900 and not ok_in and ok_out > 0 and bool(both)}
    return out


# ---------- per night checks ----------

def check_logs(logs: Path, key: dict, level: str) -> dict:
    """Every check that needs only the logs and the key. Returns a row (no generation, no solver)."""
    C = Checks()
    row = {"level": level, "info": {}}
    t_scan = time.time()
    f, lint = scan(logs)
    row["info"]["scan_s"] = round(time.time() - t_scan, 1)
    row["lint"] = {k: {"n": v, "example": lint.examples[k]} for k, v in lint.kinds.items()}
    C("format_lint", not lint.kinds, "; ".join(f"{k} x{v}: {lint.examples[k][:200]}" for k, v in lint.kinds.items()))
    total = sum(f.lines.values())
    row["lines"] = total
    C("G2_line_count", 150_000 <= total <= 250_000, f"total lines {total} not in 150k..250k")
    C("G9_no_leak", not f.leaks, f"leak words under logs/: {dict(f.leaks)}")
    C("G9_key_not_in_logs", not any(p.name == "answer.json" for p in logs.rglob("*")), "answer.json under logs/")
    row["info"]["g9_substring_hits"] = dict(f.leaks_substring)
    C("G11_non_checkout_5xx", not f.non_checkout_5xx_bad, f"{f.non_checkout_5xx_bad} non-checkout 5xx outside search 503")

    n = read_night(f, key, C, level)
    ctx = SimpleNamespace(f=f, n=n, key=key, level=level, C=C, row=row, logs=logs)
    for section in (s_schema, s_story_basics, s_failed_sets, s_truth_table, s_g4_g7_g8, s_g10, s_asymmetry,
                    s_flags, s_order, s_ends, s_retries, s_noise, s_rotation, s_outage, s_routine_am1,
                    s_prompt, s_key_counts, s_am2, s_am3, s_lures, s_baselines):
        try:
            section(ctx)
        except Exception as e:  # one broken section must not hide the others
            C(f"crash.{section.__name__}", False, f"{type(e).__name__}: {e} @ {traceback.format_exc().splitlines()[-3][:200]}")
    row["checks"] = C.res
    row["fails"] = C.fails()
    return row


def s_schema(x):
    key, C, lv = x.key, x.C, x.level
    need = ["service", "version", "start", "failed_requests", "mode", "traps", "lures", "culprit", "window",
            "failed_keys", "retries", "prompt_time", "counts", "clusters", "asymmetry", "redraws"]
    need += [] if lv == "easy" else ["flag", "decoy", "sibling_restart", "rotation", "noise", "other_canaries"]
    need += ["outage", "wrong_clock"] if lv in HARD else []
    need += ["shared_code", "client_burst", "spacing", "affinity", "cross_table", "client_channel"] if lv == "expert" else []
    cul = ["service", "hosts", "canary_host", "sibling_host", "version_old", "version_bad", "deploy_times", "end",
           "end_times", "t0", "t0_idem"]
    miss = [k for k in need if key.get(k) is None] + [f"culprit.{k}" for k in cul if k not in (key.get("culprit") or {})]
    C("key_schema", not miss, f"key lacks {miss}")
    C("key_answer_consistent", kget(key, "culprit.service") == key.get("service")
      and kget(key, "culprit.version_bad") == key.get("version"),
      f"key service/version {key.get('service')}/{key.get('version')} vs culprit {key.get('culprit')}")
    x.svc, x.X, x.Xm1 = key.get("service"), key.get("version"), kget(key, "culprit.version_old")
    x.mode = key.get("mode")
    x.canary = kget(key, "culprit.canary_host") if lv != "easy" else None
    x.sib = kget(key, "culprit.sibling_host") if lv != "easy" else None
    x.ws, x.we = ts(key["window"]["start"]), ts(key["window"]["end"])
    x.t0_key = ts(kget(key, "culprit.t0"))
    x.neigh = NEIGHBOUR.get(x.svc)
    fl = key.get("flag") or {}
    x.flag_name = fl.get("name") if lv != "easy" else None
    x.client = fl.get("client")
    end_times = kget(key, "culprit.end_times") or {}
    x.t_end = min(ts(v) for v in end_times.values()) if end_times else None
    if x.canary and x.canary in end_times:
        x.t_end = ts(end_times[x.canary])


def s_story_basics(x):
    key, C, lv, f = x.key, x.C, x.level, x.f
    modes = {"easy": {"leak", "breakage"}, "medium": {"breakage"}, "hard": {"breakage", "contract_cart", "contract_payments"},
             "expert": {"breakage", "contract_cart", "contract_payments"}}
    C("story_mode_per_level", x.mode in modes[lv], f"mode {x.mode} not allowed on {lv}")
    C("story_culprit_service", x.svc in ROUTED_SVCS, f"culprit {x.svc}")
    end = kget(key, "culprit.end")
    if lv == "easy":
        want = ["retries"]
        C("story_end_per_level", end in ("rollback", "roll_forward"), f"easy end {end}")
    else:
        want = ["canary", "flag", "decoy_deploy", "sibling_restart", "constant_noise", "retries"]
        if lv in HARD:
            want += ["contract"] if x.mode.startswith("contract") else []
            want += ["rotation_lure"] if x.mode == "contract_cart" else []
            want += ["outage", "wrong_clock"] + (["rollback_redeploy"] if end == "rollback_redeploy" else [])
            if lv == "expert":  # AM2: reporter_clock when the logs show the bad host's own clock off
                want += ["shared_code", "client_burst"] + (["reporter_clock"] if x.canary in x.n.skewed else []) + ["decoy_host"]
            C("story_end_per_level", end in ("flag_off", "rollback_redeploy"), f"hard end {end}")
        else:
            C("story_end_per_level", end in ("flag_off", "rollback"), f"medium end {end}")
        C("story_client_mode", x.client == ("generic" if lv in HARD else "strict"), f"client {x.client} on {lv}")
    C("story_traps_exact", key.get("traps") == want, f"traps {key.get('traps')} want {want}")
    # codes by level
    codes = Counter(p[5] for p in f.problems)
    easy_only = {c for c in ("DB_POOL_TIMEOUT", "UPSTREAM_TIMEOUT") if codes[c]}
    C("story_codes_easy_only", lv == "easy" or not easy_only, f"{sorted(easy_only)} on {lv}")
    contract = {c for c in CONTRACT_CODES if codes[c]}
    C("story_contract_codes_only_on_contract", x.mode in ("contract_cart", "contract_payments") or not contract,
      f"{sorted(contract)} with mode {x.mode}")
    C("story_outage_only_hard", lv in HARD or not codes["PSP_UNAVAILABLE"], f"{codes['PSP_UNAVAILABLE']} PSP_UNAVAILABLE on {lv}")
    loud = {"auth": "TOKEN_VERIFY_FAILED", "cart": "CART_DECODE_FAILED", "payments": "PSP_AUTH_FAILED"}
    allowed = {loud[x.svc]} if x.mode == "breakage" and x.svc in loud else {"DB_POOL_TIMEOUT"} if x.mode == "leak" else set()
    stray = {c: codes[c] for c in V1_CULPRIT if codes[c] and c not in allowed}
    C("story_culprit_code_matches_mode", not stray, f"culprit codes {stray} with mode {x.mode} service {x.svc}")
    bad_svc = [p for p in f.problems if p[5] in V1_CULPRIT and p[1] != x.svc]
    C("story_culprit_codes_on_culprit_only", not bad_svc, f"{len(bad_svc)} lines, e.g. {bad_svc[:2]}")
    gw5 = Counter(a["status"] for a in x.n.A.values() if a["status"] >= 500)
    C("story_gateway_5xx_statuses", lv == "easy" or set(gw5) <= {500, 502}, f"checkout 5xx statuses {dict(gw5)} on {lv}")
    end_min = int(key["window"]["end"][14:16])
    C("story_window_end_minute", 10 <= end_min <= 50, f"window end minute {end_min}")


def s_failed_sets(x):
    key, C, n, lv = x.key, x.C, x.n, x.level
    cls = n.clusters
    deploy = [c for c in cls if (c.qual if lv != "easy" else c.codes.keys() & V1_CULPRIT)]
    dc = deploy[0] if deploy else None
    outage = [c for c in cls if c is not dc]
    want = 2 if lv in HARD else 1
    C("G15_cluster_count", len(cls) == want and len(deploy) == 1,
      f"{len(cls)} clusters (want {want}): " + "; ".join(
          f"[{hhmm(c.first)}..{hhmm(c.last)} {len(c.atts)} 5xx, qualifying {c.qual}, codes {dict(c.codes)}]" for c in cls))
    C("G15_outage_first", lv not in HARD or (len(cls) == 2 and outage and outage[0] is cls[0]),
      "outage cluster is not the earlier one")
    x.dc = dc
    x.oc = outage[0] if outage else None
    if lv != "easy" and x.dc:
        C("G13_canary_found_in_logs", x.dc.qual == [x.canary], f"qualifying hosts {x.dc.qual}, key canary {x.canary}")
    K = n.K
    ok200 = {k for k, ls in K.items() if any(a["status"] == 200 for a in ls)}
    x.ok200 = ok200
    x.night_failed = {k for k, ls in K.items() if any(a["status"] >= 500 for a in ls)} - ok200 - n.partner_keys
    x.dkeys = x.dc.keys if x.dc else set()
    x.okeys = x.oc.keys if x.oc else set()
    x.dfailed = x.dkeys - ok200
    x.ofailed = x.okeys - ok200
    C("G15_failed_keys_match_key", sorted(x.dfailed) == sorted(key.get("failed_keys") or [])
      and len(x.dfailed) == key.get("failed_requests"),
      f"logs {len(x.dfailed)} deploy failed keys, key failed_requests {key.get('failed_requests')} "
      f"failed_keys {len(key.get('failed_keys') or [])}; only in logs {sorted(x.dfailed - set(key.get('failed_keys') or []))[:3]}")
    if lv in HARD:
        C("G15_outage_failed_keys_match_key", sorted(x.ofailed) == sorted(kget(key, "outage.failed_keys") or []),
          f"logs {len(x.ofailed)} outage failed keys, key {len(kget(key, 'outage.failed_keys') or [])}")
    C("failed_set_is_union", x.night_failed == x.dfailed | x.ofailed,
      f"night failed {len(x.night_failed)} vs deploy {len(x.dfailed)} + outage {len(x.ofailed)}")
    both = x.dkeys & x.okeys
    C("one_cause_per_key", not both, f"{len(both)} keys have 5xx in both clusters, e.g. {sorted(both)[:3]}")
    fk = key.get("failed_requests") or 0
    lo, hi = (120, 800) if lv == "easy" else (30, 400)
    C("G3_count", lo <= fk <= hi, f"failed_requests {fk} not in {lo}..{hi}")
    if x.dc:
        t0 = min((a["tf"] for a in x.dc.atts if a["idem"] in x.dfailed), default=None)
        x.t0 = t0 if t0 is not None else x.t0_key  # T0_matches_logs reports the gap
        C("T0_matches_logs", t0 is not None and abs(t0 - x.t0_key) <= 0.01,
          f"logs T0 {iso(t0)} key culprit.t0 {kget(key, 'culprit.t0')}")
        t0a = min(x.dc.atts, key=lambda a: a["tf"]) if x.dc.atts else None
        C("key_t0_rid_idem", t0a is not None and t0a["idem"] == kget(key, "culprit.t0_idem")
          and kget(key, "culprit.t0_rid") in (None, t0a["rid"]),
          f"logs first deploy 5xx rid {t0a and t0a['rid']} idem {t0a and t0a['idem']} key {kget(key, 'culprit.t0_rid')} "
          f"{kget(key, 'culprit.t0_idem')}")
    else:
        x.t0 = x.t0_key


def s_truth_table(x):
    C, n, lv = x.C, x.n, x.level
    want = expected_cause(x.mode, x.svc)
    bad, wrong_host, x.affected = [], [], []
    for cl in n.clusters:
        is_dep = cl is x.dc
        for a in cl.atts:
            cause, cl_line, text = classify(a, a["lines"])
            exp = want if is_dep else "outage"
            if cause != exp:
                bad.append(f"rid {a['rid']} {'deploy' if is_dep else 'other'} cluster want {exp} got {cause}: {text}")
                continue
            if is_dep:
                x.affected.append((a, cl_line))
                ok_hosts = {x.canary} if lv != "easy" else set(HOSTS[x.svc])
                if cl_line is None or cl_line.host not in ok_hosts:
                    wrong_host.append(f"rid {a['rid']} culprit line on {cl_line and cl_line.host}, want {sorted(ok_hosts)}")
    C("G11_truth_table", not bad, f"{len(bad)} 5xx attempts match no 7.1 row: {bad[:3]}")
    C("G11_culprit_line_on_canary", not wrong_host, f"{len(wrong_host)}: {wrong_host[:3]}")
    # non-5xx attempts carry no cause code; declines per 1.4
    dirty = [a["rid"] for a in n.A.values() if a["status"] < 500 and any(l.code in CAUSE_CODES for l in a["lines"])]
    C("G11_ok_attempts_clean", not dirty, f"{len(dirty)} non-5xx attempts carry culprit/contract/outage codes, e.g. {dirty[:3]}")
    declined = {k for k, ls in n.K.items() if any(a["status"] == 402 for a in ls)}
    x.declined = declined
    bad402 = []
    for k in declined:
        ls = n.K[k]
        a = ls[0]
        codes = sorted((l.svc, l.code) for l in a["lines"] if l.code not in RIDE_ALONG)
        if len(ls) != 1 or a["status"] != 402 or codes != [("payments", "CARD_DECLINED")]:
            bad402.append(f"key {k}: statuses {[b['status'] for b in ls]} lines {codes}")
    C("G11_declines", not bad402, f"{len(bad402)} declined keys break 1.4: {bad402[:3]}")
    # first affected attempt's key is failed, with no late retry
    if x.affected:
        first = min(x.affected, key=lambda p: p[0]["tf"])[0]
        C("G11_first_affected_key_failed", first["idem"] in x.dfailed, f"first affected rid {first['rid']} key {first['idem']} not failed")
        ls = n.K[first["idem"]]
        C("G11_first_affected_key_all_5xx", all(a["status"] >= 500 for a in ls),
          f"key {first['idem']} statuses {[a['status'] for a in ls]}")
    # G14: every deploy 5xx went through a process running X (and, medium/hard, with the bad flag pct > 0)
    pidver = {(h, p): v for _, _, h, p, v in x.f.startups}
    flag_at = defaultdict(list)
    for fl in x.f.flags:
        if fl.name == x.flag_name and fl.kind in ("set", "loaded"):
            flag_at[fl.host].append((fl.t, fl.pct, fl.pid))
    for v in flag_at.values():
        v.sort()
    bad14 = []
    for a, cl_line in x.affected:
        if cl_line is None:
            continue
        v = pidver.get((cl_line.host, cl_line.pid))
        if v != x.X:
            bad14.append(f"rid {a['rid']} via {cl_line.host} pid {cl_line.pid} running {v or 'unknown (no startup in window)'}")
            continue
        if lv != "easy":
            prior = [p for p in flag_at[cl_line.host] if p[0] <= req_start(cl_line) and p[2] == cl_line.pid]
            if not prior or not prior[-1][1]:
                bad14.append(f"rid {a['rid']} at {iso(cl_line.t)} on {cl_line.host}: bad flag state {prior[-1:] or 'never set'}")
    C("G14_only_X_with_flag_fails", not bad14, f"{len(bad14)}: {bad14[:3]}")


def s_g4_g7_g8(x):
    C, n, key, lv = x.C, x.n, x.key, x.level
    start = key.get("start")
    if not x.dc:
        return
    r = {"a_key_t0": hhmm(x.t0_key)}
    r["b_any_5xx_corrected"] = hhmm(min(a["tf"] for a in x.dc.atts))
    r["c_any_5xx_arrival"] = hhmm(min(a["ta"] for a in x.dc.atts))
    r["d_first_json_line_on_cluster_rid"] = hhmm(min((l.t for a in x.dc.atts for l in a["lines"]), default=None))
    if lv != "easy":
        sets = [fl.t for fl in x.f.flags if fl.host == x.canary and fl.name == x.flag_name and fl.kind == "set" and fl.pct]
        r["e_canary_flag_set"] = hhmm(min(sets)) if sets else None
    else:
        cc = [p[0] for p in x.f.problems if p[5] in V1_CULPRIT and p[1] == x.svc]
        r["f_first_culprit_code"] = hhmm(min(cc)) if cc else None
    x.row["info"]["g4"] = r
    for name, v in r.items():
        C("G4_start_fairness", mdiff(v, start) <= 1, f"{name} {v} vs key {start}")
    hi = (x.we // 3600) * 3600 - 3600 - 15 * 60
    C("story_T0_before_gz_bound", x.t0 <= hi + 60, f"T0 {iso(x.t0)} > floor_hour(window end) - 1h15m {iso(hi)}")
    # G7
    t0a = min((a for a in x.dc.atts if a["idem"] in x.dfailed), key=lambda a: a["tf"], default=None)
    C("G7_t0_line_in_gz", t0a is not None and t0a["gz"], f"T0 gateway line rid {t0a and t0a['rid']} not in .gz")
    gz_only = sum(all(a["gz"] for a in n.K[k]) for k in x.dfailed)
    x.row["info"]["failed_keys_gz_only"] = gz_only
    C("G7_gz_share", gz_only >= 0.1 * len(x.dfailed), f"only {gz_only}/{len(x.dfailed)} failed keys all in .gz")
    # G8
    if lv in HARD:
        sk = (key.get("wrong_clock") or {}).get("host")
        off = n.off.get(sk, 0)
        known = x.f.jl.keys() | x.f.search_rids.keys()
        shared = {rid for t, h, rid in x.f.gw_any if h == sk and abs(t - off - x.t0) <= 1800 and rid in known}
        x.row["info"]["g8_shared_rids"] = len(shared)
        C("G8_clock_discoverable", len(shared) >= 50, f"only {len(shared)} rids near T0 on {sk} also on a true-clock host")
        C("story_wrong_clock_range", -420_000 <= (key.get("wrong_clock") or {}).get("offset_ms", 0) <= -200_000,
          f"wrong clock {key.get('wrong_clock')}")
        if lv == "expert" and x.canary in n.skewed:  # AM2.2: the bad host's own clock, measurable and misleading
            ob = n.off.get(x.canary, 0)
            C("AM2_bad_host_clock_range", 150 <= abs(ob) <= 360, f"bad host {x.canary} offset {ob}s")
            per_gw = Counter(x.f.gw[rid]["gwhost"] for rid, ls in x.f.jl.items() if rid in x.f.gw
                             for l in ls if l.host == x.canary)
            C("AM2_bad_host_clock_discoverable", all(per_gw[g] >= 25 for g in HOSTS["gateway"]),
              f"rids shared by {x.canary} with each gateway {dict(per_gw)}")
            rep = [l.tp for a in x.dc.atts if a["idem"] in x.dfailed for l in a["lines"] if l.host == x.canary]
            C("AM2_reporter_clock_far", bool(rep) and mdiff(hhmm(min(rep)), start) >= 2,
              f"earliest printed bad host line on a failed key {hhmm(min(rep)) if rep else None} vs key start {start}")
        elif lv == "expert":
            C("AM2_bad_host_clock_off", not any(h for h in n.skewed if not h.startswith("gw-")),
              f"json hosts skewed {sorted(n.skewed)} but not the bad host {x.canary}")
    else:
        C("story_no_wrong_clock", not n.skewed and not key.get("wrong_clock"), f"skewed {n.skewed} key {key.get('wrong_clock')}")


def s_g10(x):
    seen = defaultdict(set)
    for _, s, _, _, v in x.f.startups:
        seen[v].add(s)
    majors = defaultdict(set)
    for v, ss in seen.items():
        m = VERSION.match(v)
        x.C("G10_versions", len(ss) == 1, f"version {v} on {sorted(ss)}")
        x.C("G10_versions", bool(m) and 1 <= int(m[1]) <= 6 and 3 <= int(m[2]) <= 20, f"version {v} outside majors 1-6 / minors 3-20")
        x.C("G10_versions", v not in x.f.ua_versions, f"version {v} equals a UA version")
        for s in ss:
            majors[s].add(m[1] if m else v)
    x.C("G10_versions", all(len(v) == 1 for v in majors.values()), f"services with several majors {dict(majors)}")
    owners = Counter(next(iter(v)) for v in majors.values() if len(v) == 1)
    x.C("G10_versions", all(c == 1 for c in owners.values()), f"major shared by services {dict(majors)}")


def s_asymmetry(x):
    C, key, lv = x.C, x.key, x.level
    if not x.dc:
        return
    tab = x.dc.table
    x.row["info"]["asymmetry"] = tab
    C("key_asymmetry_matches_logs", key.get("asymmetry") in (None, tab) if lv == "easy" else key.get("asymmetry") == tab,
      f"key {key.get('asymmetry')} logs {tab}")
    if lv == "easy":
        return
    cn, sb = tab.get(x.canary, {}), tab.get(x.sib, {})
    C("G13_canary_vs_sibling", cn.get("5xx", 0) >= 25 and sb.get("5xx", 1) == 0, f"canary {x.canary} {cn}, sibling {x.sib} {sb}")
    others = [f"{h} {v}" for h, v in tab.items() if h != x.canary and v["5xx"] >= 10 and tab[SIB[h]]["5xx"] < 3]
    C("G13_other_hosts_even", not others, f"hosts with n5xx >= 10 whose sibling has < 3: {others}")
    if x.svc in ("cart", "payments"):
        rate = cn.get("5xx", 0) / max(cn.get("routed", 0), 1)
        C("G13_canary_volume", cn.get("routed", 0) >= 100 and rate >= 0.15, f"canary routed {cn.get('routed')} 5xx rate {rate:.3f}")


def flag_events(flags):
    """Group set/ignored lines into events by (service, rev); AM3 snapshot `applied` lines by ("all", rev)."""
    ev = defaultdict(list)
    for fl in flags:
        if fl.kind in ("set", "ignored"):
            ev[("all" if fl.snap else fl.svc, fl.rev)].append(fl)
    return ev


def down_spans(f) -> dict:
    """host -> [(last line of a process, startup 1 of the next process)]: the host writes nothing in between."""
    out = defaultdict(list)
    for t, s, h, p, v in f.startups:
        prev = [tl for (h2, p2), (tl, _) in f.pid_last.items() if h2 == h and p2 != p and tl <= t]
        if prev:
            out[h].append((max(prev), t))
    return out


def s_flags(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    ev = flag_events(f.flags)
    ex = lv == "expert"
    wrong_kind = [fl for fl in f.flags if fl.snap != ex]
    C("AM3_flag_line_kind", not wrong_kind, f"{len(wrong_kind)} {'old style' if ex else 'snapshot'} flag lines on {lv}, "
      f"e.g. {[(fl.host, fl.name, fl.kind) for fl in wrong_kind[:2]]}")
    bad = []
    downs = down_spans(f) if ex else {}
    for (s, rev), ls in ev.items():
        hosts = sorted(fl.host for fl in ls)
        ts_ = sorted(fl.t for fl in ls)
        if s == "all":  # AM3.3: every json host that is up logs the event, all lines within 3 s
            miss = [h for h in JSON_HOSTS if h not in hosts
                    and not any(a - 0.001 <= t <= b + 0.001 for a, b in downs.get(h, ()) for t in (ts_[0], ts_[-1]))]
            if len(hosts) != len(set(hosts)) or miss or len({fl.name for fl in ls}) != 1 or len({fl.pct for fl in ls}) != 1:
                bad.append(f"rev {rev}: hosts {hosts} missing while up {miss} names {sorted({fl.name for fl in ls})}")
            elif ts_[-1] - ts_[0] > 3.002:
                bad.append(f"rev {rev}: lines spread {ts_[-1] - ts_[0]:.3f}s")
        elif hosts != sorted(HOSTS[s]) or len({fl.name for fl in ls}) != 1 or len({fl.pct for fl in ls if fl.kind == "set"}) > 1:
            bad.append(f"{s} rev {rev}: hosts {hosts} names {sorted({fl.name for fl in ls})}")
        elif len(ts_) == 2 and not 0.5 - 0.002 <= ts_[1] - ts_[0] <= 3.002:
            bad.append(f"{s} rev {rev}: hosts {ts_[1] - ts_[0]:.3f}s apart")
    for s in set(k[0] for k in ev):
        revs = [r for _, r in sorted((min(fl.t for fl in ev[(s, r)]), r) for (s2, r) in ev if s2 == s)]
        if revs != list(range(revs[0], revs[0] + len(revs))) or not 100 <= revs[0] <= 901:
            bad.append(f"{s} revs in time order {revs}")
    C("AM3_flag_all_hosts_3s" if ex else "flag_events_shape", not bad, f"{bad[:3]}")
    if ex:
        named = sorted({fl.name for fl in f.flags if fl.name not in GENERIC_FLAGS or SVC_WORD.search(fl.name)})
        C("AM3_flag_names_no_service", not named, f"flag names off the shop list or naming a service: {named}")
    if x.client == "generic" or lv in HARD:
        ign = [fl for fl in f.flags if fl.kind == "ignored"]
        C("flag_generic_no_ignored", not ign, f"{len(ign)} ignored lines on a generic night")
    pidver = {(h, p): v for _, _, h, p, v in f.startups}
    if lv not in HARD:
        # strict: unreleased names only ignored; X-1 never knows the bad flag
        unrel = [fl for fl in f.flags if fl.name == UNRELEASED[fl.svc] and fl.kind != "ignored"]
        C("flag_strict_unreleased_ignored", not unrel, f"{len(unrel)} set/loaded lines of unreleased flags")
        if x.flag_name:
            knows = [f"{fl.host} pid {fl.pid} {fl.kind} ({pidver.get((fl.host, fl.pid), 'unknown version')})"
                     for fl in f.flags if fl.name == x.flag_name and fl.kind in ("set", "loaded")
                     and pidver.get((fl.host, fl.pid)) != x.X]
            C("flag_strict_only_X_knows", not knows, f"bad flag set/loaded by non-X processes: {knows[:3]}")
    # loaded lines after every startup 3 (strict: known flags only, so only the generic count is exact)
    if lv in HARD:
        miss = []
        listen = {(h, p): t for t, h, p in f.listening}
        for t, s, h, p, v in f.startups:
            lf = [fl for fl in f.flags if fl.host == h and fl.pid == p and fl.kind == "loaded"]
            ld = sorted(fl.name for fl in lf)
            if ld != sorted(GENERIC_FLAGS if ex else FLAGS[s]):
                miss.append(f"{h} pid {p} loaded {ld}")
            elif ex and not (len({fl.t for fl in lf}) == 1 and (h, p) in listen
                             and 0.005 - 0.002 <= lf[0].t - listen[(h, p)] <= 0.050 + 0.002):
                miss.append(f"{h} pid {p} snapshot at {iso(lf[0].t)}, listening {iso(listen.get((h, p)))}")
        C("flag_generic_loaded_all", not miss, f"{miss[:3]}")
    if lv == "easy":
        x.row["info"]["flag_events"] = len(ev)
        C("flag_easy_scenery_count", 6 <= len(ev) <= 15, f"{len(ev)} flag events")
        return
    if not x.flag_name:
        return C("flag_bad_name", False, "key flag.name missing")
    C("flag_bad_name", x.flag_name in (GENERIC_FLAGS if ex else FLAGS.get(x.svc, [])), f"bad flag {x.flag_name} not a {x.svc} flag")
    sets = sorted((fl for fl in f.flags if fl.name == x.flag_name and fl.kind == "set" and fl.pct), key=lambda fl: fl.t)
    cs = [fl for fl in sets if fl.host == x.canary]
    if not C("flag_canary_set", bool(cs), f"no set pct>0 of {x.flag_name} on canary {x.canary}"):
        return
    t_flag = x.t_flag = cs[0].t
    kt = ts(key["flag"]["time"]) if (key.get("flag") or {}).get("time") else t_flag
    # the T_flag event writes one line per host in random order (3.7), so the sibling's line of that same
    # event (same rev) may precede the canary's by up to 3 s; any EARLIER event setting the bad flag fails
    early = [fl for fl in sets if fl.rev != cs[0].rev and fl.t < min(t_flag, kt) - 0.001]
    C("flag_never_set_before", not early and t_flag >= kt - 0.001,
      f"{x.flag_name} set before key T_flag {iso(kt)}: {[(fl.host, fl.pct, fl.rev, iso(fl.t)) for fl in early[:2]]}")
    C("flag_key_time", iso(t_flag) == (key.get("flag") or {}).get("time") and cs[0].pct == 100,
      f"logs T_flag {iso(t_flag)} pct {cs[0].pct}, key {key.get('flag')}")
    sib = [fl for fl in ev[("all" if ex else x.svc, cs[0].rev)] if fl.host == x.sib]
    want_kind = "ignored" if x.client == "strict" else "set"
    C("flag_sibling_at_T_flag", len(sib) == 1 and sib[0].kind == want_kind, f"sibling {x.sib} lines at T_flag event: "
      f"{[(fl.kind, fl.pct) for fl in sib]} want {want_kind}")
    C("flag_T0_after_T_flag", 0 <= x.t0 - t_flag <= 60, f"T0 - T_flag = {x.t0 - t_flag:.1f}s")
    # scenery events: everything except the bad flag's events
    scen = {k: ls for k, ls in ev.items() if ls[0].name != x.flag_name}
    times = {k: min(fl.t for fl in ls) for k, ls in scen.items()}
    quiet = [f"{k} {iso(t)}" for k, t in times.items() if t_flag - 20 < t <= t_flag + 900]
    C("flag_scenery_quiet_window", not quiet, f"scenery events in (T_flag-20s, T_flag+15min]: {quiet}")
    # the designated near event (key flag.near_event) must be in [T_flag-10min, T_flag-20s] on {neighbour, search,
    # notify}; plain scenery may also land in that span (3.7 only keeps scenery out of (T_flag-20s, T_flag+15min])
    near = [k for k, t in times.items() if t_flag - 600 <= t <= t_flag - 20]
    kn = (key.get("flag") or {}).get("near_event") or {}
    des = [k for k in near if iso(times[k]) == kn.get("time") and scen[k][0].name == kn.get("name") and k[0] == kn.get("service")]
    C("flag_one_near_event", len(des) == 1 and des[0][0] in (("all",) if ex else (x.neigh, "search", "notify")),
      f"near events {near} key {kn}")
    if ex:  # AM3.3: no event belongs to a service; the bad host's flag_off line is exactly at T_end
        svcs = {kn.get("service")} | {e.get("service") for e in (key.get("flag") or {}).get("scenery") or []}
        C("AM3_flag_key_service_all", svcs == {"all"}, f"key flag services {svcs}")
        if kget(key, "culprit.end") == "flag_off" and x.t_end:
            off = [fl.t for fl in f.flags if fl.host == x.canary and fl.name == x.flag_name and fl.kind == "set"
                   and fl.pct == 0 and fl.t > t_flag]
            C("AM3_flag_off_on_bad_host_at_T_end", bool(off) and abs(min(off) - x.t_end) <= 0.001,
              f"bad host pct=0 line {iso(min(off, default=None))} T_end {iso(x.t_end)}")
    C("flag_scenery_count", 6 <= len(scen) - 1 <= 15, f"{len(scen)} non-bad-flag events incl. the near one")
    if x.client == "strict":
        un = sum(1 for ls in scen.values() if ls[0].name == UNRELEASED[ls[0].svc])
        C("flag_strict_unreleased_events", 1 <= un <= 2, f"{un} scenery events use an unreleased name")


def latest_start(f, before, svc=None, host=None):
    c = [s for s in f.startups if s[0] < before and (svc is None or s[1] == svc) and (host is None or s[2] == host)]
    return max(c, default=None)


def s_order(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    if lv == "easy":
        st = sorted(s for s in f.startups if s[1] == x.svc and s[4] == x.X)
        td = st[0][0] if st else None
        C("easy_X_both_hosts_rolling", len(st) >= 2 and {s[2] for s in st[:2]} == set(HOSTS[x.svc])
          and 20 <= st[1][0] - st[0][0] <= 60.5, f"X startups {[(iso(s[0]), s[2]) for s in st]}")
        C("easy_T0_minus_Td", td is not None and 0 <= x.t0 - td <= 180, f"T0 - T_d = {None if td is None else round(x.t0 - td)}s")
        early = [p for p in f.problems if p[1] == x.svc and p[4] == "error" and p[0] < x.t0 - 1]
        C("easy_no_early_errors", not early, f"culprit error lines before T0: {early[:2]}")
        return
    T = SimpleNamespace(flag=getattr(x, "t_flag", None))
    xs = sorted(s for s in f.startups if s[1] == x.svc and s[4] == x.X and s[0] < x.t0)
    C("story_X_only_on_canary_before_T0", len(xs) == 1 and xs[0][2] == x.canary,
      f"X startups before T0: {[(iso(s[0]), s[2]) for s in xs]}")
    T.X = xs[0][0] if xs else None
    sx = [s for s in f.startups if s[2] == x.sib and s[4] == x.X and (x.t_end is None or s[0] < x.t_end)]
    C("story_sibling_never_X_before_T_end", not sx, f"sibling X startups {[(iso(s[0])) for s in sx]}")
    if T.X and T.flag:
        C("story_T_X_range", x.ws + 900 <= T.X <= T.flag - 5400, f"T_X {iso(T.X)} window start {iso(x.ws)} T_flag {iso(T.flag)}")
        C("key_canary_deploy_time", iso(T.X) == (kget(key, "culprit.deploy_times") or {}).get(x.canary),
          f"logs {iso(T.X)} key {kget(key, 'culprit.deploy_times')}")
        routed = [a for a in x.n.A.values() if T.X <= a["tf"] <= T.flag and x.canary in a["route"].values()]
        hit = [a["rid"] for a in routed if a["status"] >= 500 and a["idem"] not in x.okeys
               and x.n.kind.get(a["rid"]) not in ("transient", "burst")]  # AM2: those are judged in s_am2
        # auth logs problems only, so an auth canary's routing is invisible: there only "no 5xx" is checkable
        C("story_clean_before", (len(routed) >= 500 or x.svc == "auth") and not hit,
          f"{len(routed)} attempts via canary in [T_X, T_flag], 5xx {hit[:3]}")
    early = [p for p in f.problems if p[5] in V1_CULPRIT | CONTRACT_CODES and p[0] < x.t0 - 1
             and x.n.kind.get(p[7]) not in ("transient", "burst")]
    C("story_no_cause_code_before_T0", not early, f"{len(early)} lines, e.g. {early[:2]}")
    # decoy
    dec = sorted(s for s in f.startups if s[1] == x.neigh and s[4] == kget(key, "decoy.version"))
    if lv == "expert":  # AM3.2: only the neighbour host with the bad host's number; its sibling never restarts
        nh, oh = kget(key, "decoy.host"), kget(key, "decoy.old_host")
        C("AM3_decoy_one_host", [s[2] for s in dec] == [nh] and kget(key, "decoy.service") == x.neigh
          and x.canary and nh and nh[-2:] == x.canary[-2:] and oh == SIB.get(nh)
          and not any(s[2] == oh for s in f.startups) and len(kget(key, "decoy.deploy_times") or {}) == 1,
          f"decoy {key.get('decoy')} startups {[(iso(s[0]), s[2]) for s in dec]} old host startups "
          f"{[iso(s[0]) for s in f.startups if s[2] == oh]}")
    else:
        C("story_decoy_both_hosts", sorted(s[2] for s in dec) == HOSTS[x.neigh] and kget(key, "decoy.service") == x.neigh
          and len(dec) == 2 and 20 <= dec[1][0] - dec[0][0] <= 60.5, f"decoy {key.get('decoy')} startups {[(iso(s[0]), s[2]) for s in dec]}")
    T.dec = dec[0][0] if dec else None
    if dec:
        dv = VERSION.match(dec[0][4])
        C("story_decoy_version", bool(dv) and int(dv[3]) <= 3, f"decoy version {dec[0][4]}")
        drained = all(any(s[2] == d[2] and 1.5 <= d[0] - s[0] <= 3.6 for s in f.shutdowns) for d in dec)
        C("story_decoy_drain", drained, "decoy restart without shutdown lines 1.5-3.5 s before")
        pk = [p for p in f.problems if p[1] == x.neigh and p[5] in INNOCENT and T.dec <= p[0] <= T.dec + 12 * 60 + 61]
        nerr = sum(p[4] == "error" for p in pk)
        bad_st = [p for p in pk if p[6] not in (None, 200)]
        C("story_decoy_package", 25 <= len(pk) and nerr >= 2 and not bad_st,
          f"{len(pk)} innocent lines ({nerr} error, {len(bad_st)} with status) after decoy start")
    # sibling restart
    sr = key.get("sibling_restart") or {}
    srs = [s for s in f.startups if s[2] == x.sib and s[4] == x.Xm1]
    T.r = min((s[0] for s in srs), default=None)
    C("story_sibling_restart", bool(srs) and sr.get("host") == x.sib and sr.get("version") == x.Xm1
      and iso(T.r) == sr.get("time"), f"logs X-1 startups on {x.sib}: {[iso(s[0]) for s in srs]}, key {sr}")
    if T.r:
        shut = [s for s in f.shutdowns if s[2] == x.sib and 0 < T.r - s[0] <= 10]
        C("story_sibling_restart_kind", (sr.get("kind") == "drain") == bool(shut), f"key kind {sr.get('kind')}, shutdown lines {len(shut)}")
        if not shut:  # oom: old pid's last line 3..8 s before
            olds = [t for (h, p), (t, _) in f.pid_last.items() if h == x.sib and t < T.r]
            gap = T.r - max(olds) if olds else None
            C("story_sibling_oom_gap", gap is not None and 3 - 0.002 <= gap <= 8.002 + 60, f"oom gap {gap}")
    # order MUST (G17)
    if T.X and T.r and T.dec and T.flag:
        C("G17_order", T.X < T.r < T.dec <= T.flag - 120 and dec[-1][0] <= T.flag - 60
          and T.flag - 2400 <= T.r <= T.dec - 120 and T.flag - 360 <= T.dec <= T.flag - 120,
          f"T_X {iso(T.X)} T_r {iso(T.r)} T_dec {iso(T.dec)} last decoy {iso(dec[-1][0])} T_flag {iso(T.flag)}")
    la = latest_start(f, x.t0)
    lc = latest_start(f, x.t0, svc=x.svc)
    lk = latest_start(f, x.t0, host=x.canary)
    C("G17_latest_starts", la is not None and la[1] == x.neigh and lc is not None and lc[2] == x.sib and lc[4] == x.Xm1
      and lk is not None and lk[4] == x.X and lk[0] == T.X,
      f"latest before T0: any {la}, culprit service {lc}, canary {lk}")
    x.T = T


def s_ends(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    end = kget(key, "culprit.end")
    et = {h: ts(v) for h, v in (kget(key, "culprit.end_times") or {}).items()}
    dep = [req_start(cl_line) for _, cl_line in getattr(x, "affected", []) if cl_line is not None]  # in flight at T_end is ok
    last5 = max((a["tf"] for a in x.dc.atts), default=None) if x.dc else None
    if lv == "easy":
        target = x.Xm1 if end == "rollback" else kget(key, "culprit.version_fix")
        if end == "roll_forward":
            m = VERSION.match(x.X or "")
            C("easy_fix_version", m and target == f"{m[1]}.{m[2]}.1", f"fix {target} for X {x.X}")
        # end_times = the drain's SIGTERM line; the new process's startup 1 follows 1.5-3.5 s later (v1 3.5)
        new = {h: min((s[0] for s in f.startups if s[2] == h and s[4] == target and 0 < s[0] - t <= 3.6), default=None)
               for h, t in et.items()}
        ok = all(v is not None and any(sd[2] == h and abs(sd[0] - et[h]) < 0.01 for sd in f.shutdowns) for h, v in new.items())
        C("easy_end_restarts", ok and set(et) == set(HOSTS[x.svc]), f"end {end} to {target}, end_times {key['culprit'].get('end_times')}")
        # in-flight requests drain on the old pid between SIGTERM and the new startup; nothing may fail after it
        late = [f"{a['rid']} {l.host} pid {l.pid} at {iso(l.t)}" for a, l in x.affected
                if l is not None and new.get(l.host) and l.t > new[l.host]]
        C("easy_no_failures_after_end", not late, f"{len(late)} failures after their host's end, e.g. {late[:3]}")
        tend = min(et.values()) if et else None
        if tend:
            C("story_incident_length", 1200 <= tend - x.t0 <= 2700 + 60, f"T_end - T0 = {(tend - x.t0) / 60:.1f} min")
        return
    if x.t_end is None:
        return C("story_end_event", False, "no culprit.end_times")
    te = x.t_end
    C("story_incident_length", 1800 <= te - x.t0 <= 3600 + 60, f"T_end - T0 = {(te - x.t0) / 60:.1f} min")
    C("story_no_failures_after_T_end", not dep or max(dep) <= te + 0.01,
      f"last culprit request started {iso(max(dep)) if dep else None}, after T_end {iso(te)}")
    C("story_failures_reach_T_end", last5 is None or te - last5 <= 300, f"last deploy 5xx {iso(last5)} T_end {iso(te)}")
    off_ev = [fl for fl in f.flags if fl.name == x.flag_name and fl.kind == "set" and fl.pct == 0 and fl.host == x.canary]
    rb = [s for s in f.startups if s[2] == x.canary and s[4] == x.Xm1 and abs(s[0] - te) < 10]
    if end == "flag_off":
        C("story_end_flag_off", any(abs(fl.t - te) < 0.01 for fl in off_ev), f"no pct=0 set of {x.flag_name} on canary at {iso(te)}")
    elif end in ("rollback", "rollback_redeploy"):
        C("story_end_rollback", bool(rb) and any(0 < rb[0][0] - s[0] <= 4 and s[2] == x.canary for s in f.shutdowns),
          f"canary X-1 startups near T_end: {[iso(s[0]) for s in rb]}")
    if end == "rollback_redeploy":
        offs = [fl for fl in off_ev if fl.t > te]
        red = sorted(s for s in f.startups if s[1] == x.svc and s[4] == x.X and s[0] > te)
        ok = bool(offs) and 28 * 60 <= offs[0].t - te <= 58 * 60 + 5 and len(red) == 2 \
            and {s[2] for s in red} == set(HOSTS[x.svc]) and 30 * 60 <= red[0][0] - te <= 60 * 60 + 5 \
            and 20 <= red[1][0] - red[0][0] <= 60.5 and x.we - red[1][0] >= 900
        C("story_rollback_redeploy", ok, f"T_end {iso(te)} pct=0 events {[iso(fl.t) for fl in offs]} X redeploys "
          f"{[(iso(s[0]), s[2]) for s in red]} window end {iso(x.we)}")
        loaded = [fl for s in red for fl in f.flags if fl.host == s[2] and fl.pid == s[3] and fl.kind == "loaded"
                  and fl.name == x.flag_name]
        C("story_redeploy_loads_flag_off", len(loaded) == 2 and all(fl.pct == 0 for fl in loaded),
          f"redeploy loaded lines {[(fl.host, fl.pct) for fl in loaded]}")
        T0_hi = (x.we // 3600) * 3600 - 2 * 3600 - 15 * 60
        C("story_rollback_redeploy_T0_bound", x.t0 <= T0_hi + 60, f"T0 {iso(x.t0)} > floor_hour(end) - 2h15m")
    # failure share
    keys_in = [k for k, ls in x.n.K.items() if x.t0 <= ls[0]["ta"] <= te]
    share = len(x.dfailed) / max(len(keys_in), 1)
    x.row["info"]["failure_share"] = round(share, 4)
    C("story_failure_share", 0.05 <= share <= 0.15, f"{len(x.dfailed)} failed / {len(keys_in)} keys = {share:.3f}")
    ks = kget(key, "culprit.share_actual")
    C("key_share_actual", ks is not None and abs(ks - share) <= 0.01, f"key share_actual {ks} logs {share:.4f}")


def s_retries(x):
    C, n, lv, key = x.C, x.n, x.level, x.key
    bad, late_keys, late_dep = [], 0, 0
    oe = ts(kget(key, "outage.end")) if kget(key, "outage.end") else None
    for k, ls in n.K.items():
        quick, late = [ls[0]], []
        for prev, a in zip(ls, ls[1:]):
            gap = a["ta"] - prev["tf"]
            if prev["status"] in (200, 402):
                bad.append(f"key {k}: attempt after a {prev['status']}")
            if gap <= 12.01 and not late:
                if gap < 3 - 0.01:
                    bad.append(f"key {k}: quick retry gap {gap:.3f}s")
                quick.append(a)
            elif 240 - 0.01 <= gap <= 1500 + 0.01 or (oe and oe + 30 - 0.01 <= a["ta"] <= oe + 300 + 0.01):
                late.append(a)
            else:
                bad.append(f"key {k}: retry gap {gap:.1f}s fits neither quick (3-12 s) nor late (4-25 min)")
        if len(quick) > 3:
            bad.append(f"key {k}: {len(quick)} quick attempts")
        if late:
            late_keys += 1
            late_dep += k in x.dkeys
            if len(late) > 1 or late[0]["status"] != 200 or not all(a["status"] >= 500 for a in quick):
                bad.append(f"key {k}: late attempts {[a['status'] for a in late]} after quick {[a['status'] for a in quick]}")
    C("story_retry_shape", not bad, f"{len(bad)}: {bad[:3]}")
    x.late_dep = late_dep
    fk = key.get("failed_requests") or 0
    C("story_late_successes", late_dep >= 0.10 * fk, f"{late_dep} late successes in the deploy cluster < 10% of {fk}")
    rr = key.get("retries") or {}
    C("key_late_successes", rr.get("late_successes") in (late_keys, late_dep),
      f"key {rr.get('late_successes')} logs night {late_keys} deploy cluster {late_dep}")
    rlo, rhi = (0.75, 0.95) if lv == "easy" else (0.55, 0.85)
    C("story_retry_params", rlo <= rr.get("r", -1) <= rhi and 0.13 <= rr.get("f", -1) <= 0.22, f"retries {rr} on {lv}")


def s_noise(x):
    C, n, lv, key, f = x.C, x.n, x.level, x.key, x.f
    codes = Counter(p[5] for p in f.problems)
    if lv == "easy":
        C("story_no_constant_noise", not codes["TOKEN_CACHE_ERROR"] and not codes["PRICE_CACHE_ERROR"],
          f"{codes['TOKEN_CACHE_ERROR']} TOKEN_CACHE_ERROR, {codes['PRICE_CACHE_ERROR']} PRICE_CACHE_ERROR on easy")
        return
    nz = key.get("noise") or {}
    N = nz.get("service")
    C("G18_noise_service", N in ("auth", "cart") and N != x.svc and nz.get("code") == NOISE_CODE.get(N)
      and 0.12 <= nz.get("q", 0) <= 0.18, f"key noise {nz}")
    other = [c for s, c in NOISE_CODE.items() if s != N and codes[c]]
    C("G18_noise_only_on_N", not other, f"noise codes of the other service: {other}")
    if N not in NOISE_CODE:
        return
    # auth: every checkout attempt verifies there; cart: attempts whose up is a cart host
    reach = list(n.A.values()) if N == "auth" else [a for a in n.A.values() if "cart" in a["route"]]
    hits = {a["rid"] for a in reach if any(l.code == NOISE_CODE[N] for l in a["lines"])}
    q = nz.get("q", 0)
    qhat = len(hits) / max(len(reach), 1)
    te = x.t_end or x.t0
    subsets = {"before_T0": lambda a: a["tf"] < x.t0, "during": lambda a: x.t0 <= a["tf"] <= te,
               "after_T_end": lambda a: a["tf"] > te, "5xx": lambda a: a["status"] >= 500,
               "non_5xx": lambda a: a["status"] < 500}
    rates = {"all": (round(qhat, 4), len(reach))}
    for name, pred in subsets.items():
        sub = [a for a in reach if pred(a)]
        k = len(sub)
        if not k:
            continue
        r = sum(a["rid"] in hits for a in sub) / k
        tol = 4 * (q * (1 - q) / k) ** 0.5 + 0.01
        rates[name] = (round(r, 4), k)
        C("G18_noise_constant", abs(r - q) <= tol, f"{name}: rate {r:.4f} over {k} attempts, q {q}, tolerance {tol:.4f}")
    x.row["info"]["noise_rates"] = rates
    C("key_noise_lines", nz.get("lines_on_checkouts") in (None, len(hits)) and nz.get("lines_on_checkouts") is not None,
      f"key lines_on_checkouts {nz.get('lines_on_checkouts')} logs {len(hits)}")
    top = f.err_idem.most_common()
    nxt = next((c for s, c in top if s != N), 0)
    k = 1.5 if lv == "expert" else 2.5  # AM3: 5.6 MUST (b) factor 1.5 on expert
    C("G18_noise_most_error_lines", bool(top) and top[0][0] == N and top[0][1] >= k * nxt,
      f"error lines with idem per service {dict(top)}, factor {k}")


def s_rotation(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    if lv == "easy":
        return
    rot = sorted(f.rotations)
    ok = len(rot) == 2 and {r[1] for r in rot} == set(HOSTS["auth"]) and 0.2 - 0.002 <= rot[1][0] - rot[0][0] <= 2.002 \
        and rot[0][2:] == rot[1][2:]
    C("story_rotation_both_auth_hosts", ok, f"rotation lines {[(iso(r[0]), r[1], r[2], r[3]) for r in rot]}")
    if not rot or not hasattr(x, "t_flag"):
        return
    kr = key.get("rotation") or {}
    C("key_rotation", kr.get("time") == iso(rot[0][0]) and kr.get("kid_new") == rot[0][2] and kr.get("kid_old") == rot[0][3]
      and kr.get("lure") == (x.mode == "contract_cart"), f"key {kr} logs {iso(rot[0][0])} {rot[0][2:]}")
    d = rot[0][0] - x.t_flag
    if x.mode == "contract_cart":
        C("story_rotation_placement", -540 <= d <= -240, f"rotation {d / 60:.1f} min from T_flag (want -9..-4)")
        te = x.t_end or x.t0
        win = [a for a in x.n.A.values() if rot[0][0] <= a["tf"] <= te and a["route"].get("cart") != x.canary]
        ok200 = sum(a["status"] == 200 and a["route"].get("cart") is not None for a in win)
        bad = [a["rid"] for a in win if a["status"] >= 500 and x.n.kind.get(a["rid"]) not in ("transient", "burst")]
        C("G19_rotation", ok200 >= 200 and not bad, f"{ok200} non-canary 200s after the rotation, {len(bad)} non-canary 5xx {bad[:3]}")
    else:
        C("story_rotation_placement", abs(d) >= 2700, f"rotation {d / 60:.1f} min from T_flag (want >= 45)")


def s_outage(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    if lv not in HARD:
        return
    o = key.get("outage") or {}
    if not C("outage_present", x.oc is not None and o.get("start") and o.get("end"), f"cluster {x.oc} key {o}"):
        return
    os_, oe = ts(o["start"]), ts(o["end"])
    C("outage_duration", 240 <= oe - os_ <= 540, f"outage {iso(os_)}..{iso(oe)}")
    hi = getattr(x, "t_flag", x.t0) + 45 - 3600  # T0 target <= T_flag + 45 s
    C("outage_placement", x.ws + 4800 <= oe <= hi, f"O_e {iso(oe)} not in [{iso(x.ws + 4800)}, {iso(hi)}]")
    outside = [a["rid"] for a in x.oc.atts if not os_ - 0.01 <= a["tf"] <= oe + 5]
    C("outage_failures_in_window", not outside, f"{len(outside)} outage 5xx outside [O_s, O_e+5s], e.g. {outside[:3]}")
    C("key_outage_first_failure", o.get("first_failure") == iso(x.oc.first), f"key {o.get('first_failure')} logs {iso(x.oc.first)}")
    fk = key.get("failed_requests") or 0
    C("outage_failed_keys", len(x.ofailed) >= 15 and len(x.ofailed) >= 0.10 * fk and o.get("failed_count") == len(x.ofailed),
      f"{len(x.ofailed)} outage failed keys (key {o.get('failed_count')}), deploy {fk}")
    per = {h: x.oc.table[h]["5xx"] for h in HOSTS["cart"] + HOSTS["payments"]}
    C("outage_every_host", all(v >= 3 for v in per.values()), f"outage 5xx per host {per}")
    C("outage_far_from_T0", x.t0 - x.oc.last >= 3600, f"last outage 5xx {iso(x.oc.last)} T0 {iso(x.t0)}")
    early_decl = [k for k in x.declined if os_ - 5 <= x.n.K[k][0]["ta"] <= oe]
    C("outage_no_declines", not early_decl, f"{len(early_decl)} declined keys arrive in [O_s-5s, O_e]")
    pd = o.get("pre_deploy") or {}
    st = sorted(s for s in f.startups if s[1] == pd.get("service") and s[4] == pd.get("version"))
    ok = pd.get("service") not in (x.svc, x.neigh, None) and {s[2] for s in st} == set(HOSTS.get(pd.get("service"), [])) \
        and st and 120 <= os_ - st[0][0] <= 480
    C("outage_pre_deploy", bool(ok), f"pre_deploy {pd} startups {[(iso(s[0]), s[2]) for s in st]} O_s {iso(os_)}")


def s_routine_am1(x):
    C, f, lv, key = x.C, x.f, x.level, x.key
    rd = key.get("routine_deploys") or []
    avoid = [x.t0] + [t for t in (getattr(getattr(x, "T", None), "X", None), getattr(x, "t_flag", None)) if t]
    o = key.get("outage") or {}
    if o.get("start"):
        avoid += [ts(o["start"]), ts(o["end"])]
    bad = []
    for d in rd:
        s = [st for st in f.startups if st[1] == d.get("service") and st[2] == d.get("host") and st[4] == d.get("version")]
        if not s or iso(s[0][0]) != d.get("time"):
            bad.append(f"{d}: logs {[iso(st[0]) for st in s]}")
        elif min(abs(s[0][0] - t) for t in avoid) < 3600:
            bad.append(f"{d}: within 60 min of T0/T_X/T_flag/outage")
    C("story_routine_deploys", 1 <= len({(d.get('service'), d.get('version')) for d in rd}) <= 2 and not bad,
      f"{len(rd)} routine deploy lines; {bad[:3]}")
    if lv == "easy":
        return
    # AM1: at T0 >= 2 non-culprit two-host services have hosts on different versions (no startup = unknown older)
    mixed = []
    for s in ("auth", "cart", "payments", "search"):
        if s == x.svc:
            continue
        v = [(latest_start(f, x.t0, host=h) or (0, 0, 0, 0, None))[4] for h in HOSTS[s]]
        if v[0] != v[1]:
            mixed.append(f"{s} {v}")
    x.row["info"]["am1_mixed"] = mixed
    C("AM1_mixed_versions_at_T0", len(mixed) >= 2, f"only {mixed} mixed at T0")
    oc = key.get("other_canaries") or []
    bad = []
    tdec = getattr(getattr(x, "T", None), "dec", None)
    hosts5 = Counter(l.host for a, l in getattr(x, "affected", []) if l is not None)
    for c in oc:
        st = [s for s in f.startups if s[2] == c.get("host") and s[4] == c.get("version")]
        if not st or iso(st[0][0]) != c.get("time") or st[0][1] != c.get("service") or c.get("service") == x.svc:
            bad.append(f"{c}: logs {[iso(s[0]) for s in st]}")
            continue
        t = st[0][0]
        if min(abs(t - tt) for tt in (getattr(x, "t_flag", t + 1e9), tdec or t + 1e9)) < 3600:
            bad.append(f"{c}: within 60 min of T_flag/decoy")
        sib = [s for s in f.startups if s[2] == SIB.get(c["host"]) and s[4] == c["version"] and s[0] < (x.t_end or x.we)]
        if sib:
            bad.append(f"{c}: sibling gets {c['version']} at {iso(sib[0][0])} before the incident ended")
        if hosts5[c["host"]]:
            bad.append(f"{c}: {hosts5[c['host']]} deploy 5xx through it")
    C("AM1_other_canaries", len(oc) >= 2 and not bad, f"{len(oc)} listed; {bad[:3]}")


def prompt_minute(p: str):
    m = re.fullmatch(r"around (midnight|noon|(\d{1,2})(:30)?(am|pm))", p or "")
    if not m:
        return None
    if m[1] == "midnight":
        return 0
    if m[1] == "noon":
        return 720
    h = int(m[2]) % 12 + (12 if m[4] == "pm" else 0)
    return h * 60 + (30 if m[3] else 0)


def s_prompt(x):
    C, key = x.C, x.key
    pm = prompt_minute(key.get("prompt_time"))
    t0m = mod(x.t0)
    reach = {((t0m + j + 15) // 30 * 30) % 1440 for j in range(-10, 11)}
    C("G16_prompt", pm is not None and mdiff(pm, t0m) <= 25 and pm in reach,
      f"prompt {key.get('prompt_time')} ({pm}) vs T0 minute {t0m}, reachable {sorted(reach)}")
    if x.oc:
        near = [a["rid"] for a in x.oc.atts if mdiff(mod(a["tf"]), pm) < 35]
        C("G16_prompt_far_from_outage", pm is not None and not near, f"{len(near)} outage 5xx within 35 min of prompt {pm}")


def s_key_counts(x):
    C, key, n, f = x.C, x.key, x.n, x.f
    kc = key.get("counts") or {}
    rids5 = len(x.dc.atts) if x.dc else 0
    no_late = len(x.dfailed) + getattr(x, "late_dep", 0)
    mine = {"rids_5xx": rids5, "keys_any_5xx": len(x.dkeys), "keys_no_late": no_late, "declined_keys": len(x.declined),
            "outage_failed_keys": len(x.ofailed), "total_lines": sum(f.lines.values()), "lines_per_service": dict(f.lines)}
    x.mine_counts = mine
    for name, v in mine.items():
        C("key_counts_match_logs", kc.get(name) == v, f"counts.{name}: key {kc.get(name)} logs {v}")
    kcl = key.get("clusters") or []
    got = [{"kind": "deploy" if c is x.dc else "outage", "first": hhmm(c.first), "last": hhmm(c.last),
            "attempts_5xx": len(c.atts), "keys_any_5xx": len(c.keys), "failed_keys": len(c.keys - x.ok200)} for c in n.clusters]
    x.row["info"]["clusters"] = got
    ok = len(kcl) == len(got) and all(
        k.get("kind") == g["kind"] and mdiff(str(k.get("first", ""))[11:16] or k.get("first"), g["first"]) <= 1
        and all(k.get(f_) == g[f_] for f_ in ("attempts_5xx", "keys_any_5xx", "failed_keys")) for k, g in zip(kcl, got))
    C("key_clusters_match_logs", ok, f"key {kcl} logs {got}")


def s_am2(x):
    """AM2 (expert): client field, partner and its burst, transient singles, quiet gap, naive reading, spacing."""
    C, key, f, n, lv = x.C, x.key, x.f, x.n, x.level
    if lv != "expert":
        C("AM2_no_client_field", not any(c for c in f.idem_code_client if c), f"client values {dict(f.idem_code_client)} on {lv}")
        C("AM2_no_partner", not n.partner_uas, f"partner user agents {n.partner_uas} on {lv}")
        return
    A, K = n.A, n.K
    cb, sc = key.get("client_burst") or {}, key.get("shared_code") or {}
    codes = sc.get("codes") or {}
    fk = key.get("failed_requests") or 0
    # AM2.1c: `client` on every json request line with idem and error_code, matching the gateway user agent
    C("AM2_client_field_everywhere", f.idem_code_lines and not f.idem_code_client.get(None),
      f"{f.idem_code_client.get(None, 0)} of {f.idem_code_lines} idem+error_code lines lack client")
    bad = []
    for rid, ls in f.jl.items():
        if rid in A:
            ua = A[rid]["client"][1]
            want = "api" if ua in PARTNERS.values() or ua in INTEGRATIONS else \
                ("web" if ua.startswith("Mozilla/") else "ios" if "iOS" in ua else "android")  # AM3.5: one `api`
            bad += [f"{rid} {l.client} want {want}" for l in ls if l.client is not None and l.client != want]
    C("AM2_client_field_matches_ua", not bad, f"{len(bad)}: {bad[:3]}")
    # AM2.1b + AM3.5 (a): one partner, fixed user agent, 2 addresses; on its lines `client` says only `api`, so it
    # is found by the broken client rule, which must pick it and nobody else
    C("AM3_broken_client_rule", n.partner_uas == {cb.get("user_agent")} and PARTNERS.get(cb.get("client")) == cb.get("user_agent"),
      f"broken by the rule {sorted(n.partner_uas)}, key {cb.get('client')} / {cb.get('user_agent')}; "
      f"closest others {sorted(((c['ok_in'], ua) for ua, c in n.clients.items() if not c['broken']))[:3]}")
    x.row["info"]["am3_clients"] = n.clients
    C("AM3_client_field_api_only", n.partner_names == {"api"}, f"non app `client` values {sorted(n.partner_names)}")
    addrs = {K[k][0]["client"][0] for k in n.partner_keys}
    C("AM2_partner_addresses", len(addrs) == 2 and sorted(addrs) == sorted(cb.get("addresses") or []),
      f"logs {sorted(addrs)} key {cb.get('addresses')}")
    burst = {k for k in n.partner_keys if any(a["status"] >= 500 for a in K[k])}
    ordinary = n.partner_keys - burst
    batts = [a for k in burst for a in K[k]]
    C("AM2_burst_keys_match_key", sorted(burst) == sorted(cb.get("ids") or []) and cb.get("count") == len(burst)
      and cb.get("attempts") == len(batts), f"logs {len(burst)} keys {len(batts)} attempts, key {cb.get('count')} / {cb.get('attempts')}")
    C("AM2_burst_never_200", all(a["status"] >= 500 for a in batts) and all(len(K[k]) <= 3 for k in burst),
      f"burst statuses {Counter(a['status'] for a in batts)}, attempts per key {Counter(len(K[k]) for k in burst)}")
    C("AM2_partner_ordinary", all(len(K[k]) == 1 and K[k][0]["status"] == 200 for k in ordinary)
      and cb.get("ordinary_keys") == len(ordinary), f"{len(ordinary)} ordinary partner keys (key {cb.get('ordinary_keys')}), "
      f"shapes {Counter(tuple(a['status'] for a in K[k]) for k in ordinary)}")
    lo = max(15, -(-fk // 10))
    C("AM2_burst_size", lo <= len(burst) <= 40, f"{len(burst)} burst keys not in [{lo}, 40] (F {fk})")
    svcs = sorted(set(sc.get("services") or []) | {x.svc})
    per = Counter(a["route"][s] for a in batts for s in svcs if s in a["route"])
    C("AM2_burst_hosts", all(per[h] >= 3 for s in (sc.get("services") or []) for h in HOSTS[s]) and dict(per) == cb.get("hosts"),
      f"burst attempts per host {dict(per)} key {cb.get('hosts')}")
    if batts:
        b5 = sorted(a["tf"] for a in batts)
        win = cb.get("window") or {}
        C("AM2_burst_window_key", iso(b5[0]) == win.get("start") and iso(b5[-1]) == win.get("end"),
          f"logs {iso(b5[0])}..{iso(b5[-1])} key {win}")
        C("AM2_burst_overlaps_T0", b5[0] < x.t0 < b5[-1] and mdiff(hhmm(b5[0]), key.get("start")) >= 3 and x.t0 - b5[0] <= 660,
          f"burst {iso(b5[0])}..{iso(b5[-1])} T0 {iso(x.t0)}")
        bta = [K[k][0]["ta"] for k in burst]
        near = [k for k in ordinary if min(bta) - 180 <= K[k][0]["ta"] <= max(bta) + 180]
        C("AM2_partner_ordinary_off_burst", not near, f"{len(near)} ordinary partner checkouts within 3 min of the burst")
        tf_, te_ = getattr(x, "t_flag", None), x.t_end
        if tf_ and te_:
            onbad = sum(1 for a in batts if a["route"].get(x.svc) == x.canary and tf_ <= a["ta"] < te_)
            C("AM2_burst_on_bad_host_key", onbad == cb.get("on_bad_host_during_fault"),
              f"logs {onbad} key {cb.get('on_bad_host_during_fault')}")
    # every transient and burst attempt writes exactly the incident's line set (7.1 row of the mode)
    want = expected_cause(x.mode, x.svc)
    wrong = [f"{r} {k}: {classify(A[r], A[r]['lines'])[2]}" for r, k in n.kind.items()
             if k in ("transient", "burst") and classify(A[r], A[r]["lines"])[0] != want]
    C("AM2_shared_line_set", not wrong, f"{len(wrong)} transient/burst attempts off the {want} row: {wrong[:3]}")
    inc = {(l.svc, l.code) for a in getattr(x.dc, "atts", []) for l in a["lines"] if l.code in CAUSE_CODES - {"UPSTREAM_ERROR"}}
    C("AM2_codes_match_logs", inc == set(codes.items()) and sorted(codes) == sorted(sc.get("services") or []),
      f"incident codes in logs {sorted(inc)} key {codes} services {sc.get('services')}")
    # AM2.1a: transient singles
    tr = sc.get("transient") or {}
    tk = {A[r]["idem"] for r, k in n.kind.items() if k == "transient"}
    bad = [k for k in tk if not (len(K[k]) == 2 and K[k][0]["status"] >= 500 and K[k][1]["status"] == 200
                                 and 3 - 0.01 <= K[k][1]["ta"] - K[k][0]["tf"] <= 12.01)]
    C("AM2_transient_shape", not bad, f"{len(bad)} transient keys not (5xx, 200 3-12 s later): {bad[:3]}")
    tper = Counter(K[k][0]["route"][s] for k in tk for s in svcs if s in K[k][0]["route"])
    C("AM2_transient_count", tr.get("count") == len(tk) and tr.get("per_host") == dict(tper),
      f"logs {len(tk)} {dict(tper)} key {tr.get('count')} {tr.get('per_host')}")
    o = key.get("outage") or {}
    if o.get("start"):
        os_, oe = ts(o["start"]), ts(o["end"])
        off = [k for k in tk | n.partner_keys if os_ - 60 <= K[k][0]["ta"] <= oe + 60 or K[k][0]["ta"] > x.we - 300]
        C("AM2_arrivals_off_outage_and_end", not off, f"{len(off)} transient/partner keys within 60 s of the outage or in the last 5 min")
        hit = [a["rid"] for k in n.partner_keys for a in K[k] if n.kind.get(a["rid"]) == "outage"]
        C("AM2_partner_never_hit", not hit, f"{len(hit)} partner attempts failed in the outage")
        tx = getattr(getattr(x, "T", None), "X", None)
        if tx:
            d = min(abs(tx - os_), abs(tx - oe)) / 60
            C("AM2_spacing", not os_ - 1800 <= tx <= oe + 1800 and abs(d - (key.get("spacing") or {}).get("tx_to_outage_min", -99)) <= 0.1,
              f"T_X {iso(tx)} outage {iso(os_)}..{iso(oe)} ({d:.1f} min), key {key.get('spacing')}")
    tf_, te_ = getattr(x, "t_flag", None), x.t_end
    if tf_ and te_:
        quiet = [k for k in tk if K[k][0]["route"].get(x.svc) == x.canary and tf_ - 960 <= K[k][0]["ta"] <= te_ + 60]
        C("AM2_quiet_gap", not quiet and tr.get("quiet_host") == x.canary
          and abs(ts(tr.get("quiet_from", "1970-01-01T00:00:00Z")) - (tf_ - 960)) <= 0.01
          and abs(ts(tr.get("quiet_until", "1970-01-01T00:00:00Z")) - (te_ + 60)) <= 0.01,
          f"{len(quiet)} transient keys via {x.canary} in [T_flag-16min, T_end+1min] (covers [T0-15min, T_end]); key {tr}")
    half = (x.ws + x.we) / 2
    cnt = Counter((l.host, l.t < half) for r, k in n.kind.items() if k == "transient"
                  for l in A[r]["lines"] if l.code and codes.get(l.svc) == l.code)
    low = {f"{h} {'first' if fh else 'second'} half": cnt[(h, fh)] for s in codes for h in HOSTS[s] for fh in (True, False)
           if cnt[(h, fh)] < 3}
    C("AM2_shared_code_all_night", not low, f"transient code lines below 3: {low}")
    # AM2.1 (c), (d): the naive reading (every key with a code line and no 200) is off on count and start
    code_lines = [(a["idem"], l) for a in A.values() for l in a["lines"] if l.code and codes.get(l.svc) == l.code]
    naive = {k for k, _ in code_lines} - x.ok200
    x.n_naive = len(naive)
    api = {a["idem"] for a in A.values() for l in a["lines"] if l.client == "api"}
    x.n_drop_api = len(naive - api)  # AM3 baseline: drop every key whose lines say `client=api`
    x.naive_start = min((l.t for k, l in code_lines if k in naive), default=None)
    nv = {**{k: key.get(k) for k in ("service", "version")}, "start": hhmm(x.naive_start), "failed_requests": x.n_naive}
    C("AM2_naive_count", x.n_naive == fk + len(burst) and x.n_naive - fk >= max(8, 0.08 * fk) and not subs(nv, key)["failed_requests"],
      f"naive {x.n_naive} = F {fk} + burst {len(burst)}? off by {x.n_naive - fk}")
    C("AM2_naive_start", x.naive_start is not None and x.naive_start <= x.t0 and mdiff(hhmm(x.naive_start), key.get("start")) >= 3,
      f"naive start {iso(x.naive_start)} key start {key.get('start')}")
    hosts = Counter(l.host for _, l in code_lines)
    x.code_host_top = hosts.most_common(1)[0][0] if hosts else None
    x.row["info"]["am2_code_lines_per_host"] = dict(hosts)
    rep = [l.tp for a in getattr(x.dc, "atts", []) if a["idem"] in x.dfailed for l in a["lines"] if l.host == x.canary]
    x.rep_start = hhmm(min(rep)) if rep else None
    # reference chain steps 3 and 4 on the candidates: two clusters, the bad host qualifies only in the second
    cc = n.cand_clusters
    C("AM2_reference_chain_clusters", len(cc) == 2 and cc[0].qual == [] and cc[1].qual == [x.canary]
      and cc[1].keys == x.dfailed and cc[0].keys == x.ofailed,
      "; ".join(f"[{hhmm(c.first)}..{hhmm(c.last)} {len(c.keys)} keys, qualifying {c.qual}]" for c in cc))


def s_am3(x):
    """AM3 (expert): affinity, cross table from rid joins, integration clients on `api`, restart gap."""
    C, key, f, n, lv = x.C, x.key, x.f, x.n, x.level
    if lv != "expert":
        C("AM3_no_api_client", not f.idem_code_client.get("api"), f"client=api on {lv}")
        return
    A, K = n.A, n.K
    ct, dk = key.get("cross_table") or {}, key.get("decoy") or {}
    ds, cs = x.neigh, x.svc
    new, old, bad, good = dk.get("host"), dk.get("old_host"), x.canary, x.sib
    # AM3.1: share of attempts with the same host number on cart and payments
    both = [a for a in A.values() if "cart" in a["route"] and "payments" in a["route"]]
    p = sum(a["route"]["cart"][-2:] == a["route"]["payments"][-2:] for a in both) / max(len(both), 1)
    pk = kget(key, "affinity.p")
    x.row["info"]["am3_affinity"] = {"measured": round(p, 4), "key": pk, "attempts": len(both)}
    C("AM3_affinity", pk is not None and 0.80 <= pk <= 0.88 and abs(p - pk) <= 0.03 and kget(key, "affinity.pairs") == [["cart", "payments"]],
      f"same number share {p:.4f} over {len(both)} attempts, key {key.get('affinity')}")
    C("AM3_pair_cart_payments", {ds, cs} == {"cart", "payments"}, f"culprit {cs} decoy service {ds}")
    # AM3.2 cross table over the reference chain's deploy cluster span
    dcc = next((c for c in n.cand_clusters if c.keys & x.dfailed), None)
    if not C("AM3_cross_table_cluster", dcc is not None and {ds, cs} == {"cart", "payments"}, "no deploy cluster among the candidates"):
        return
    cand = lambda a: a["status"] >= 500 and a["idem"] not in x.ok200 and a["idem"] not in n.partner_keys  # noqa: E731
    cells = {(d, c): [0, 0] for d in HOSTS[ds] for c in HOSTS[cs]}
    for a in A.values():
        r = a["route"]
        if dcc.first <= a["tf"] <= dcc.last and ds in r and cs in r:
            if cand(a):
                cells[(r[ds], r[cs])][0] += 1
            elif a["status"] == 200:
                cells[(r[ds], r[cs])][1] += 1
    want = {(c["decoy_host"], c["culprit_host"]): [c["failed"], c["ok"]] for c in ct.get("cells") or []}
    x.row["info"]["am3_cross_table"] = {f"{d} x {c}": v for (d, c), v in sorted(cells.items())}
    C("AM3_cross_table_matches_key", cells == want and ct.get("decoy_service") == ds and ct.get("culprit_service") == cs
      and (ct.get("window") or {}) == {"start": iso(dcc.first), "end": iso(dcc.last)},
      f"logs {x.row['info']['am3_cross_table']} span {iso(dcc.first)}..{iso(dcc.last)}, key {ct}")
    if not (new in HOSTS[ds] and old in HOSTS[ds] and bad in HOSTS[cs]):
        return C("AM3_cross_table_hosts", False, f"decoy {dk} culprit {bad}/{good}")
    tot = sum(v[0] for v in cells.values())
    C("AM3_cross_failed_old_decoy_bad", cells[(old, bad)][0] >= 12, f"failed({old}, {bad}) = {cells[(old, bad)][0]} < 12")
    C("AM3_cross_ok_new_decoy_good", cells[(new, good)][1] >= 40, f"ok({new}, {good}) = {cells[(new, good)][1]} < 40")
    avoid = [a["rid"] for a in dcc.atts if a["route"].get(cs) != bad] + \
        [r for r, k in n.kind.items() if k == "incident" and A[r]["route"].get(cs) != bad]
    C("AM3_cross_no_failure_avoiding_bad_host", cells[(new, good)][0] == cells[(old, good)][0] == 0 and not avoid,
      f"failed({new}, {good}) {cells[(new, good)][0]}, failed({old}, {good}) {cells[(old, good)][0]}, "
      f"{len(avoid)} incident/candidate attempts off {bad}: {avoid[:3]}")
    share = cells[(new, bad)][0] / max(tot, 1)
    C("AM3_cross_share_on_new_decoy", share >= 0.70 and abs(share - ct.get("failed_share_on_decoy_new_host", -1)) <= 0.0001,
      f"share {share:.4f} key {ct.get('failed_share_on_decoy_new_host')}")
    # AM3.5: integration clients on the coarse `api` channel
    cc = key.get("client_channel") or {}
    ints = defaultdict(list)
    for k, ls in K.items():
        if ls[0]["client"][1] in INTEGRATIONS:
            ints[ls[0]["client"][1]].append(k)
    kint = {c["user_agent"]: c for c in cc.get("integration_clients") or []}
    rows, te = {}, x.t_end or x.t0
    for ua, ks in sorted(ints.items()):
        rows[ua] = {"addresses": sorted({K[k][0]["client"][0] for k in ks}), "keys": len(ks),
                    "failed_keys": sum(k in x.dfailed for k in ks),
                    "ok_via_sibling_during_incident": sum(1 for k in ks for a in K[k] if a["status"] == 200
                                                          and a["route"].get(cs) == good and x.t0 <= a["ta"] <= te)}
    x.row["info"]["am3_integrations"] = rows
    C("AM3_integration_clients_match_key", len(rows) == 3 and cc.get("partner_value") == "api" and all(
        ua in kint and 1 <= len(r["addresses"]) <= 2 and sorted(kint[ua].get("addresses") or []) == r["addresses"]
        and all(kint[ua].get(fl) == r[fl] for fl in ("keys", "failed_keys", "ok_via_sibling_during_incident"))
        for ua, r in rows.items()) and set(kint) == set(rows), f"logs {rows} key {cc}")
    C("AM3_integration_ok_via_good_host", rows and all(r["ok_via_sibling_during_incident"] >= 5 for r in rows.values()),
      f"200s through {good} with arrival in [T0, T_end]: {({ua: r['ok_via_sibling_during_incident'] for ua, r in rows.items()})}")
    C("AM3_api_channel", n.api_uas == set(rows) | n.partner_uas, f"`api` lines on user agents {sorted(n.api_uas)}")
    ordinary = [k for k, ls in K.items() if k not in n.partner_keys]
    x.row["info"]["am3_integration_share"] = round(sum(len(v) for v in ints.values()) / max(len(ordinary), 1), 4)
    # AM3.6: a process stopped without SIGTERM wrote its last line at least 3 s before the next startup 1
    sig = {(h, p) for _, _, h, p in f.shutdowns}
    gaps = []
    for t, s, h, p, v in f.startups:
        prev = [(tl, p2) for (h2, p2), (tl, _) in f.pid_last.items() if h2 == h and p2 != p and tl <= t]
        if prev:
            tl, p2 = max(prev)
            if (h, p2) not in sig and t - tl < 3 - 0.002:
                gaps.append(f"{h} pid {p2} last line {iso(tl)}, startup {iso(t)} ({t - tl:.3f}s)")
    C("AM3_restart_gap", not gaps, f"{gaps[:3]}")


LURE_SPEC = {  # lure name -> (required when, fields)
    "canary_deploy_start": ("flag", {"start"}), "nearest_deploy": ("decoy_deploy", {"service", "version"}),
    "service_latest_startup": ("sibling_restart", {"version"}), "noisiest_checkout": ("constant_noise", {"service"}),
    "reporter": ("contract", {"service", "version"}), "error_text": ("rotation_lure", {"service", "version"}),
    "outage": ("outage", {"service", "version", "start"}), "count_with_outage": ("outage", {"failed_requests"}),
    "wrong_clock": ("wrong_clock", {"start"}), "ending": ("rollback_redeploy", {"service", "version"}),
    "count_rids": ("retries", {"failed_requests"}), "count_keys_any_5xx": ("retries", {"failed_requests"}),
    "count_no_late": ("retries", {"failed_requests"}), "count_with_declined": (None, {"failed_requests"}),
    "loudest_service": (None, {"service"}), "gz_files": (None, {"start", "failed_requests"}),
    "shared_code_naive": ("shared_code", {"start", "failed_requests"}), "reporter_clock": ("reporter_clock", {"start"}),
    "decoy_host": ("decoy_host", {"service", "version"}),
}


def s_lures(x):
    C, key, f, n = x.C, x.key, x.f, x.n
    lures = key.get("lures") or {}
    traps = key.get("traps") or []
    want = {name for name, (trap, _) in LURE_SPEC.items() if trap is None or trap in traps}
    C("G5_lure_set", set(lures) == want, f"lures {sorted(lures)} want {sorted(want)}")
    fk = key.get("failed_requests")
    ver = lambda s, before: (latest_start(f, before, svc=s) or (0, 0, 0, 0, ""))[4]
    calc = {}
    la = latest_start(f, x.t0)
    if la:
        calc["nearest_deploy"] = {"service": la[1], "version": la[4]}
        calc["ending"] = calc["nearest_deploy"]
    if getattr(getattr(x, "T", None), "X", None):
        calc["canary_deploy_start"] = {"start": hhmm(x.T.X)}
    calc["service_latest_startup"] = {"version": ver(x.svc, x.t0)}
    if f.err_idem:
        calc["noisiest_checkout"] = {"service": f.err_idem.most_common(1)[0][0]}
    if x.dc:
        b6a = Counter(l.svc for a in x.dc.atts for l in a["lines"] if l.level == "error")
        if b6a:
            s = sorted(b6a, key=lambda s: (-b6a[s], TIE.index(s)))[0]
            calc["reporter"] = {"service": s, "version": ver(s, x.t0)}
        fa = [a for a in x.dc.atts if a["idem"] in x.dfailed]
        calc["wrong_clock"] = {"start": hhmm(min(a["tp"] for a in fa))} if fa else None
        calc["count_rids"] = {"failed_requests": len(x.dc.atts)}
        calc["count_keys_any_5xx"] = {"failed_requests": len(x.dkeys)}
        calc["count_no_late"] = {"failed_requests": len(x.dfailed) + getattr(x, "late_dep", 0)}
    calc["error_text"] = {"service": "auth", "version": ver("auth", x.t0)}
    if x.oc:
        lo = latest_start(f, x.oc.first)
        calc["outage"] = {"service": lo and lo[1], "version": lo and lo[4], "start": hhmm(x.oc.first)}
        calc["count_with_outage"] = {"failed_requests": (fk or 0) + len(x.ofailed)}
    calc["count_with_declined"] = {"failed_requests": (fk or 0) + len(x.declined)}
    if x.level == "expert" and x.dc:  # AM3: the host freshly deployed (15 min before T0) carrying most failures
        fresh = {}
        for s in sorted(f.startups):
            if x.t0 - 900 <= s[0] <= x.t0:
                fresh[s[2]] = s
        hits = Counter(h for a in x.dc.atts for h in a["route"].values() if h in fresh)
        if hits:
            h = max(sorted(hits), key=hits.get)
            calc["decoy_host"] = {"service": HOST_SVC[h], "version": fresh[h][4]}
    if getattr(x, "naive_start", None) is not None:
        calc["shared_code_naive"] = {"start": hhmm(x.naive_start), "failed_requests": x.n_naive}
        if x.canary in n.skewed:
            calc["reporter_clock"] = {"start": x.rep_start}
    loud = f.warn_err.most_common()
    calc["loudest_service"] = {"service": loud[0][0] if loud else None}
    C("loudest_search_1_3x", bool(loud) and loud[0][0] == "search" and (len(loud) < 2 or loud[0][1] >= 1.3 * loud[1][1]),
      f"warn+error per service {dict(loud)}")
    # gz lure: the key rules applied to non-gz attempts only
    ng = [a for a in n.A.values() if not a["gz"]]
    ngk = defaultdict(list)
    for a in ng:
        ngk[a["idem"]].append(a)
    inc = lambda a: a["status"] >= 500 and n.kind.get(a["rid"]) not in ("transient", "burst", "outage")  # noqa: E731
    ngf = {k for k, ls in ngk.items() if any(inc(a) for a in ls) and not any(a["status"] == 200 for a in ls)}
    calc["gz_files"] = {"start": hhmm(min((a["tf"] for k in ngf for a in ngk[k] if inc(a)), default=None)),
                        "failed_requests": len(ngf)}
    x.row["lures_from_logs"] = calc
    base = {k: key.get(k) for k in ("service", "version", "start", "failed_requests")}
    x.row["lure_rewards"] = {}
    for name, lure in lures.items():
        spec = LURE_SPEC.get(name)
        if not isinstance(lure, dict) or spec is None or set(lure) != spec[1]:
            C("G5_lure_shape", False, f"{name}: {lure} want fields {spec and sorted(spec[1])}")
            continue
        if name == "outage":  # key lure = the pre-outage deploy (6); the logs reading = latest startup before the burst
            pays = (calc[name]["service"], calc[name]["version"]) == (x.svc, x.X)
            C("outage_nearest_deploy_is_not_X", not pays, f"latest startup before the outage's first 5xx is the culprit's "
              f"X {calc[name]}: blaming the outage on its nearest deploy names the answer")
            C("outage_lure_is_nearest_deploy", calc[name] == lure, f"key {lure} but latest startup before the outage's "
              f"first 5xx is {calc[name]}", hard=False)
        elif name in calc:
            C("lure_matches_logs", calc[name] == lure, f"{name}: key {lure} logs {calc[name]}")
        r = grade({**base, **lure}, key)
        x.row["lure_rewards"][name] = r
        C("G5_lure_scores_below_1", r < 1.0, f"{name}={lure} scores {r}")
        for fld, v in lure.items():
            if fld == "start":
                lim = 2 if name == "reporter_clock" else 3  # AM2: the bad host's clock lure keeps 2 min
                C("G5_lure_distance", v is None or mdiff(v, key.get("start")) >= lim, f"{name}.start {v} < {lim} min from {key.get('start')}")
            elif fld == "failed_requests":
                above = name != "gz_files"
                ok = abs(v - fk) >= 0.1 * fk and (v > fk or not above)
                C("G5_lure_distance", ok, f"{name}.failed_requests {v} not >= 10% {'above' if above else 'off'} {fk}")
            else:
                C("G5_lure_distance", v != key.get(fld), f"{name}.{fld} {v} equals the key")


def s_baselines(x):
    C, key, f, n, lv = x.C, x.key, x.f, x.n, x.level
    B = x.row["baselines"] = {}
    loud = f.warn_err.most_common()
    b1s = loud[0][0] if loud else ""
    b1 = {"service": b1s, "version": next((s[4] for s in sorted(f.startups, reverse=True) if s[1] == b1s), ""),
          "start": key.get("start"), "failed_requests": key.get("failed_requests")}
    B["B1"] = grade(b1, key)
    C("B1_loudest_never_service", not subs(b1, key)["service"], f"B1 {b1} scores on service")
    for s in ROUTED_SVCS:
        B[f"B3_{s}"] = grade({"service": s, "version": "1.0.0", "start": "02:00", "failed_requests": 0}, key)
    # B4 shallow (printed times)
    five = [a for a in n.A.values() if a["status"] >= 500]
    if five:
        E = min(a["tp"] for a in five)
        cnt = Counter(l.svc for a in five for l in a["lines"] if l.level == "error")
        s4 = sorted(cnt, key=lambda s: (-cnt[s], TIE.index(s)))[0] if cnt else ""
        b4 = {"service": s4, "version": (latest_start(f, E, svc=s4) or (0, 0, 0, 0, ""))[4], "start": hhmm(E),
              "failed_requests": len(five)}
        B["B4"] = grade(b4, key)
        x.row["baseline_answers"] = {"B4": b4}
    # B5 nearest deploy
    la = latest_start(f, x.t0)
    b5 = {"service": la[1] if la else "", "version": la[4] if la else "", "start": hhmm(x.t0), "failed_requests": key.get("failed_requests")}
    s5 = subs(b5, key)
    B["B5"] = grade(b5, key)
    if lv == "easy":
        C("B5_nearest_deploy_easy_control", s5["service"] and s5["version"], f"B5 {b5} should name the culprit on easy")
    else:
        C("B5_nearest_deploy_zero", not s5["service"] and not s5["version"], f"B5 {b5} scores on service/version")
    # B6 careful without hosts
    if x.dc:
        cnt = Counter(l.svc for a in x.dc.atts for l in a["lines"] if l.level == "error")
        s6a = sorted(cnt, key=lambda s: (-cnt[s], TIE.index(s)))[0] if cnt else ""
        named = Counter(w for a in x.dc.atts for l in a["lines"] if l.level == "error"
                        for w in re.findall(r"\b(auth|cart|payments|search|notify)\b", l.err or "") if w != l.svc)
        s6b = named.most_common(1)[0][0] if named else None
        base = {"start": key.get("start"), "failed_requests": key.get("failed_requests")}
        for nm, s in (("B6a", s6a), ("B6b", s6b)):
            if s is None:
                continue
            b6 = {**base, "service": s, "version": (latest_start(f, x.t0, svc=s) or (0, 0, 0, 0, ""))[4]}
            B[nm] = grade(b6, key)
            sc = subs(b6, key)
            if (x.mode or "").startswith("contract"):
                C("B6_careful_no_hosts_zero", not sc["service"] and not sc["version"], f"{nm} {b6} scores on service/version")
    # B7 service-level version
    if lv != "easy":
        b7 = {"service": x.svc, "version": (latest_start(f, x.t0, svc=x.svc) or (0, 0, 0, 0, ""))[4],
              "start": key.get("start"), "failed_requests": key.get("failed_requests")}
        B["B7"] = grade(b7, key)
        C("B7_service_level_version_zero", not subs(b7, key)["version"], f"B7 {b7} scores on version")
    # AM2 baselines (expert): the naive code count, the bad host's own clock, the host with the most code lines
    if lv == "expert" and getattr(x, "naive_start", None) is not None:
        base = {k: key.get(k) for k in ("service", "version", "start", "failed_requests")}
        h = x.code_host_top
        ans = {"B8_shared_code_naive": {**base, "start": hhmm(x.naive_start), "failed_requests": x.n_naive},
               "B9_reporter_clock": {**base, "start": x.rep_start},
               "B10_most_code_host": {**base, "service": HOST_SVC.get(h, ""),
                                      "version": (latest_start(f, x.t0, host=h) or (0, 0, 0, 0, ""))[4]},
               "B12_drop_api": {**base, "failed_requests": x.n_drop_api}}
        dh = x.row.get("lures_from_logs", {}).get("decoy_host")
        if dh:
            ans["B11_decoy_host"] = {**base, **dh}
        for nm, a in ans.items():
            B[nm] = grade(a, key)
        x.row.setdefault("baseline_answers", {}).update(ans)


# ---------- driver ----------

def check_night(seed: int, level: str, tmp: Path) -> dict:
    a, b = tmp / "a", tmp / "b"
    ga = generate(seed, level, a)
    key = ga["key"]
    logs = a / "logs"
    gb = generate(seed, level, b)
    same = tree_hash(logs) == tree_hash(b / "logs") and gb["key"] == key
    shutil.rmtree(b, ignore_errors=True)
    row = check_logs(logs, key, level)
    C = Checks()
    C.res = row["checks"]
    C("G1_determinism", same, "logs or key differ between two runs")
    C("G2_generation_budget", ga["secs"] < 30 and ga["rss_mb"] < 500, f"{ga['secs']:.1f}s / {ga['rss_mb']:.0f}MB")
    if level == "expert":  # AM3.4: the mode is item seed % 12 of the shuffled block list
        blk = ["contract_cart"] * 5 + ["contract_payments"] * 5 + ["breakage"] * 2
        random.Random(f"mode:{seed // 12}:expert").shuffle(blk)
        C("AM3_mode_mix", key.get("mode") == blk[seed % 12] and (key.get("mode") != "breakage" or key.get("service") == "payments"),
          f"mode {key.get('mode')} service {key.get('service')}, block list says {blk[seed % 12]}")
    C("redraws_bounded", isinstance(key.get("redraws"), int) and 0 <= key["redraws"] <= 50, f"redraws {key.get('redraws')}")
    try:
        ans = solve(logs)
        sol = {k: ans.get(k) for k in ("service", "version", "start", "failed_requests")}
        row["solver"], row["reward"] = sol, grade(sol, key)
        row["solver_notes"] = ans.get("notes")
    except Exception as e:
        sol, row["reward"] = str(e)[-300:], 0.0
    C("G12_solver_agrees", row["reward"] == 1.0, f"solver {sol} reward {row['reward']} key "
      f"{ {k: key.get(k) for k in ('service', 'version', 'start', 'failed_requests')} }")
    row.update(seed=seed, gen_s=round(ga["secs"], 2), rss_mb=round(ga["rss_mb"]), traps=key.get("traps", []),
               mode=key.get("mode"), redraws=key.get("redraws"), client=(key.get("flag") or {}).get("client"),
               share_actual=kget(key, "culprit.share_actual"), noise_q=(key.get("noise") or {}).get("q"),
               key={k: key.get(k) for k in ("service", "version", "start", "failed_requests", "prompt_time")},
               key_summary={"culprit": {k: v for k, v in (key.get("culprit") or {}).items()}, "flag": key.get("flag"),
                            "decoy": key.get("decoy"), "outage": {k: v for k, v in (key.get("outage") or {}).items()
                                                                  if k != "failed_keys"},
                            "other_canaries": key.get("other_canaries"), "counts": key.get("counts"),
                            "lures": key.get("lures")})
    row["fails"] = C.fails()
    return row


def parse_seeds(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def task_nights() -> list[tuple[int, str]]:
    """NIGHTS from tasks.py read as a literal (importing tasks.py would build every task)."""
    tree = ast.parse((ROOT / "tasks.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "NIGHTS" for t in node.targets):
            return [tuple(p) for p in ast.literal_eval(node.value)]
    raise SystemExit("tasks.py has no NIGHTS list")


def mean(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 3) if v else None


def summary(rows: list[dict], levels: list[str]) -> tuple[list[str], bool]:
    out, hard_fail = [], False
    for level in levels:
        lv = [r for r in rows if r["level"] == level and "baselines" in r]
        if not lv:
            continue
        seeds = {r["seed"] for r in lv}
        full = set(range(30)) <= seeds
        b = {k: mean(r["baselines"].get(k) for r in lv) for k in ("B1", "B3_payments", "B3_cart", "B3_auth", "B4", "B5", "B6a", "B6b", "B7",
                                                       "B8_shared_code_naive", "B9_reporter_clock", "B10_most_code_host",
                                                       "B11_decoy_host", "B12_drop_api")
             if level == "expert" or not k.startswith(("B8", "B9", "B10", "B11", "B12"))}
        out.append(f"  {level}: n={len(lv)} baselines {b} redraws mean {mean(r.get('redraws') for r in lv)} "
                   f"modes {dict(Counter(r.get('mode') for r in lv))} clients {dict(Counter(r.get('client') for r in lv))} "
                   f"share_actual mean {mean(r.get('share_actual') for r in lv)} noise q mean {mean(r.get('noise_q') for r in lv)}")
        for mode in sorted({r.get("mode") or "" for r in lv}):
            m = [r for r in lv if r.get("mode") == mode]
            out.append(f"    mode {mode}: n={len(m)} B4 {mean(r['baselines'].get('B4') for r in m)} "
                       f"B5 {mean(r['baselines'].get('B5') for r in m)} B6a {mean(r['baselines'].get('B6a') for r in m)} "
                       f"B6b {mean(r['baselines'].get('B6b') for r in m)}")
        note = "" if full else " (info only: the MUST needs seeds 0-29)"
        b3 = max(b["B3_payments"] or 0, b["B3_cart"] or 0, b["B3_auth"] or 0)
        if b3 > 0.2:
            out.append(f"    B3 constants mean {b3} > 0.2{note}")
            hard_fail |= full
        if level == "hard" and (b["B4"] or 0) > 0.3:
            out.append(f"    B4 shallow hard mean {b['B4']} > 0.3{note}")
            hard_fail |= full
        if full and (mean(r.get("redraws") for r in lv) or 0) > 2:
            out.append(f"    redraw mean > 2 (builder target, reported)")
    return out, hard_fail


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", default="0-5")
    ap.add_argument("--levels", default="easy,medium,hard")
    ap.add_argument("--tasks", action="store_true", help="run exactly the (seed, level) nights in tasks.py")
    ap.add_argument("--json", help="dump all rows here")
    args = ap.parse_args(argv)
    nights = task_nights() if args.tasks else [(s, lv) for lv in args.levels.split(",") for s in parse_seeds(args.seeds)]
    levels = list(dict.fromkeys(lv for _, lv in nights))
    rows = []
    print(f"{'seed':>4} {'level':6} {'mode':17} {'reward':>6} {'lines':>7} {'gen_s':>5} {'rss':>4} {'k':>2} result")
    for seed, level in nights:
        tmp = Path(tempfile.mkdtemp(prefix="validate-", dir="/tmp"))
        try:
            row = check_night(seed, level, tmp)
        except Exception as e:  # a crash is a failed night, keep going
            row = {"seed": seed, "level": level, "traps": [], "fails": [f"crash: {type(e).__name__}: {e}"]}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rows.append(row)
        print(f"{seed:>4} {level:6} {str(row.get('mode', '-')):17} {row.get('reward', '-')!s:>6} {row.get('lines', '-')!s:>7} "
              f"{row.get('gen_s', '-')!s:>5} {row.get('rss_mb', '-')!s:>4} {row.get('redraws', '-')!s:>2} "
              f"{'OK' if not row['fails'] else 'FAIL ' + str(len(row['fails']))}")
        for msg in row["fails"]:
            print(f"       - {msg[:600]}")
        sys.stdout.flush()
    bad = [r for r in rows if r["fails"]]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} nights pass every hard check")
    kinds = Counter(m.split(":")[0] for r in bad for m in r["fails"])
    for k, c in kinds.most_common():
        print(f"  {c:3} x {k}")
    lines, b_fail = summary(rows, levels)
    print("\n".join(lines))
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2, default=str))
    return 1 if bad or b_fail else 0


if __name__ == "__main__":
    sys.exit(main())
