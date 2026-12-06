#!/usr/bin/env python3
"""Log generator for "find the bad deploy" (see SPEC.md).

Story first, then the diary: the night is simulated as facts (requests, attempts,
deploys, clock offset), the answer key and every lure are counted from those facts,
and only then are log lines printed from them. Standard library only.
"""

from __future__ import annotations

import argparse
import bisect
import gzip
import json
import math
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

# ---------------------------------------------------------------- world (SPEC 1)

HOSTS = {
    "gateway": ["gw-01", "gw-02"],
    "auth": ["auth-01", "auth-02"],
    "cart": ["cart-01", "cart-02"],
    "payments": ["payments-01", "payments-02"],
    "search": ["search-01", "search-02"],
    "notify": ["notify-01"],
}
ADDR = {
    "gw-01": "10.0.1.11", "gw-02": "10.0.1.12",
    "auth-01": "10.0.2.21", "auth-02": "10.0.2.22",
    "cart-01": "10.0.2.11", "cart-02": "10.0.2.12",
    "payments-01": "10.0.3.11", "payments-02": "10.0.3.12",
    "search-01": "10.0.4.21", "search-02": "10.0.4.22",
    "notify-01": "10.0.5.11",
}
SVC_OF = {h: s for s, hs in HOSTS.items() for h in hs}
JSON_SVCS = ["auth", "cart", "payments", "search", "notify"]
JSON_HOSTS = [h for s in JSON_SVCS for h in HOSTS[s]]
POOL = {"auth": 16, "cart": 30, "payments": 20, "search": 24, "notify": 8}
TRAPS = ["innocent_deploy", "retries", "wrong_clock", "two_versions", "slow_burn"]
FLAG = {"auth": "auth.token_v2", "cart": "cart.items_v2", "payments": "payments.charge_v2"}
CURVE = [(21 * 60, 1.00), (23 * 60, 0.95), (25 * 60, 0.80), (27 * 60, 0.65),
         (29 * 60, 0.70), (31 * 60, 0.90), (32 * 60, 1.00)]
UAS = [  # (ua, is_web)
    ("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36", True),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", True),
    ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0", True),
    ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", True),
    ("ShopApp/7.4.1 (iOS 18.1; iPhone14,5)", False),
    ("ShopApp/7.4.0 (Android 13; RMX3511)", False),
    ("ShopApp/7.4.1 (Android 14; SM-A146B)", False),
    ("ShopApp/8.0.2 (Android 14; CPH2591)", False),
]
BOT_UAS = ["python-requests/2.31.0", "curl/8.5.0", "Mozilla/5.0 zgrab/0.x"]
BOT_PATHS = ["/.env", "/wp-login.php", "/.git/config", "/admin/config.php", "/phpmyadmin/",
             "/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php"]
IP_FIRST = [27, 42, 49, 103, 106, 110, 117, 122, 139, 152, 157, 171, 182, 183, 223]
WORDS = ["saree", "kurti", "sneakers", "earrings", "bedsheet", "backpack", "lipstick", "charger",
         "wallet", "watch", "jeans", "lehenga", "phone+cover", "mixer", "bottle", "curtains",
         "sandals", "hoodie", "dupatta", "toys", "towel", "kurta+set", "handbag", "slippers"]
BYTES = {402: 143, 404: 153, 401: 61, 429: 72, 500: 96, 502: 112, 503: 104, 504: 98}
AFF_STATUS = {("payments", "leak"): 504, ("payments", "breakage"): 502, ("cart", "leak"): 503,
              ("cart", "breakage"): 500, ("auth", "leak"): 503, ("auth", "breakage"): 500}
# request-level innocent warn, background innocent error per service
INNOCENT_REQ = {"search": "SHARD_COLD", "notify": "TEMPLATE_CACHE_COLD", "auth": "TOKEN_CACHE_COLD",
                "cart": "PRICE_CACHE_COLD", "payments": "PSP_CONN_RESET"}
INNOCENT_ERR = {"search": "INDEX_SYNC_FAILED", "notify": "TEMPLATE_SYNC_FAILED", "auth": "JWKS_REFRESH_FAILED",
                "cart": "PRICE_SYNC_FAILED", "payments": "FX_RATES_SYNC_FAILED"}
INNOCENT_BG_WARN = {"search": ["SHARD_COLD", "CACHE_MISS_HIGH", "WARMUP_SLOW"]}
H = 3600_000
MIN = 60_000

# code -> (level, logger, msg, err)
CODES = {
    "TOKEN_CACHE_TIMEOUT": ("warn", "token.cache", "token cache read timed out, verified against db", "cache read timed out after 150ms"),
    "LOGIN_RATE_LIMITED": ("warn", "http", "login rate limited", "more than 10 login attempts in 60s from one client"),
    "CART_ITEM_STALE": ("warn", "cart.store", "cart item price changed, refreshed", "price changed since item was added"),
    "PSP_SLOW": ("warn", "client.psp", "card processor slow, charge captured", "processor replied after 900ms"),
    "SMTP_SLOW": ("warn", "smtp", "smtp relay slow, will retry in 30s", "no reply to DATA within 10s"),
    "SLOW_QUERY": ("warn", "query", "slow query", "query took over 800ms"),
    "QUERY_TIMEOUT": ("error", "query", "query timed out", "query exceeded 3000ms"),
    "CARD_DECLINED": ("warn", "http", "charge declined by issuer", None),
    "TOKEN_VERIFY_FAILED": ("error", "token", "token verification failed", "no verifier for signing key kid=k2"),
    "CART_DECODE_FAILED": ("error", "cart.store", "could not decode stored cart", "unexpected field type in stored cart record"),
    "PSP_AUTH_FAILED": ("error", "client.psp", "card processor rejected request signature", "processor returned 401 invalid_signature"),
    "UPSTREAM_TIMEOUT": ("error", "client.payments", "checkout failed, payments call timed out", "deadline exceeded after 2500ms calling POST /charge"),
    "UPSTREAM_ERROR": ("error", "client.payments", "checkout failed, payments returned an error", "POST /charge returned 502"),
    "SHARD_COLD": ("warn", "index", None, None),
    "CACHE_MISS_HIGH": ("warn", "cache", None, None),
    "WARMUP_SLOW": ("warn", "main", "caches warming slower than planned", "behind warmup schedule"),
    "TOKEN_CACHE_COLD": ("warn", "token.cache", "token cache empty after restart, verified against db", "cache cold"),
    "JWKS_REFRESH_FAILED": ("error", "token", "key set refresh failed, old keys still valid", "GET jwks timed out after 2000ms"),
    "PRICE_CACHE_COLD": ("warn", "cart.store", "price cache empty after restart, read from db", "cache cold"),
    "PRICE_SYNC_FAILED": ("error", "cart.sync", "price feed sync failed, will retry", "price feed returned 503"),
    "PSP_CONN_RESET": ("warn", "client.psp", "processor connection reset, retried", "connection reset by peer"),
    "FX_RATES_SYNC_FAILED": ("error", "fx", "fx rates refresh failed, cached rates used", "fx feed timed out after 3000ms"),
    "TEMPLATE_CACHE_COLD": ("warn", "templates", "template cache empty after restart, loaded from store", "cache cold"),
    "TEMPLATE_SYNC_FAILED": ("error", "templates", "template sync failed, will retry", "template store returned 500"),
    "INDEX_SYNC_FAILED": ("error", "index", None, "read tcp i/o timeout"),
}
DECLINE_ERRS = ["issuer response 51 insufficient_funds", "issuer response 05 do_not_honor",
                "issuer response 54 expired_card"]


# ---------------------------------------------------------------- helpers

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_PREFIX: dict[int, str] = {}


def ts(ms: float) -> str:
    s, r = divmod(int(ms), 1000)
    p = _PREFIX.get(s)
    if p is None:
        p = _PREFIX[s] = (_EPOCH + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S")
    return f"{p}.{r:03d}Z"


def mod(ms: float) -> int:
    """minute of day"""
    return int(ms // MIN) % 1440


def hhmm(ms: float) -> str:
    m = mod(ms)
    return f"{m // 60:02d}:{m % 60:02d}"


def mdist(a: float, b: float) -> int:
    d = abs(mod(a) - mod(b)) % 1440
    return min(d, 1440 - d)


def mult(ms: float) -> float:
    m = (ms % (24 * H)) / MIN
    if m < 12 * 60:
        m += 1440
    if m <= CURVE[0][0]:
        return CURVE[0][1]
    for (t0, v0), (t1, v1) in zip(CURVE, CURVE[1:]):
        if m <= t1:
            return v0 + (v1 - v0) * (m - t0) / (t1 - t0)
    return CURVE[-1][1]


def poisson(rng, lam):
    lim, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= lim:
            return k
        k += 1


def ip(rng):
    return f"{rng.choice(IP_FIRST)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"


def other(svc, host):
    hs = HOSTS[svc]
    return hs[1] if host == hs[0] else hs[0]


# ---------------------------------------------------------------- story

def _restart(rng, w, host, version, shut=None, s1=None, inflight=None):
    if s1 is None:
        s1 = shut + rng.uniform(1500, 3500)
    else:
        shut = s1 - rng.uniform(1500, 3500)
    s2 = s1 + rng.uniform(1000, 1600)
    s3 = s2 + rng.uniform(1500, 2500)
    r = {"host": host, "svc": SVC_OF[host], "shut": shut, "s1": s1, "s2": s2, "s3": s3, "version": version,
         "inflight": rng.randint(0, 4) if inflight is None else inflight}
    w.restarts.append(r)
    w.down.setdefault(host, []).append((shut, s3))
    return r


def _is_down(w, host, t):
    for a, b in w.down.get(host, ()):
        if a <= t <= b:
            return True
    return False


def _p(w, h, t):
    s, e = w.bad[h]
    if t < s or t >= e:
        return 0.0
    if w.mode == "leak":
        full = s + w.fill
        return 0.0 if t < full else w.p_max * min(1.0, (t - full) / w.ramp)
    return w.p_max if t >= s + w.delay else 0.0


def _pool_full(w, h, t):
    s, e = w.bad[h]
    return w.mode == "leak" and s + w.fill <= t < e


def _bad_active(w, h, t):
    s, e = w.bad[h]
    return s <= t < e and not _is_down(w, h, t)


def _times(w, at, notify_at=None):
    """true times of one checkout attempt, from its drawn durations."""
    a = at["a"]
    ae = a + at["d0"] + at["adur"]
    t = {"ae": ae}
    aff = at["kind"] == "aff"
    if aff and w.cs == "auth":
        t.update(fin=ae + at["d4"], urt=at["adur"], up="auth")
        return t
    cs = ae + at["d1"]
    t["cs"] = cs
    if aff and w.cs == "cart":
        ce = cs + at["cdur"]
        t.update(ce=ce, fin=ce + at["d4"], urt=ce - cs, up="cart")
        return t
    pe = cs + at["clocal"] + at["pdur"]
    t["pe"] = pe
    if at["kind"] == "ok":
        ns = pe + at["d2"]
        if notify_at is not None:
            ns = notify_at(ns)
        t["ne"] = ns + at["ndur"]
        ce = t["ne"] + at["d3"]
    else:
        ce = pe + at["d3"]
    t.update(ce=ce, fin=ce + at["d4"], urt=ce - cs, up="cart")
    return t


def _attempt(rng, w, a, n, declined, force):
    at = {"n": n, "a": a, "gw": rng.randrange(2), "ai": rng.randrange(2), "ci": rng.randrange(2),
          "pi": rng.randrange(2)}
    key = {"auth": "ai", "cart": "ci", "payments": "pi"}[w.cs]
    hs = HOSTS[w.cs]
    h = hs[at[key]]
    if _is_down(w, h, a):
        h = other(w.cs, h)
    if force and not _bad_active(w, h, a) and _bad_active(w, other(w.cs, h), a):
        h = other(w.cs, h)
    at[key] = hs.index(h)
    at["hc"] = h
    u = rng.random()
    kind = "dec" if declined else ("aff" if force or u < _p(w, h, a) else "ok")
    at["kind"] = kind
    leak_slow = rng.uniform(300, 2200) if kind != "aff" and _pool_full(w, h, a) else 0.0
    at["d0"] = rng.uniform(0, 2)
    at["tc"] = rng.random() < w.p_tc and not (kind == "aff" and w.cs == "auth")
    at["adur"] = rng.uniform(150, 260) if at["tc"] else rng.uniform(6, 30)
    at["d1"] = rng.uniform(1, 2)
    at["clocal"] = rng.uniform(10, 40)
    at["psp"] = kind == "ok" and rng.random() < w.p_psp
    at["pdur"] = rng.uniform(900, 1800) if at["psp"] else rng.uniform(180, 450)
    at["d2"], at["ndur"], at["d3"], at["d4"] = rng.uniform(1, 3), rng.uniform(2, 6), rng.uniform(1, 3), rng.uniform(1, 6)
    at["smtp"] = kind == "ok" and rng.random() < w.p_smtp
    at["derr"] = rng.randrange(len(DECLINE_ERRS))
    if kind == "dec":
        at["pdur"] = rng.uniform(1200, 2000)
    if kind == "aff":
        if w.cs == "auth":
            at["adur"] = rng.uniform(1000.0, 1000.9) if w.mode == "leak" else rng.uniform(6, 30)
        elif w.cs == "cart":
            at["cdur"] = rng.uniform(2002.0, 2006.9) if w.mode == "leak" else at["clocal"]
        elif w.mode == "leak":
            at["pdur"], at["d3"] = rng.uniform(2500.0, 2500.9), rng.uniform(4, 7)
    if leak_slow:  # waited for a pooled connection, stayed under the wait limit
        if w.cs == "auth":
            at["adur"] += min(leak_slow, max(0.0, 950 - at["adur"]))
        elif w.cs == "cart":
            at["clocal"] += min(leak_slow, max(0.0, 1950 - at["clocal"]))
        else:
            at["pdur"] += min(leak_slow, max(0.0, 2450 - at["pdur"]))
    at["status"] = AFF_STATUS[(w.cs, w.mode)] if kind == "aff" else (402 if kind == "dec" else 200)
    at["t"] = _times(w, at)
    return at


def _run_rid(rng, w, rec, a, force=False):
    while True:
        n = len(rec["atts"]) + 1
        at = _attempt(rng, w, a, n, rec["dec"] and n == 1, force)
        rec["atts"].append(at)
        if at["kind"] != "aff" or n == 3 or not rng.random() < w.r:
            return
        a = at["t"]["fin"] + rng.uniform(3000, 12000)


def _culprit_line_t(w, at):
    return at["t"]["ae"] if w.cs == "auth" else (at["t"]["ce"] if w.cs == "cart" else at["t"]["pe"])


def _gw_host(w, at):
    return HOSTS["gateway"][at["gw"]]


def _printed(w, host, t):
    return t + w.offset if host == w.wc_host else t


def _story(rng, seed, level):
    w = SimpleNamespace(seed=seed, level=level, restarts=[], down={}, why=None)
    day = datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=rng.randint(0, 29))
    day_ms = (day - _EPOCH).total_seconds() * 1000
    start_min = rng.randint(21 * 60 + 30, 23 * 60 + 30)
    while True:
        length = rng.randint(480, 540)
        if 10 <= (start_min + length) % 60 <= 50:
            break
    w.W0 = day_ms + start_min * MIN
    w.W1 = w.W0 + length * MIN
    w.base = rng.uniform(3.2, 4.6)
    if level == "easy":
        chosen = [rng.choice(TRAPS)]
    elif level == "medium":
        chosen = rng.sample(TRAPS, 3)
    else:
        chosen = list(TRAPS)
    w.traps = [t for t in TRAPS if t in chosen]
    w.on = {t: t in chosen for t in TRAPS}

    # G2 pre-check on expected volume (cheap; the exact count is checked again after printing)
    w.mults = [mult(w.W0 + i * MIN) for i in range(length + 1)]
    exp_req = sum(w.base * m * 60 for m in w.mults)
    w.hours = length / 60
    if not 158_000 <= exp_req * 1.875 + 11 * length + 1500 <= 242_000:
        return None

    # versions (G10): distinct majors, minors 3..19 (+1 for the bad one)
    majors = rng.sample(range(1, 7), 5)
    w.old = {}
    for s, M in zip(JSON_SVCS, majors):
        w.old[s] = (M, rng.randint(3, 19), rng.randint(0, 9))
    w.commits = {}

    # culprit
    w.cs = rng.choice(["payments", "cart", "auth"])
    w.mode = rng.choice(["leak", "breakage"])
    M, m, p = w.old[w.cs]
    w.v_old, w.v_bad, w.v_fix = f"{M}.{m}.{p}", f"{M}.{m + 1}.0", f"{M}.{m + 1}.1"
    slow = w.on["slow_burn"]
    w.fill = w.ramp = w.delay = 0.0
    if w.mode == "leak":
        w.p_max = rng.uniform(0.5, 0.9)
        w.fill = rng.uniform(420_000, 840_000) if slow else rng.uniform(40_000, 100_000)
        w.ramp = rng.uniform(30_000, 120_000)
        lead = w.fill + 15_000
    else:
        w.p_max = rng.uniform(0.35, 0.7)
        w.delay = rng.uniform(420_000, 840_000) if slow else 0.0
        lead = w.delay + 15_000
    w.r = rng.uniform(0.75, 0.95) if w.on["retries"] else 0.0
    if w.on["wrong_clock"]:
        w.wc_host = rng.choice(HOSTS["gateway"])
        w.offset = -rng.randint(200_000, 420_000)
    else:
        w.wc_host, w.offset = None, 0
    w.decline = rng.uniform(0.02, 0.04)
    # noise rates per hour -> per call probabilities
    ph = w.base * 3600 * 0.85
    w.rate = {k: rng.uniform(a, b) for k, (a, b) in sorted({
        "tc": (30, 50), "lrl": (5, 15), "stale": (10, 30), "psp": (5, 15), "smtp": (20, 60),
        "slowq": (10, 30), "qto": (3, 10), "isf": (1, 4), "bots": (20, 60)}.items())}
    w.p_tc = w.rate["tc"] / (ph * 0.30)
    w.p_psp = w.rate["psp"] / (ph * 0.12)
    w.p_smtp = w.rate["smtp"] / (ph * 0.12)

    fh_end = w.W1 // H * H
    T0t = rng.uniform(w.W0 + 2.5 * H, fh_end - 1.25 * H)
    w.T_d = T0t - lead
    w.T_end = T0t + rng.uniform(21, 44) * MIN
    hs = HOSTS[w.cs]
    if w.on["two_versions"]:
        order = rng.sample(hs, 2)
        t_old = w.W0 + rng.uniform(15, 75) * MIN
        w.commits[w.v_old] = f"{rng.getrandbits(28):07x}"
        _restart(rng, w, order[0], w.v_old, s1=t_old)
        _restart(rng, w, order[1], w.v_old, s1=t_old + rng.uniform(20_000, 60_000))
    w.commits[w.v_bad] = f"{rng.getrandbits(28):07x}"
    order = rng.sample(hs, 2)
    gap = rng.uniform(20_000, 60_000)
    w.deploy = {order[0]: w.T_d, order[1]: w.T_d + gap}
    for h in order:
        _restart(rng, w, h, w.v_bad, s1=w.deploy[h])
    order = rng.sample(hs, 2)
    if w.on["two_versions"]:
        w.end = rng.choice(["rollback", "roll_forward"])
        endv = w.v_old if w.end == "rollback" else w.v_fix
        if w.end == "roll_forward":
            w.commits[w.v_fix] = f"{rng.getrandbits(28):07x}"
        e2 = w.T_end + rng.uniform(20_000, 60_000)
        w.endt = {order[0]: w.T_end, order[1]: e2}
        for h in order:
            _restart(rng, w, h, endv, shut=w.endt[h],
                     inflight=rng.randint(6, 14) if w.mode == "leak" else None)
    else:
        w.end = "kill_switch"
        w.endt = {order[0]: w.T_end, order[1]: w.T_end + rng.uniform(5_000, 30_000)}
    w.bad = {h: (w.deploy[h], w.endt[h]) for h in hs}

    # ---- simulate every checkout (phase 1)
    rids, seen = [], set()
    nsec = int((w.W1 - w.W0) // 1000) - 20
    for sec in range(nsec):
        lam = w.base * 0.12 * w.mults[sec // 60]
        for _ in range(poisson(rng, lam)):
            a = w.W0 + sec * 1000 + rng.random() * 1000
            rid = f"{rng.getrandbits(64):016x}"
            while rid in seen:
                rid = f"{rng.getrandbits(64):016x}"
            seen.add(rid)
            ua = rng.randrange(len(UAS))
            rec = {"rid": rid, "ip": ip(rng), "ua": ua, "dec": rng.random() < w.decline, "atts": []}
            _run_rid(rng, w, rec, a)
            rids.append(rec)
    w.seen = seen

    def affected():
        return [(rec, at) for rec in rids for at in rec["atts"] if at["kind"] == "aff"]

    aff = affected()
    if not aff:
        w.why = "no failures"
        return w
    keys = [lambda x: x[1]["t"]["fin"], lambda x: x[1]["a"], lambda x: _culprit_line_t(w, x[1])]
    if w.cs == "payments":
        keys.append(lambda x: x[1]["t"]["ce"])
    forced = []
    for k in keys:
        rec, at = min(aff, key=k)
        assert at["n"] == 1
        if all(rec is not f for f in forced):
            forced.append(rec)
    for rec in forced:  # first affected attempt must belong to a failed rid
        rec["atts"] = rec["atts"][:1]
        while len(rec["atts"]) < 3 and rng.random() < w.r:
            a = rec["atts"][-1]["t"]["fin"] + rng.uniform(3000, 12000)
            rec["atts"].append(_attempt(rng, w, a, len(rec["atts"]) + 1, False, True))
    aff = affected()
    w.rids = rids
    failed = [rec for rec in rids if all(at["kind"] == "aff" for at in rec["atts"])]
    w.failed = failed
    first = min(((rec, rec["atts"][0]) for rec in failed), key=lambda x: x[1]["t"]["fin"])
    w.T0, w.t0_rid = first[1]["t"]["fin"], first[0]["rid"]
    w.t0_host = _gw_host(w, first[1])
    w.n_failed = len(failed)
    w.any5xx = sum(1 for rec in rids if any(at["kind"] == "aff" for at in rec["atts"]))
    w.lines5xx = len(aff)
    w.declined = sum(1 for rec in rids if rec["dec"])
    w.recovered = sum(1 for rec in rids if rec["atts"][0]["kind"] == "aff" and rec["atts"][-1]["kind"] != "aff")
    w.L3 = min(_printed(w, _gw_host(w, at), at["t"]["fin"]) for rec in failed for at in rec["atts"])
    w.E = min(_printed(w, _gw_host(w, at), at["t"]["fin"]) for _, at in aff)

    # ---- fact level guarantees
    def bad(why):
        w.why = why
        return w
    if not 120 <= w.n_failed <= 800:
        return bad(f"G3 failed={w.n_failed}")
    if w.T0 > fh_end - 1.25 * H:
        return bad("T0 late")
    if not 20 * MIN <= w.T_end - w.T0 <= 45 * MIN:
        return bad("incident length")
    if slow and w.T0 - w.T_d < 420_000:
        return bad("slow_burn short")
    if not slow and w.T0 - w.T_d > 180_000:
        return bad("not slow but long")
    readings = [min(at["t"]["fin"] for _, at in aff), min(_culprit_line_t(w, at) for _, at in aff),
                min(at["a"] for _, at in aff)]
    if w.cs == "payments":
        readings.append(min(at["t"]["ce"] for _, at in aff))
    if any(mdist(x, w.T0) > 1 for x in readings):
        return bad("G4")
    if w.on["retries"] and not (w.any5xx >= 1.1 * w.n_failed and w.lines5xx >= 1.1 * w.n_failed):
        return bad("retry lures")
    if w.n_failed + w.declined < 1.1 * w.n_failed:
        return bad("decline lure")
    if w.on["wrong_clock"] and mdist(w.L3, w.T0) < 3:
        return bad("wrong clock lure")
    if slow and mdist(w.T_d, w.T0) < 3:
        return bad("slow burn lure")

    # ---- innocent deploy (trap 1) and routine deploys
    w.inn = None
    if w.on["innocent_deploy"]:
        lo, hi = (w.L3 - 150_000, w.L3 - 20_000) if w.on["wrong_clock"] else (w.T_d + 15_000, w.T0 - 15_000)
        if hi < lo:
            return bad("innocent window empty")
        s = rng.choice([x for x in ["search", "notify", "auth", "cart", "payments"] if x != w.cs])
        M, m, _ = w.old[s]
        ver = f"{M}.{m + 1}.{rng.randint(0, 3)}"
        w.commits[ver] = f"{rng.getrandbits(28):07x}"
        Ti = rng.uniform(lo, hi)
        order = rng.sample(HOSTS[s], len(HOSTS[s]))
        times = {}
        t = Ti
        for h in order:
            times[h] = _restart(rng, w, h, ver, s1=t)
            t += rng.uniform(20_000, 60_000)
        w.inn = {"service": s, "version": ver, "Ti": Ti, "span": rng.uniform(5, 12) * MIN,
                 "rs": times, "n": rng.randint(28, 64), "ne": rng.randint(2, 6)}
    pool = [x for x in JSON_SVCS if x != w.cs and (w.inn is None or x != w.inn["service"])]
    w.routine = []
    for s in rng.sample(pool, rng.randint(1, 2)):
        for _ in range(200):
            t = rng.uniform(w.W0 + 10 * MIN, w.W1 - 15 * MIN)
            if abs(t - w.T0) >= 62 * MIN and abs(t - w.T_d) >= 62 * MIN:
                break
        else:
            return bad("routine placement")
        M, m, p = w.old[s]
        ver = f"{M}.{m}.{p + 1}"
        w.commits[ver] = f"{rng.getrandbits(28):07x}"
        for h in rng.sample(HOSTS[s], len(HOSTS[s])):
            r = _restart(rng, w, h, ver, s1=t)
            w.routine.append({"service": s, "version": ver, "host": h, "time": t, "r": r,
                              "warns": rng.randint(0, 2) if h == HOSTS[s][0] else 0})
            t += rng.uniform(20_000, 60_000)
    # B2: latest `starting` line printed before the first printed 5xx must not be the culprit
    before = [r for r in w.restarts if r["s1"] < w.E]
    if w.on["innocent_deploy"] and before and max(before, key=lambda r: r["s1"])["svc"] == w.cs:
        return bad("B2")
    w.restarts.sort(key=lambda r: r["s1"])
    for h in w.down:
        w.down[h].sort()
    return w


# ---------------------------------------------------------------- diary

class Diary:
    def __init__(self, rng, w):
        self.rng, self.w = rng, w
        self.seq = 0
        self.gw = {h: [] for h in HOSTS["gateway"]}   # [t, seq, ip, req, status, bytes, ref, ua, rid, rt, urt, up]
        self.js = {h: [] for h in JSON_HOSTS}          # [t, seq, level, logger, msg, extras]
        self.inn_cands = []
        self.search_ok = []

    def j(self, host, t, level, logger, msg, extras=None):
        self.seq += 1
        f = [t, self.seq, level, logger, msg, extras]
        self.js[host].append(f)
        return f

    def req(self, host, t, level, logger, msg, rid, n, op, status, dur, peer=None, code=None, err=None):
        ex = {"rid": rid, "attempt": n, "op": op, "status": status, "dur_ms": round(dur, 1)}
        if peer:
            ex["peer"] = peer
        if code:
            ex["err"] = err
            ex["error_code"] = code
        return self.j(host, t, level, logger, msg, ex)

    def code_req(self, host, t, code, rid, n, op, status, dur, peer=None, err=None):
        lv, lg, msg, e = CODES[code]
        return self.req(host, t, lv, lg, msg, rid, n, op, status, dur, peer, code, err or e)

    def g(self, host, t_fin, a, ipaddr, method, path, status, ua_i, rid, urt, up, nbytes=None):
        self.seq += 1
        ua, web = UAS[ua_i] if isinstance(ua_i, int) else (ua_i, False)
        if nbytes is None:
            nbytes = BYTES.get(status) or (self.rng.randint(480, 540) if path.endswith("checkout")
                                           else self.rng.randint(200, 9000))
        ref = ("https://shop.example.in/cart" if path.endswith("checkout") else "https://shop.example.in/") if web else "-"
        self.gw[host].append([t_fin, self.seq, ipaddr, f"{method} {path}", status, nbytes, ref, ua, rid,
                              (t_fin - a) / 1000, "-" if urt is None else f"{urt / 1000:.3f}",
                              "-" if up is None else f"{ADDR[up]}:8080"])

    def route(self, svc, idx, t):
        h = HOSTS[svc][idx]
        if len(HOSTS[svc]) == 2 and _is_down(self.w, h, t):
            h = other(svc, h)
        return h

    def notify_at(self, t):
        for a, b in self.w.down.get("notify-01", ()):
            if a <= t <= b:
                return b + 3 + (t % 40)
        return t

    def inn_window(self, host, t):
        inn = self.w.inn
        if inn is None or host not in inn["rs"]:
            return False
        return inn["rs"][host]["s3"] <= t <= inn["Ti"] + inn["span"]

    # ---- checkouts from the story
    def checkouts(self):
        w, rng = self.w, self.rng
        for rec in w.rids:
            for at in rec["atts"]:
                self.checkout_attempt(rec, at)

    def checkout_attempt(self, rec, at):
        w = self.w
        n, rid, kind = at["n"], rec["rid"], at["kind"]
        a = at["a"]
        ah = HOSTS["auth"][at["ai"]] if w.cs == "auth" else self.route("auth", at["ai"], a)
        ch = HOSTS["cart"][at["ci"]] if w.cs == "cart" else self.route("cart", at["ci"], a)
        ph = HOSTS["payments"][at["pi"]] if w.cs == "payments" else self.route("payments", at["pi"], a)
        if kind == "ok":  # receipts wait while notify restarts
            at["t"] = _times(w, at, self.notify_at)
        t = at["t"]
        gh = _gw_host(w, at)
        up = ah if t["up"] == "auth" else ch
        self.g(gh, t["fin"], a, rec["ip"], "POST", "/api/v1/checkout", at["status"], rec["ua"], rid, t["urt"], up)
        adur = at["adur"]
        # auth
        if kind == "aff" and w.cs == "auth":
            code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "TOKEN_VERIFY_FAILED"
            self.culprit_line(ah, t["ae"], code, rid, n, "POST /v1/verify", at["status"], adur)
            return
        if at["tc"]:
            self.code_req(ah, t["ae"], "TOKEN_CACHE_TIMEOUT", rid, n, "POST /v1/verify", 200, adur)
        elif self.inn_window(ah, t["ae"]):
            self.inn_cands.append(("new", ah, t["ae"], rid, n, "POST /v1/verify", 200, adur))
        # cart culprit
        if kind == "aff" and w.cs == "cart":
            code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "CART_DECODE_FAILED"
            self.culprit_line(ch, t["ce"], code, rid, n, "POST /v1/checkout", at["status"], t["ce"] - t["cs"])
            return
        cdur = t["ce"] - t["cs"]
        pdur = at["pdur"]
        if kind == "aff":  # payments culprit, cart is the caller
            code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "PSP_AUTH_FAILED"
            pst = 503 if w.mode == "leak" else 502
            self.culprit_line(ph, t["pe"], code, rid, n, "POST /charge", pst, pdur)
            ccode = "UPSTREAM_TIMEOUT" if w.mode == "leak" else "UPSTREAM_ERROR"
            self.code_req(ch, t["ce"], ccode, rid, n, "POST /v1/checkout", at["status"], cdur, peer=f"{ph}:8080")
            return
        if kind == "dec":
            self.code_req(ph, t["pe"], "CARD_DECLINED", rid, n, "POST /charge", 402, pdur, err=DECLINE_ERRS[at["derr"]])
            return
        if at["psp"]:
            self.code_req(ph, t["pe"], "PSP_SLOW", rid, n, "POST /charge", 200, pdur,
                          err=f"processor replied after {int(pdur)}ms")
        else:
            f = self.req(ph, t["pe"], "info", "http", "charge captured", rid, n, "POST /charge", 200, pdur)
            if self.inn_window(ph, t["pe"]):
                self.inn_cands.append(("mut", f))
        if self.inn_window(ch, t["ce"]):
            self.inn_cands.append(("new", ch, t["ce"], rid, n, "POST /v1/checkout", 200, cdur))
        f = self.req("notify-01", t["ne"], "info", "http", "receipt queued", rid, n, "POST /v1/receipts", 202, at["ndur"])
        if self.inn_window("notify-01", t["ne"]):
            self.inn_cands.append(("mut", f))
        if at["smtp"]:
            d = self.rng.uniform(10000.0, 10010.0)
            self.code_req("notify-01", t["ne"] + d, "SMTP_SLOW", rid, n, "SMTP DATA", 451, d, peer="smtp-relay-01:587")

    def culprit_line(self, host, t, code, rid, n, op, status, dur):
        svc = SVC_OF[host]
        if code == "DB_POOL_TIMEOUT":
            lim = {"auth": 1000, "cart": 2000}.get(svc)
            err = (f"waited {lim}ms for a db connection (max={POOL[svc]})" if lim
                   else f"caller deadline reached while waiting for a db connection (max={POOL[svc]})")
            self.req(host, t, "error", "db.pool", "could not get a db connection", rid, n, op, status, dur,
                     code=code, err=err)
        else:
            self.code_req(host, t, code, rid, n, op, status, dur)

    # ---- everything else at the gateway
    def other_requests(self, p_slow):
        w, rng = self.w, self.rng
        nsec = int((w.W1 - w.W0) // 1000) - 20
        p_q = w.rate["qto"] / (w.base * 3600 * 0.85 * 0.40)
        p_lrl = w.rate["lrl"] / (w.base * 3600 * 0.85 * 0.06)
        p_stale = w.rate["stale"] / (w.base * 3600 * 0.85 * 0.18)
        cum = [(0.40, "search"), (0.64, "product"), (0.76, "cart_get"), (0.82, "cart_post"), (0.88, "login")]
        for sec in range(nsec):
            lam = w.base * 0.88 * w.mults[sec // 60]
            for _ in range(poisson(rng, lam)):
                a = w.W0 + sec * 1000 + rng.random() * 1000
                u = rng.random() * 0.88
                cat = next(c for lim, c in cum if u < lim)
                rid = f"{rng.getrandbits(64):016x}"
                while rid in w.seen:
                    rid = f"{rng.getrandbits(64):016x}"
                w.seen.add(rid)
                cip, ua = ip(rng), rng.randrange(len(UAS))
                gh = HOSTS["gateway"][rng.randrange(2)]
                st = a + rng.uniform(0, 2)
                if cat in ("search", "product"):
                    sh = self.route("search", rng.randrange(2), a)
                    status, code = 200, None
                    if cat == "search" and rng.random() < p_q:
                        dur, status, code = rng.uniform(3000.0, 3000.9), 503, "QUERY_TIMEOUT"
                    elif rng.random() < p_slow:
                        dur, code = rng.uniform(800, 2500), "SLOW_QUERY"
                    else:
                        dur = rng.uniform(5, 80) if cat == "search" else rng.uniform(3, 40)
                    se = st + dur
                    path = f"/api/v1/search?q={rng.choice(WORDS)}" if cat == "search" else f"/api/v1/products/{rng.randint(100000, 999999)}"
                    op = "GET /v1/search" if cat == "search" else "GET /v1/products/{id}"
                    if code:
                        self.code_req(sh, se, code, rid, 1, op, status, dur)
                    else:
                        f = self.req(sh, se, "info", "http", "search served" if cat == "search" else "product served",
                                     rid, 1, op, 200, dur)
                        if self.inn_window(sh, se):
                            self.inn_cands.append(("mut", f))
                    self.g(gh, se + rng.uniform(1, 6), a, cip, "GET", path, status, ua, rid, dur, sh)
                elif cat in ("cart_get", "cart_post"):
                    ah = self.route("auth", rng.randrange(2), a)
                    ch = self.route("cart", rng.randrange(2), a)
                    tc = rng.random() < w.p_tc
                    adur = rng.uniform(150, 260) if tc else rng.uniform(6, 30)
                    ae = st + adur
                    cs = ae + rng.uniform(1, 2)
                    cdur = rng.uniform(5, 30)
                    ce = cs + cdur
                    op = "GET /v1/cart" if cat == "cart_get" else "POST /v1/cart/items"
                    if tc:
                        self.code_req(ah, ae, "TOKEN_CACHE_TIMEOUT", rid, 1, "POST /v1/verify", 200, adur)
                    elif self.inn_window(ah, ae):
                        self.inn_cands.append(("new", ah, ae, rid, 1, "POST /v1/verify", 200, adur))
                    if rng.random() < p_stale:
                        self.code_req(ch, ce, "CART_ITEM_STALE", rid, 1, op, 200, cdur)
                    elif self.inn_window(ch, ce):
                        self.inn_cands.append(("new", ch, ce, rid, 1, op, 200, cdur))
                    self.g(gh, ce + rng.uniform(1, 6), a, cip, "GET" if cat == "cart_get" else "POST",
                           "/api/v1/cart" if cat == "cart_get" else "/api/v1/cart/items", 200, ua, rid, cdur, ch)
                else:  # login
                    ah = self.route("auth", rng.randrange(2), a)
                    u2 = rng.random()
                    if u2 < p_lrl:
                        dur, status = rng.uniform(1, 3), 429
                    elif u2 < p_lrl + 0.04:
                        dur, status = rng.uniform(30, 80), 401
                    else:
                        dur, status = rng.uniform(40, 120), 200
                    ae = st + dur
                    if status == 429:
                        self.code_req(ah, ae, "LOGIN_RATE_LIMITED", rid, 1, "POST /v1/login", 429, dur)
                    self.g(gh, ae + rng.uniform(1, 6), a, cip, "POST", "/api/v1/login", status, ua, rid, dur, ah)
        # bots
        t = w.W0
        lam = w.rate["bots"] / H
        while True:
            t += rng.expovariate(lam)
            if t > w.W1 - 20_000:
                break
            rid = f"{rng.getrandbits(64):016x}"
            while rid in w.seen:
                rid = f"{rng.getrandbits(64):016x}"
            w.seen.add(rid)
            self.seq += 1
            self.gw[rng.choice(HOSTS["gateway"])].append(
                [t, self.seq, ip(rng), f"GET {rng.choice(BOT_PATHS)}", 404, 153, "-", rng.choice(BOT_UAS), rid,
                 0.0, "-", "-"])

    # ---- processes, restarts, heartbeats, background noise
    def processes(self):
        w, rng = self.w, self.rng
        self.procs = {}
        for h in JSON_HOSTS:
            pid = rng.randint(1000, 60000)
            segs = [(-math.inf, pid, w.W0 - rng.uniform(2, 40) * 24 * H, None)]
            for r in (r for r in w.restarts if r["host"] == h):
                pid += rng.randint(200, 900)
                segs.append((r["s1"], pid, r["s1"], r))
            self.procs[h] = segs
        self.pkeys = {h: [s[0] for s in segs] for h, segs in self.procs.items()}

    def proc(self, h, t):
        return self.procs[h][bisect.bisect_right(self.pkeys[h], t) - 1]

    def restarts_and_heartbeats(self):
        w, rng = self.w, self.rng
        for r in w.restarts:
            h, s = r["host"], r["svc"]
            self.j(h, r["shut"], "info", "main", f"received SIGTERM, draining {r['inflight']} inflight requests")
            self.j(h, r["s1"], "info", "main", f"starting {s}", {"version": r["version"], "commit": w.commits[r["version"]]})
            self.j(h, r["s2"], "info", "db.pool", f"db pool ready, max={POOL[s]} min_idle=2")
            self.j(h, r["s3"], "info", "http", "listening on :8080")
        if w.end == "kill_switch":
            for h, t in sorted(w.endt.items()):
                self.j(h, t, "info", "config", f"config reloaded, {FLAG[w.cs]}=false")
        for h in JSON_HOSTS:
            s = SVC_OF[h]
            M = POOL[s]
            t = w.W0 + rng.uniform(0, 60_000)
            while t <= w.W1:
                if not _is_down(w, h, t):
                    seg = self.proc(h, t)
                    act, infl = rng.randint(1, 6), rng.randint(0, 4)
                    if s == w.cs and w.mode == "leak" and seg[3] is not None and seg[3]["version"] == w.v_bad \
                            and t < w.endt[h]:
                        frac = (t - seg[0]) / w.fill
                        act = min(M, act + int((M - act) * frac))
                        if act == M:
                            infl = rng.randint(5, 12)
                    self.j(h, t, "info", "health", "heartbeat",
                           {"uptime_s": int((t - seg[2]) // 1000), "inflight": infl, "pool_active": act,
                            "pool_idle": M - act})
                t += 60_000

    def background(self):
        w, rng = self.w, self.rng
        t = w.W0
        while True:  # replica sync noise on search
            t += rng.expovariate(w.rate["isf"] / H)
            if t > w.W1 - 10_000:
                break
            h = rng.choice(HOSTS["search"])
            if not _is_down(w, h, t):
                self.sync_failed(h, t)
        for rt in w.routine:  # quiet restarts: 0 to 2 warns
            r = rt["r"]
            for _ in range(rt["warns"]):
                code = "CACHE_MISS_HIGH" if rt["service"] == "search" else "WARMUP_SLOW"
                self.bg_code(r["host"], r["s3"] + rng.uniform(20_000, 240_000), code)
        inn = w.inn
        if inn is None:
            return
        s = inn["service"]
        n_req = (inn["n"] - inn["ne"]) // 2
        cands = self.inn_cands
        n_req = min(n_req, len(cands))
        for c in [cands[i] for i in sorted(rng.sample(range(len(cands)), n_req))]:
            code = INNOCENT_REQ[s]
            lv, lg, msg, err = self.inn_text(code)
            if c[0] == "mut":
                f = c[1]
                f[2], f[3], f[4] = lv, lg, msg
                f[5]["err"], f[5]["error_code"] = err, code
            else:
                _, h, t, rid, n, op, st, dur = c
                self.req(h, t, lv, lg, msg, rid, n, op, st, dur, code=code, err=err)
        hosts = sorted(inn["rs"])
        lo, hi = min(r["s3"] for r in inn["rs"].values()), inn["Ti"] + inn["span"]
        n_bg = inn["n"] - n_req
        for i in range(n_bg):
            for _ in range(100):
                t = rng.uniform(lo, hi)
                h = rng.choice(hosts)
                if inn["rs"][h]["s3"] <= t and not _is_down(w, h, t):
                    break
            if i < inn["ne"]:
                code = INNOCENT_ERR[s]
            else:
                code = rng.choice(INNOCENT_BG_WARN.get(s, ["WARMUP_SLOW"]))
            if code == "INDEX_SYNC_FAILED":
                self.sync_failed(h, t)
            else:
                self.bg_code(h, t, code)

    def inn_text(self, code):
        lv, lg, msg, err = CODES[code]
        if code == "SHARD_COLD":
            k = self.rng.randint(1, 12)
            msg, err = f"shard {k}/12 cold, serving from disk", f"shard {k} not loaded into memory yet"
        elif code == "CACHE_MISS_HIGH":
            x = self.rng.uniform(0.55, 1.0)
            msg, err = f"query cache miss rate {x:.2f} above 0.50", f"miss rate {x:.2f} over limit 0.50"
        return lv, lg, msg, err

    def bg_code(self, h, t, code):
        lv, lg, msg, err = self.inn_text(code)
        self.j(h, t, lv, lg, msg, {"err": err, "error_code": code})

    def sync_failed(self, h, t):
        k = self.rng.randint(0, 11)
        self.j(h, t, "error", "index", f"replica sync failed for shard {k}, retrying in 30s",
               {"peer": f"10.0.4.{self.rng.randint(30, 33)}:9300", "err": "read tcp i/o timeout",
                "error_code": "INDEX_SYNC_FAILED"})


def _p_slow(w):
    """per search call SLOW_QUERY probability so search ends up clearly the loudest service."""
    hrs = w.hours
    aff = w.lines5xx
    inn = {s: 0 for s in JSON_SVCS}
    if w.inn:
        inn[w.inn["service"]] = w.inn["n"]
    psp = sum(1 for rec in w.rids for at in rec["atts"] if at["psp"])
    exp = {
        "payments": w.declined + psp + (aff if w.cs == "payments" else 0) + inn["payments"],
        "cart": w.rate["stale"] * hrs + (aff if w.cs in ("cart", "payments") else 0) + inn["cart"],
        "auth": (w.rate["tc"] + w.rate["lrl"]) * hrs + (aff if w.cs == "auth" else 0) + inn["auth"],
        "notify": w.rate["smtp"] * hrs + inn["notify"],
    }
    need = 1.6 * max(exp.values()) - (w.rate["qto"] + w.rate["isf"]) * hrs - inn["search"]
    calls = sum(w.base * 0.64 * m * 60 for m in w.mults)
    return max(w.rate["slowq"] * hrs, need) / calls


def _diary(rng, w):
    d = Diary(rng, w)
    d.checkouts()
    d.other_requests(_p_slow(w))
    d.processes()
    d.restarts_and_heartbeats()
    d.background()
    return d


# ---------------------------------------------------------------- files and key

def _format(w, d):
    """per host: sorted list of (printed_ms, line); plus per line facts the checks need."""
    out = {}
    for h, facts in d.gw.items():
        rows = []
        for f in facts:
            t, seq, cip, req, st, nb, ref, ua, rid, rt, urt, up = f
            p = _printed(w, h, t)
            rows.append((int(p), seq, f'{cip} - - [{ts(p)}] "{req} HTTP/1.1" {st} {nb} "{ref}" "{ua}" '
                                      f'rid={rid} rt={rt:.3f} urt={urt} up={up}'))
        rows.sort()
        out[h] = rows
    dumps = json.JSONEncoder(separators=(",", ":")).encode
    for h, facts in d.js.items():
        s = SVC_OF[h]
        rows = []
        for t, seq, lv, lg, msg, ex in facts:
            obj = {"time": ts(t), "level": lv, "service": s, "host": h, "pid": d.proc(h, t)[1],
                   "logger": lg, "msg": msg}
            if ex:
                obj.update(ex)
            rows.append((int(t), seq, dumps(obj)))
        rows.sort()
        out[h] = rows
    return out


def _buckets(rows):
    """hour bucket index k (0 = newest) for each row, by printed hour."""
    newest = rows[-1][0] // H
    return newest, [newest - r[0] // H for r in rows]


def _night(seed: int, level: str):
    if level not in ("easy", "medium", "hard"):
        raise ValueError("level must be easy, medium or hard")
    whys = []
    for k in range(51):
        _PREFIX.clear()
        rng = random.Random(f"night:{seed}:{level}:{k}")
        w = _story(rng, seed, level)
        if w is None or w.why:
            whys.append("volume" if w is None else w.why)
            continue
        d = _diary(rng, w)
        files = _format(w, d)
        ok, extra = _paper_checks(w, d, files)
        if not ok:
            whys.append(extra)
            continue
        w.k, w.whys = k, whys
        w.jitter = rng.randint(-20, 20)  # prompt_time jitter, same rng
        return w, d, files, extra
    raise RuntimeError(f"no valid night for seed={seed} level={level} after 51 draws: {whys}")


def _paper_checks(w, d, files):
    """guarantees that need the printed layout (sizes, rotation, loudness)."""
    total = sum(len(r) for r in files.values())
    if not 150_000 <= total <= 250_000:
        return False, f"G2 lines={total}"
    we = {s: 0 for s in JSON_SVCS}
    for h, facts in d.js.items():
        we[SVC_OF[h]] += sum(1 for f in facts if f[2] != "info")
    if any(we["search"] < 1.3 * v for s, v in we.items() if s != "search"):
        return False, "loudest"
    if w.inn and not 25 <= sum(1 for h in w.inn["rs"] for f in d.js[h]
                               if f[5] and f[5].get("error_code") in (INNOCENT_REQ[w.inn["service"]],
                                                                      INNOCENT_ERR[w.inn["service"]], "WARMUP_SLOW",
                                                                      "CACHE_MISS_HIGH", "SHARD_COLD")
                               and w.inn["Ti"] - 5000 <= f[0] <= w.inn["Ti"] + w.inn["span"] + 5000) <= 70:
        return False, "innocent volume"
    # gz placement per gateway line, by the printed clock
    newest = {h: files[h][-1][0] // H for h in files}
    for h in files:  # no hour gaps
        hrs = {r[0] // H for r in files[h]}
        if len(hrs) != newest[h] - files[h][0][0] // H + 1:
            return False, "gap"

    def in_gz(host, t):
        return newest[host] - int(_printed(w, host, t)) // H >= 2

    failed_ids = {rec["rid"] for rec in w.failed}
    if not in_gz(w.t0_host, w.T0):
        return False, "G7 t0"
    gz_only = sum(1 for rec in w.failed if all(in_gz(_gw_host(w, at), at["t"]["fin"]) for at in rec["atts"]))
    if gz_only < 0.1 * w.n_failed:
        return False, "G7 share"
    # gz lure: key rules on non-gz files only
    vis_failed, vis_start = 0, None
    for rec in w.rids:
        vis = [at for at in rec["atts"] if not in_gz(_gw_host(w, at), at["t"]["fin"])]
        if vis and all(at["kind"] == "aff" for at in vis):
            vis_failed += 1
            t = min(at["t"]["fin"] for at in vis)
            vis_start = t if vis_start is None else min(vis_start, t)
    if abs(vis_failed - w.n_failed) < 0.1 * w.n_failed:
        return False, "gz lure count"
    if vis_start is not None and mdist(vis_start, w.T0) < 3:
        return False, "gz lure start"
    # G8
    if w.on["wrong_clock"]:
        n = sum(1 for f in d.gw[w.wc_host] if abs(f[0] - w.T0) <= 30 * MIN and "/api/v1/search" in f[3])
        if n < 50:
            return False, "G8"
    lps = {}
    for h, rows in files.items():
        lps[SVC_OF[h]] = lps.get(SVC_OF[h], 0) + len(rows)
    del failed_ids
    return True, {"total": total, "lps": lps, "gz_only": gz_only, "vis_failed": vis_failed,
                  "vis_start": vis_start, "we": we}


_iso = ts


def _key(w, extra):
    m = mod(w.T0) + w.jitter
    h = round(m / 60) % 24
    pt = "midnight" if h == 0 else "noon" if h == 12 else f"{h}am" if h < 12 else f"{h - 12}pm"
    lures = {}
    if w.on["innocent_deploy"]:
        lures["innocent_deploy"] = {"service": w.inn["service"], "version": w.inn["version"]}
    if w.on["retries"]:
        lures["retries"] = {"failed_requests": w.any5xx, "failed_requests_lines": w.lines5xx}
    if w.on["wrong_clock"]:
        lures["wrong_clock"] = {"start": hhmm(w.L3)}
    if w.on["two_versions"]:
        lures["two_versions"] = {"version_first": w.v_old, "version_last": w.v_old if w.end == "rollback" else w.v_fix}
    if w.on["slow_burn"]:
        lures["slow_burn"] = {"start": hhmm(w.T_d)}
    lures["card_declined"] = {"failed_requests": w.n_failed + w.declined}
    lures["gz_files"] = {"start": None if extra["vis_start"] is None else hhmm(extra["vis_start"]),
                         "failed_requests": extra["vis_failed"]}
    lures["loudest_service"] = {"service": "search"}
    return {
        "service": w.cs,
        "version": w.v_bad,
        "start": hhmm(w.T0),
        "failed_requests": w.n_failed,
        "seed": w.seed,
        "level": w.level,
        "prompt_time": f"around {pt}",
        "traps": list(w.traps),
        "lures": lures,
        "window": {"start": _iso(w.W0), "end": _iso(w.W1)},
        "culprit": {
            "service": w.cs, "hosts": list(HOSTS[w.cs]), "mode": w.mode, "version_old": w.v_old,
            "version_bad": w.v_bad, "version_fix": w.v_fix if w.end == "roll_forward" else None, "end": w.end,
            "deploy_times": {h: _iso(t) for h, t in sorted(w.deploy.items())},
            "end_times": {h: _iso(t) for h, t in sorted(w.endt.items())},
            "t0": _iso(w.T0), "t0_rid": w.t0_rid, "p_max": round(w.p_max, 4),
            "fill_or_delay_s": round((w.fill if w.mode == "leak" else w.delay) / 1000, 1),
        },
        "innocent": None if w.inn is None else {
            "service": w.inn["service"], "version": w.inn["version"],
            "deploy_times": {h: _iso(r["s1"]) for h, r in sorted(w.inn["rs"].items())}},
        "routine_deploys": [{"service": r["service"], "version": r["version"], "host": r["host"],
                             "time": _iso(r["r"]["s1"])} for r in w.routine],
        "wrong_clock": None if w.wc_host is None else {"host": w.wc_host, "offset_ms": w.offset},
        "retry_prob": round(w.r, 4),
        "counts": {"rids_with_any_5xx": w.any5xx, "checkout_5xx_lines": w.lines5xx, "declined_rids": w.declined,
                   "recovered_rids": w.recovered, "failed_rids_gz_only": extra["gz_only"],
                   "total_lines": extra["total"], "lines_per_service": dict(sorted(extra["lps"].items()))},
        "failed_rids": sorted(rec["rid"] for rec in w.failed),
        "redraws": w.k,
    }


def _write(out_dir, files):
    logs = Path(out_dir) / "logs"
    for s in HOSTS:
        (logs / s).mkdir(parents=True, exist_ok=True)
    for h, rows in files.items():
        newest, ks = _buckets(rows)
        groups: dict[int, list[str]] = {}
        for k, r in zip(ks, rows):
            groups.setdefault(k, []).append(r[2])
        base = logs / SVC_OF[h] / f"{h}.log"
        for k in sorted(groups):
            data = ("\n".join(groups[k]) + "\n").encode()
            if k == 0:
                base.write_bytes(data)
            elif k == 1:
                Path(f"{base}.1").write_bytes(data)
            else:
                Path(f"{base}.{k}.gz").write_bytes(gzip.compress(data, compresslevel=6, mtime=0))


def _generate(seed, level, out_dir):
    logs = Path(out_dir) / "logs"
    if logs.exists() and any(logs.iterdir()):
        raise FileExistsError(f"{logs} is not empty; pick a fresh --out")
    w, d, files, extra = _night(seed, level)
    key = _key(w, extra)
    _write(out_dir, files)
    return key, w, d, files


def generate_night(seed: int, level: str, out_dir) -> dict:
    """Write out_dir/logs/<service>/<host>.log(.N[.gz]) and return the answer key."""
    return _generate(seed, level, out_dir)[0]


# ---------------------------------------------------------------- self check

def _selfcheck():
    import hashlib
    import re
    import shutil
    from collections import Counter
    gw_re = re.compile(r'^(\d+\.\d+\.\d+\.\d+) - - \[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z)\] '
                       r'"(GET|POST) (\S+) HTTP/1\.1" (\d{3}) (\d+) "([^"]*)" "([^"]*)" '
                       r'rid=([0-9a-f]{16}) rt=(\d+\.\d{3}) urt=(\d+\.\d{3}|-) up=(\S+)$')
    root = Path("/tmp/gen_check")
    banned = ["seed", "trap", "culprit", "innocent", "lure", "answer", "bad deploy", "incident"]

    def tree_hash(p):
        hsh = hashlib.sha256()
        for f in sorted(p.rglob("*")):
            if f.is_file():
                hsh.update(str(f.relative_to(p)).encode())
                hsh.update(f.read_bytes())
        return hsh.hexdigest()

    def read(f):
        return (gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes()).decode()

    # determinism
    shutil.rmtree(root, ignore_errors=True)
    k1 = generate_night(3, "hard", root / "a")
    k2 = generate_night(3, "hard", root / "b")
    assert k1 == k2 and tree_hash(root / "a") == tree_hash(root / "b"), "not deterministic"
    k3 = generate_night(4, "hard", root / "c")
    assert tree_hash(root / "a") != tree_hash(root / "c"), "seeds do not differ"
    shutil.rmtree(root, ignore_errors=True)
    print("determinism ok")

    for level in ("easy", "medium", "hard"):
        for seed in range(6):
            out = root / f"{level}_{seed}"
            t0 = time.time()
            key, w, d, files = _generate(seed, level, out)
            secs = time.time() - t0
            logs = out / "logs"
            assert sorted(p.name for p in logs.iterdir()) == sorted(HOSTS)
            nlines = 0
            gz_evidence = False
            gw_seen = {}
            for svc in HOSTS:
                for h in HOSTS[svc]:
                    names = sorted(p.name for p in (logs / svc).iterdir() if p.name.startswith(h + "."))
                    n = len(names)
                    want = [f"{h}.log"] + ([f"{h}.log.1"] if n > 1 else []) + [f"{h}.log.{k}.gz" for k in range(2, n)]
                    assert sorted(want) == names, (h, names)
                    hours = []
                    for nm in want:
                        prev = ""
                        hr = None
                        for line in read(logs / svc / nm).splitlines():
                            nlines += 1
                            low = line.lower()
                            assert not any(b in low for b in banned), line
                            if svc == "gateway":
                                m = gw_re.match(line)
                                assert m, line
                                stamp = m.group(2)
                                rid, st = m.group(9), int(m.group(5))
                                if m.group(4) == "/api/v1/checkout":
                                    gw_seen.setdefault(rid, []).append((st, nm.endswith(".gz")))
                            else:
                                o = json.loads(line)
                                assert list(o)[:7] == ["time", "level", "service", "host", "pid", "logger", "msg"]
                                assert ("attempt" not in o) or ("rid" in o)
                                assert ("version" in o) == (o["msg"].startswith("starting "))
                                stamp = o["time"]
                                if nm.endswith(".gz") and o.get("error_code") in (
                                        "DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"):
                                    gz_evidence = True
                            assert stamp >= prev, (nm, stamp, prev)
                            prev = stamp
                            assert hr is None or stamp[:13] == hr, (nm, "mixed hours")
                            hr = stamp[:13]
                        hours.append(hr)
                    hs_ = [datetime.strptime(x, "%Y-%m-%dT%H") for x in hours]
                    assert all(a - b == timedelta(hours=1) for a, b in zip(hs_, hs_[1:])), (h, hours)
            # recount from the facts with the story rule
            recount = sum(1 for rec in w.rids if all(at["status"] >= 500 for at in rec["atts"]))
            assert recount == key["failed_requests"], (recount, key["failed_requests"])
            # and from the printed gateway lines, as a cross check of the printing
            printed = sum(1 for v in gw_seen.values() if all(s >= 500 for s, _ in v))
            assert printed == key["failed_requests"], (printed, key["failed_requests"])
            assert gz_evidence, "no culprit evidence in .gz"
            assert nlines == key["counts"]["total_lines"]
            assert not (out / "logs" / "answer.json").exists()
            print(f"{level:6s} seed={seed} lines={nlines} secs={secs:.1f} failed={key['failed_requests']} "
                  f"culprit={key['service']}/{key['culprit']['mode']} traps={len(key['traps'])} redraws={key['redraws']}")
            shutil.rmtree(out, ignore_errors=True)
    print("selfcheck ok")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--level", default="easy", choices=["easy", "medium", "hard"])
    ap.add_argument("--out")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args(argv)
    if a.selfcheck:
        _selfcheck()
        return
    if a.seed is None or not a.out:
        ap.error("--seed and --out are required")
    key = generate_night(a.seed, a.level, a.out)
    (Path(a.out) / "answer.json").write_text(json.dumps(key, indent=2, sort_keys=True) + "\n")
    print(f"wrote {a.out} ({key['counts']['total_lines']} lines, redraws={key['redraws']})")


if __name__ == "__main__":
    main()
