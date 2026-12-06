#!/usr/bin/env python3
"""Log generator for "find the bad deploy", version 2 (see SPEC.next.md).

Story first, then the diary: the night is simulated as facts (checkouts, attempts,
hosts and process versions over time, flags, deploys, clock offset, outage), the
answer key and every lure are counted from those facts, and only then are log
lines printed from them. Standard library only.
"""

from __future__ import annotations

import argparse
import bisect
import gzip
import json
import math
import random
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
TRAPS2 = ["canary", "flag", "decoy_deploy", "sibling_restart", "constant_noise", "retries", "contract",
          "rotation_lure", "outage", "wrong_clock", "rollback_redeploy"]
FLAGS = {
    "auth": ["auth.token_v2", "auth.session_refresh", "auth.login_captcha"],
    "cart": ["cart.items_v2", "cart.saved_items", "cart.bundle_pricing"],
    "payments": ["payments.charge_v2", "payments.psp_retry", "payments.upi_intent"],
    "search": ["search.rank_v4", "search.typo_tolerance", "search.synonyms"],
    "notify": ["notify.receipt_v3", "notify.smtp_batch", "notify.sms_fallback"],
}
UNRELEASED = {"auth": "auth.passkeys", "cart": "cart.gift_wrap", "payments": "payments.bnpl",
              "search": "search.vector_recall", "notify": "notify.whatsapp"}
NEIGHBOUR = {"cart": "payments", "payments": "cart", "auth": "cart"}
FIELD = {"auth": "ah", "cart": "ch", "payments": "ph"}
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
EASY_STATUS = {("payments", "leak"): 504, ("payments", "breakage"): 502, ("cart", "leak"): 503,
               ("cart", "breakage"): 500, ("auth", "leak"): 503, ("auth", "breakage"): 500}
LOUD_CODE = {"auth": "TOKEN_VERIFY_FAILED", "cart": "CART_DECODE_FAILED", "payments": "PSP_AUTH_FAILED"}
CULPRIT_CODES = ["DB_POOL_TIMEOUT", "TOKEN_VERIFY_FAILED", "CART_DECODE_FAILED", "PSP_AUTH_FAILED"]
CONTRACT_CODES = ["CHARGE_TOKEN_REJECTED", "CHARGE_REJECTED", "ORDER_RESULT_INVALID"]
INNOCENT_REQ = {"search": "SHARD_COLD", "notify": "TEMPLATE_CACHE_COLD", "auth": "TOKEN_CACHE_COLD",
                "cart": "PRICE_CACHE_COLD", "payments": "PSP_CONN_RESET"}
INNOCENT_ERR = {"search": "INDEX_SYNC_FAILED", "notify": "TEMPLATE_SYNC_FAILED", "auth": "JWKS_REFRESH_FAILED",
                "cart": "PRICE_SYNC_FAILED", "payments": "FX_RATES_SYNC_FAILED"}
NOISE_CODE = {"auth": "TOKEN_CACHE_ERROR", "cart": "PRICE_CACHE_ERROR"}
H = 3600_000
MIN = 60_000
B36 = "0123456789abcdefghijklmnopqrstuvwxyz"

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
    "DB_POOL_TIMEOUT": ("error", "db.pool", "could not get a db connection", None),
    "TOKEN_VERIFY_FAILED": ("error", "token", "token verification failed", "no verifier for signing key kid=k2"),
    "CART_DECODE_FAILED": ("error", "cart.store", "could not decode stored cart", "unexpected field type in stored cart record"),
    "PSP_AUTH_FAILED": ("error", "client.psp", "card processor rejected request signature", "processor returned 401 invalid_signature"),
    "UPSTREAM_TIMEOUT": ("error", "client.payments", "checkout failed, payments call timed out", "deadline exceeded after 2500ms calling POST /charge"),
    "UPSTREAM_ERROR": ("error", "client.payments", "checkout failed, payments returned an error", "POST /charge returned 502"),
    "CHARGE_TOKEN_REJECTED": ("error", "authn", "charge rejected: caller token not accepted", "token rejected: signature invalid (issuer=auth)"),
    "CHARGE_REJECTED": ("warn", "client.payments", "checkout failed, payments rejected the charge request", "POST /charge returned 401: token rejected"),
    "ORDER_RESULT_INVALID": ("error", "checkout", "order confirmation failed: required field status missing", "decode order result: required field status is missing"),
    "PSP_UNAVAILABLE": ("error", "client.psp", "charge failed, card processor unavailable", "connect psp.example.net:443: connection refused"),
    "TOKEN_CACHE_ERROR": ("error", "token.cache", "token cache read failed, verified against db", "cache get: connection reset by peer"),
    "PRICE_CACHE_ERROR": ("error", "cart.store", "price cache read failed, loaded from db", "cache get: connection reset by peer"),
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
# AM2 (expert): the partner client (name, user agent) and the attempt kinds that write the incident lines
PARTNERS = [("brindle-orders", "BrindleOrders/2.4.1 python-httpx/0.27.0"),
            ("quillmart-sync", "QuillmartSync/1.9.3 okhttp/4.12.0"),
            ("orbisell-connect", "Orbisell-Connect/3.0.7 Go-http-client/1.1"),
            ("tessaly-feed", "TessalyFeed/5.2.0 Java/17.0.9")]
AFF = ("aff", "tr", "burst")
# AM3.5 (expert): ordinary integration clients that share the partner's coarse `api` channel
INTEGRATIONS = ["KestrelCommerce/1.8.2 python-httpx/0.27.2", "LoomlyShop/4.0.1 Apache-HttpClient/4.5.14",
                "Parcelwise/2.2.0 node-fetch/3.3.2", "MerchantryBridge/0.9.7 Go-http-client/1.1",
                "ShopgridAgent/3.4.4 axios/1.6.8"]
LOOKAHEAD = 3500  # AM3 fix (expert): a host must stay up this long after arrival, longer than any step takes
# AM3 (expert): one flag namespace for the whole shop, product style names with no service in them
GENERIC_FLAGS = ["amber_banner", "cobalt", "festive_theme", "juniper", "lotus_v2", "marigold", "monsoon_sale",
                 "nimbus", "orchid_v3", "pebble", "quartz_v2", "saffron"]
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


class Bad(Exception):
    """a MUST failed for this draw; redraw."""


# ---------------------------------------------------------------- story: deploys, flags

def _restart(rng, w, host, version, s1=None, shut=None, kind="drain", inflight=None):
    lo, hi = (1500, 3500) if kind == "drain" else (3000, 8000)
    if s1 is None:
        s1 = shut + rng.uniform(lo, hi)
    else:
        shut = s1 - rng.uniform(lo, hi)
    s2 = s1 + rng.uniform(1000, 1600)
    s3 = s2 + rng.uniform(1500, 2500)
    for a, b in w.down.get(host, ()):
        if shut <= b + 5000 and a <= s3 + 5000:
            raise Bad("restart overlap")
    r = {"host": host, "svc": SVC_OF[host], "shut": shut, "s1": s1, "s2": s2, "s3": s3, "version": version,
         "kind": kind, "inflight": rng.randint(0, 4) if inflight is None else inflight}
    w.restarts.append(r)
    w.down.setdefault(host, []).append((shut, s3))
    if version not in w.commits:
        w.commits[version] = f"{rng.getrandbits(28):07x}"
    return r


def _rolling(rng, w, svc, version, t, max_gap=60_000):
    out = {}
    for h in rng.sample(HOSTS[svc], len(HOSTS[svc])):
        out[h] = _restart(rng, w, h, version, s1=t)
        t += rng.uniform(20_000, max_gap)
    return out


def _is_down(w, host, t):
    for a, b in w.down.get(host, ()):
        if a <= t <= b:
            return True
    return False


def _fevent(rng, w, svc, name, pct, t, kind, anchor=None):
    """one flag event: one line per host of svc, second 0.5 to 3 s after the first.
    anchor: host whose line is exactly at t (the other goes before or after, order uniform).
    expert (AM3.3): every json host logs it, all lines within 3 s, and the event belongs to no service."""
    if w.expert:
        offs = {h: rng.uniform(0, 3000) for h in JSON_HOSTS}
        base = t - (offs[anchor] if anchor else min(offs.values()))
        ev = {"svc": "all", "name": name, "pct": pct, "times": {h: base + o for h, o in offs.items()},
              "t": base + min(offs.values()), "kind": kind}
        w.fevents.append(ev)
        return ev
    d = rng.uniform(500, 3000)
    if anchor is None:
        order = rng.sample(HOSTS[svc], len(HOSTS[svc]))
        times = {order[0]: t}
        if len(order) > 1:
            times[order[1]] = t + d
    else:
        times = {anchor: t, other(svc, anchor): t + d if rng.random() < 0.5 else t - d}
    ev = {"svc": svc, "name": name, "pct": pct, "times": times, "t": min(times.values()), "kind": kind}
    w.fevents.append(ev)
    return ev


def _window_and_versions(rng, w):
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
    w.mults = [mult(w.W0 + i * MIN) for i in range(length + 1)]
    w.hours = length / 60
    exp_req = sum(w.base * m * 60 for m in w.mults)
    w.exp_req = exp_req
    f = 1.875 if w.level == "easy" else 1.93
    if not 156_000 <= exp_req * f + 11 * length + 1500 <= 244_000:
        raise Bad("volume")
    majors = rng.sample(range(1, 7), 5)
    w.old = {s: (M, rng.randint(3, 19), rng.randint(0, 9)) for s, M in zip(JSON_SVCS, majors)}
    w.commits = {}


def _story(rng, seed, level):
    w = SimpleNamespace(seed=seed, level=level, restarts=[], down={}, fevents=[], other_canaries=[],
                        routine=[], rotation=None, outage=None, decoy=None, sib=None, redeploy=None)
    mh, hard = level != "easy", level in ("hard", "expert")
    w.expert = level == "expert"
    _window_and_versions(rng, w)

    # culprit and mode (5.3)
    if level == "easy":
        w.cs, w.mode = rng.choice(["payments", "cart", "auth"]), rng.choice(["leak", "breakage"])
    elif level == "medium":
        w.cs, w.mode = rng.choice(["payments", "cart", "auth"]), "breakage"
    else:
        u = rng.random()
        if w.expert:  # AM3.4: loud is rare and always payments, so cart -> payments carries every failure
            # exact mix per aligned block of 12 seeds (5 / 5 / 2), fixed across redraws so the mix survives them
            blk = [("cart", "contract_cart")] * 5 + [("payments", "contract_payments")] * 5 + [("payments", "breakage")] * 2
            random.Random(f"mode:{seed // 12}:expert").shuffle(blk)
            w.cs, w.mode = blk[seed % 12]
        elif u < 0.4:
            w.cs, w.mode = "cart", "contract_cart"
        elif u < 0.8:
            w.cs, w.mode = "payments", "contract_payments"
        else:
            w.cs, w.mode = rng.choice(["payments", "cart", "auth"]), "breakage"
    M, m, p = w.old[w.cs]
    w.v_old, w.v_bad, w.v_fix = f"{M}.{m}.{p}", f"{M}.{m + 1}.0", f"{M}.{m + 1}.1"
    w.nb = NEIGHBOUR[w.cs]
    w.r = rng.uniform(0.75, 0.95) if level == "easy" else rng.uniform(0.55, 0.85)
    w.f = rng.uniform(0.13, 0.22)
    if hard:
        w.wc_host, w.offset = rng.choice(HOSTS["gateway"]), -rng.randint(200_000, 420_000)
    else:
        w.wc_host, w.offset = None, 0
    w.skew = {w.wc_host: w.offset} if w.wc_host else {}
    w.decline = rng.uniform(0.02, 0.04)
    ph = w.base * 3600 * 0.85
    w.rate = {k: rng.uniform(a, b) for k, (a, b) in sorted({
        "tc": (30, 50), "lrl": (5, 15), "stale": (10, 30), "psp": (5, 15), "smtp": (20, 60),
        "slowq": (10, 30), "qto": (3, 10), "isf": (1, 4), "bots": (20, 60)}.items())}
    w.p_tc = w.rate["tc"] / (ph * 0.30)
    w.p_psp = w.rate["psp"] / (ph * 0.12)
    w.p_smtp = w.rate["smtp"] / (ph * 0.12)
    w.client = "generic" if hard else "strict"
    if level == "easy":
        w.end = rng.choice(["rollback", "roll_forward"])
    elif level == "medium":
        w.end = rng.choice(["flag_off", "rollback"])
    else:
        w.end = rng.choice(["flag_off", "rollback_redeploy"])
    w.N = rng.choice([s for s in ("auth", "cart") if s != w.cs]) if mh else None
    w.q = rng.uniform(0.12, 0.18) if mh else 0.0
    w.rev0 = {s: rng.randint(100, 900) for s in JSON_SVCS}
    w.rev0["all"] = w.rev0["auth"]  # AM3.3: expert has one shop wide counter

    fh_end = w.W1 // H * H
    w.fh_end = fh_end
    upper = fh_end - (2.25 * H if w.end == "rollback_redeploy" else 1.25 * H)
    T0t = rng.uniform(w.W0 + 2.5 * H, upper)
    w.T0t = T0t
    hs = HOSTS[w.cs]
    w.bad_flag = None
    w.T_flag = None
    if level == "easy":
        w.fill = w.ramp = w.delay = 0.0
        if w.mode == "leak":
            w.p_max = rng.uniform(0.5, 0.9)
            w.fill = rng.uniform(40_000, 100_000)
            w.ramp = rng.uniform(30_000, 120_000)
            lead = w.fill + 15_000
        else:
            w.p_max = rng.uniform(0.35, 0.7)
            lead = 15_000
        w.T_d = T0t - lead
        w.T_end = T0t + rng.uniform(21, 44) * MIN
        order = rng.sample(hs, 2)
        w.deploy = {order[0]: w.T_d, order[1]: w.T_d + rng.uniform(20_000, 60_000)}
        for h in order:
            _restart(rng, w, h, w.v_bad, s1=w.deploy[h])
        endv = w.v_old if w.end == "rollback" else w.v_fix
        order = rng.sample(hs, 2)
        w.endt = {order[0]: w.T_end, order[1]: w.T_end + rng.uniform(20_000, 60_000)}
        for h in order:
            _restart(rng, w, h, endv, shut=w.endt[h], inflight=rng.randint(6, 14) if w.mode == "leak" else None)
        w.bad = {h: (w.deploy[h], w.endt[h]) for h in hs}
        w.canary = w.sibling = None
        w.p = w.p_max
        w.share_target = None
    else:
        w.T_flag = T_flag = T0t - rng.uniform(5_000, 45_000)
        w.T_end = T0t + rng.uniform(30.5, 59.5) * MIN
        w.T_X = rng.uniform(w.W0 + 15 * MIN, T_flag - 90 * MIN)
        w.canary = rng.choice(hs)
        w.sibling = other(w.cs, w.canary)
        w.bad_flag = rng.choice(GENERIC_FLAGS if w.expert else FLAGS[w.cs])
        _restart(rng, w, w.canary, w.v_bad, s1=w.T_X)
        w.deploy = {w.canary: w.T_X}
        # decoy deploy on the neighbour
        Mn, mn, _ = w.old[w.nb]
        v_dec = f"{Mn}.{mn + 1}.{rng.randint(0, 3)}"
        T_dec = rng.uniform(T_flag - 6 * MIN, T_flag - 2 * MIN)
        if w.expert:  # AM3.2: only the neighbour host with the bad host's number gets the new version
            w.aff_p = rng.uniform(0.80, 0.88)
            dh = HOSTS[w.nb][HOSTS[w.cs].index(w.canary)]
            rs = {dh: _restart(rng, w, dh, v_dec, s1=T_dec)}
        else:
            rs = _rolling(rng, w, w.nb, v_dec, T_dec, max_gap=min(60_000, T_flag - 60_000 - T_dec))
        w.decoy = {"service": w.nb, "version": v_dec, "Ti": T_dec, "rs": rs, "span": rng.uniform(5, 12) * MIN,
                   "n": rng.randint(28, 64), "ne": rng.randint(2, 6)}
        # sibling restart on X-1
        T_r = rng.uniform(T_flag - 40 * MIN, T_dec - 2 * MIN)
        kind = rng.choice(["oom", "drain"])
        w.sib = _restart(rng, w, w.sibling, w.v_old, s1=T_r, kind=kind)
        # end of the incident
        w.endt = {w.canary: w.T_end}
        _fevent(rng, w, w.cs, w.bad_flag, 100, T_flag, "bad", anchor=w.canary)
        if w.end == "flag_off":
            _fevent(rng, w, w.cs, w.bad_flag, 0, w.T_end, "off", anchor=w.canary)
        else:
            _restart(rng, w, w.canary, w.v_old, shut=w.T_end)
        if w.end == "rollback_redeploy":
            rd = rng.uniform(30, 60) * MIN
            fo = rng.uniform(28 * MIN, rd - 30_000)
            _fevent(rng, w, w.cs, w.bad_flag, 0, w.T_end + fo, "off")
            w.redeploy = _rolling(rng, w, w.cs, w.v_bad, w.T_end + rd)
            if max(r["s3"] for r in w.redeploy.values()) + 15 * MIN > w.W1:
                raise Bad("redeploy late")
        # p from the target share (bisection)
        w.share_target = s = rng.uniform(0.06, 0.14)

        def share(pp):
            q1 = pp / 2
            pq = q1 * ((1 - w.r) + w.r * q1 * ((1 - w.r) + w.r * q1))
            return pq * (1 - w.f) * (1 - w.decline)
        lo, hi = 0.3, 0.95
        if not share(lo) <= s <= share(hi):
            raise Bad("p")
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if share(mid) < s else (lo, mid)
        w.p = w.p_max = (lo + hi) / 2
        # card processor outage and the deploy before it (hard)
        if hard:
            for _ in range(50 if w.expert else 1):  # AM2.3: expert redraws only the outage time
                O_e = rng.uniform(w.W0 + 80 * MIN, T0t - 61 * MIN)
                O_s = O_e - rng.uniform(4, 9) * MIN
                if not (w.expert and O_s - 30 * MIN <= w.T_X <= O_e + 30 * MIN):
                    break
            pre = rng.choice([x for x in JSON_SVCS if x not in (w.cs, w.nb)])
            Mp, mp, pp = w.old[pre]
            v_pre = f"{Mp}.{mp}.{pp + 1}"
            prs = _rolling(rng, w, pre, v_pre, O_s - rng.uniform(2, 8) * MIN)
            if max(r["s3"] for r in prs.values()) >= O_s:
                raise Bad("pre-outage deploy late")
            w.outage = {"O_s": O_s, "O_e": O_e, "pre": pre, "version": v_pre, "rs": prs,
                        "warns": rng.randint(0, 2)}
            if w.expert and O_s - 30 * MIN <= w.T_X <= O_e + 30 * MIN:  # AM2.3
                raise Bad("AM2.3 spacing")
        # AM1 staged rollouts on the other two-host services
        for s_ in [x for x in ("auth", "cart", "payments", "search") if x not in (w.cs, w.nb)]:
            lo_t = w.W0 + 10 * MIN
            if w.outage and s_ == w.outage["pre"]:
                lo_t = max(lo_t, max(r["s3"] for r in w.outage["rs"].values()) + 5 * MIN)
            hi_t = min(T_flag, T_dec) - 61 * MIN
            hi_t = min(hi_t, lo_t + 90 * MIN)
            if hi_t < lo_t:
                raise Bad("AM1 placement")
            Ms, ms_, _ = w.old[s_]
            v = f"{Ms}.{ms_ + 1}.0"
            hst = rng.choice(HOSTS[s_])
            r = _restart(rng, w, hst, v, s1=rng.uniform(lo_t, hi_t))
            w.other_canaries.append({"service": s_, "host": hst, "version": v, "time": r["s1"], "r": r})
        # key rotation on both auth hosts
        if w.mode == "contract_cart":
            tr = T_flag - rng.uniform(4, 9) * MIN
        else:
            for _ in range(200):
                tr = rng.uniform(w.W0 + 10 * MIN, w.W1 - 10 * MIN)
                if abs(tr - T_flag) >= 45 * MIN:
                    break
            else:
                raise Bad("rotation placement")
        order = rng.sample(HOSTS["auth"], 2)
        kids = rng.sample(range(1 << 16), 2)
        w.rotation = {"times": {order[0]: tr, order[1]: tr + rng.uniform(200, 2000)}, "t": tr,
                      "kid_old": f"kid-{kids[0]:04x}", "kid_new": f"kid-{kids[1]:04x}",
                      "lure": w.mode == "contract_cart"}

    # routine deploys (quiet, >= 60 min from everything that matters)
    avoid = [T0t, w.T_d if level == "easy" else w.T_X]
    if mh:
        avoid += [w.T_flag]
    if w.outage:
        avoid += [w.outage["O_s"], w.outage["O_e"]]

    def far(t):
        return all(abs(t - x) >= 62 * MIN for x in avoid)
    if level == "easy":
        cands = [("svc", s_) for s_ in JSON_SVCS if s_ != w.cs]
    else:
        cands = [] if w.outage and w.outage["pre"] == "notify" else [("svc", "notify")]
        cands += [("follow", oc) for oc in w.other_canaries]
    for kind, c in rng.sample(cands, min(len(cands), rng.randint(1, 2))):
        if kind == "svc":
            for _ in range(200):
                t = rng.uniform(w.W0 + 10 * MIN, w.W1 - 15 * MIN)
                if far(t):
                    break
            else:
                continue
            M_, m_, p_ = w.old[c]
            ver = f"{M_}.{m_}.{p_ + 1}"
            for h in rng.sample(HOSTS[c], len(HOSTS[c])):
                r = _restart(rng, w, h, ver, s1=t)
                w.routine.append({"service": c, "version": ver, "host": h, "time": t, "r": r,
                                  "warns": rng.randint(0, 2) if h == HOSTS[c][0] else 0})
                t += rng.uniform(20_000, 60_000)
        else:  # the staged rollout's sibling catches up after the incident
            lo_t = max(w.T_end + 5 * MIN, T0t + 62 * MIN, w.T_flag + 62 * MIN)
            if w.redeploy:
                lo_t = max(lo_t, max(r["s3"] for r in w.redeploy.values()) + 2 * MIN)
            hi_t = w.W1 - 15 * MIN
            if lo_t > hi_t:
                continue
            h = other(c["service"], c["host"])
            r = _restart(rng, w, h, c["version"], s1=rng.uniform(lo_t, hi_t))
            w.routine.append({"service": c["service"], "version": c["version"], "host": h, "time": r["s1"],
                              "r": r, "warns": rng.randint(0, 2)})
    if not w.routine:
        raise Bad("routine placement")

    # scenery flag events
    n_ev = rng.randint(6, 15)
    n_unrel = rng.randint(1, 2) if w.client == "strict" else 0
    for i in range(n_ev):
        s_ = rng.choice(JSON_SVCS)
        name = UNRELEASED[s_] if i < n_unrel else rng.choice([x for x in (GENERIC_FLAGS if w.expert else FLAGS[s_])
                                                              if x != w.bad_flag])
        pct = rng.choice([0, 5, 10, 25, 50, 100])
        while True:
            t = rng.uniform(w.W0 + 2 * MIN, w.W1 - 2 * MIN)
            if w.T_flag is None or not (w.T_flag - 23_000 < t <= w.T_flag + 15 * MIN):
                break
        _fevent(rng, w, s_, name, pct, t, "scenery")
    if mh:
        s_ = rng.choice([w.nb, "search", "notify"])
        name = rng.choice([x for x in (GENERIC_FLAGS if w.expert else FLAGS[s_]) if x != w.bad_flag])
        _fevent(rng, w, s_, name, rng.choice([0, 5, 10, 25, 50, 100]),
                rng.uniform(w.T_flag - 10 * MIN, w.T_flag - 23_000), "near")
    w.fevents.sort(key=lambda e: e["t"])
    cnt = dict(w.rev0)
    for ev in w.fevents:
        cnt[ev["svc"]] += 1
        ev["rev"] = cnt[ev["svc"]]
    if w.rotation:
        for h, t in w.rotation["times"].items():
            if _is_down(w, h, t):
                raise Bad("rotation while down")
    w.restarts.sort(key=lambda r: r["s1"])
    for h in w.down:
        w.down[h].sort()
    if w.expert:
        _story_am2(rng, w)
    return w


def _story_am2(rng, w):
    """AM2: transient rate, partner client and its burst window, wrong clock on the bad host."""
    w.tr_u = rng.uniform(6, 14)
    w.partner, w.partner_ua = rng.choice(PARTNERS)
    w.partner_ips = [ip(rng), ip(rng)]
    w.partner_rate = rng.uniform(3, 8)
    B_s = w.T_flag - rng.uniform(3.5, 9.5) * MIN
    lo = max(6.0, (w.T_flag - B_s) / MIN + 2)
    w.B_s, w.B_e = B_s, B_s + rng.uniform(lo, 12) * MIN
    w.quiet = (w.T_flag - 16 * MIN, w.T_end + 1 * MIN)
    w.ints = [{"ua": u, "ips": [ip(rng) for _ in range(rng.randint(1, 2))]} for u in rng.sample(INTEGRATIONS, 3)]
    w.int_share = rng.uniform(0.09, 0.12)  # AM3.5: share of ordinary checkouts made by the integration clients
    w.o_b = 0
    if rng.random() < 2 / 3:
        w.o_b = rng.choice([-1, 1]) * rng.randint(150_000, 360_000)
        w.skew[w.canary] = w.o_b


# ---------------------------------------------------------------- story: traffic

def _p_easy(w, h, t):
    s, e = w.bad[h]
    if t < s or t >= e:
        return 0.0
    if w.mode == "leak":
        full = s + w.fill
        return 0.0 if t < full else w.p_max * min(1.0, (t - full) / w.ramp)
    return w.p_max if t >= s + w.delay else 0.0


def _pool_full(w, h, t):
    if w.level != "easy" or h not in w.bad:
        return False
    s, e = w.bad[h]
    return w.mode == "leak" and s + w.fill <= t < e


def _bad_active(w, h, t):
    s, e = w.bad[h]
    return s <= t < e and not _is_down(w, h, t)


def _fault_on(w, h, t):
    """medium/hard: the canary runs X with the bad flag on."""
    return h == w.canary and w.T_flag <= t < w.T_end


def _down_soon(w, host, t):
    """expert: down at any moment in [t, t + LOOKAHEAD] (its lines are written after arrival); else _is_down."""
    if not w.expert:
        return _is_down(w, host, t)
    return any(a <= t + LOOKAHEAD and t <= b for a, b in w.down.get(host, ()))


def _pick(rng, w, svc, t):
    h = HOSTS[svc][rng.randrange(2)]
    if _down_soon(w, h, t):
        h = other(svc, h)
    return h


def _notify_at(w, t):
    for a, b in w.down.get("notify-01", ()):
        if a <= t <= b:
            return b + 3 + (t % 40)
    return t


def _times(w, at):
    """true times of one checkout attempt, from its drawn durations."""
    a = at["a"]
    ae = a + at["d0"] + at["adur"]
    t = {"ae": ae}
    kind = at["kind"]
    aff = kind in AFF
    if aff and w.cs == "auth":
        t.update(fin=ae + at["d4"], urt=at["adur"], up="auth")
        return t
    cs = ae + at["d1"]
    t["cs"] = cs
    t["cl"] = cs + at["clocal"]
    if aff and w.cs == "cart" and w.mode in ("leak", "breakage"):
        ce = cs + at["cdur"]
        t.update(ce=ce, fin=ce + at["d4"], urt=ce - cs, up="cart")
        return t
    pe = cs + at["clocal"] + at["pdur"]
    t["pe"] = pe
    if kind == "ok":
        ns = _notify_at(w, pe + at["d2"])
        t["ne"] = ns + at["ndur"]
        ce = t["ne"] + at["d3"]
    else:
        ce = pe + at["d3"]
    t.update(ce=ce, fin=ce + at["d4"], urt=ce - cs, up="cart")
    return t


def _new_id(rng, seen, make):
    x = make()
    while x in seen:
        x = make()
    seen.add(x)
    return x


def _rid(rng, w):
    return _new_id(rng, w.seen, lambda: f"{rng.getrandbits(64):016x}")


def _attempt(rng, w, a, dec=False, force=False, late=False, spec=None):
    """spec (expert): "tr" transient single, "burst" partner burst, "safe" an attempt that must get 200."""
    at = {"rid": _rid(rng, w), "a": a, "late": late, "gw": HOSTS["gateway"][rng.randrange(2)],
          "ah": _pick(rng, w, "auth", a), "ch": _pick(rng, w, "cart", a), "ph": _pick(rng, w, "payments", a)}
    f = FIELD[w.cs]
    u = rng.random()
    if w.level == "easy":
        h = at[f]
        if force and not _bad_active(w, h, a) and _bad_active(w, other(w.cs, h), a):
            at[f] = h = other(w.cs, h)
        p = _p_easy(w, h, a)
    else:
        if force:
            at[f] = w.canary
        elif (dec or late or spec == "safe") and _fault_on(w, at[f], a):
            sib = other(w.cs, at[f])
            if not _down_soon(w, sib, a):
                at[f] = sib
        p = w.p if _fault_on(w, at[f], a) else 0.0
    if w.expert:  # AM3.1: cart host i and payments host i pair up with probability aff_p, all night
        o, so = ("ph", "payments") if f == "ch" else ("ch", "cart")
        i = HOSTS[w.cs].index(at[f])
        h2 = HOSTS[so][i] if rng.random() < w.aff_p else HOSTS[so][1 - i]
        at[o] = other(so, h2) if _down_soon(w, h2, a) else h2
    kind = "dec" if dec else ("ok" if late else ("aff" if force or u < p else "ok"))
    if spec:
        kind = "ok" if spec == "safe" else spec
    at["kind"] = kind
    h = at[f]
    leak_slow = rng.uniform(300, 2200) if kind != "aff" and _pool_full(w, h, a) else 0.0
    at["d0"] = rng.uniform(0, 2)
    at["tc"] = rng.random() < w.p_tc and not (kind in AFF and w.cs == "auth")
    at["adur"] = rng.uniform(150, 260) if at["tc"] else rng.uniform(6, 30)
    at["d1"] = rng.uniform(1, 2)
    at["clocal"] = rng.uniform(10, 40)
    at["psp"] = kind == "ok" and rng.random() < w.p_psp
    at["pdur"] = rng.uniform(900, 1800) if at["psp"] else rng.uniform(180, 450)
    at["d2"], at["ndur"], at["d3"], at["d4"] = rng.uniform(1, 3), rng.uniform(2, 6), rng.uniform(1, 3), rng.uniform(1, 6)
    at["smtp"] = kind == "ok" and rng.random() < w.p_smtp
    at["derr"] = rng.randrange(len(DECLINE_ERRS))
    at["noise_u"] = rng.random()
    if kind == "dec":
        at["pdur"] = rng.uniform(1200, 2000)
    if kind in AFF:
        if w.mode == "leak":
            if w.cs == "auth":
                new = {"adur": rng.uniform(1000.0, 1000.9)}
                lt = a + at["d0"] + new["adur"]
            elif w.cs == "cart":
                new = {"cdur": rng.uniform(2002.0, 2006.9)}
                lt = a + at["d0"] + at["adur"] + at["d1"] + new["cdur"]
            else:
                new = {"pdur": rng.uniform(2500.0, 2500.9), "d3": rng.uniform(4, 7)}
                lt = a + at["d0"] + at["adur"] + at["d1"] + at["clocal"] + new["pdur"]
            if any(r["host"] == h and a < r["shut"] and r["s1"] <= lt for r in w.restarts):
                at["kind"] = kind = "ok"  # F1: its timeout would print after the new process started
            else:
                at.update(new)
        elif w.mode == "breakage":
            if w.cs == "cart":
                at["cdur"] = at["clocal"]
        elif w.mode == "contract_cart":
            at["pdur"] = rng.uniform(3, 12)
    if leak_slow:  # waited for a pooled connection, stayed under the wait limit
        if w.cs == "auth":
            at["adur"] += min(leak_slow, max(0.0, 950 - at["adur"]))
        elif w.cs == "cart":
            at["clocal"] += min(leak_slow, max(0.0, 1950 - at["clocal"]))
        else:
            at["pdur"] += min(leak_slow, max(0.0, 2450 - at["pdur"]))
    # card processor outage: every attempt that reaches payments inside it fails
    if w.outage and kind == "ok" and not late and not spec:
        pstart = a + at["d0"] + at["adur"] + at["d1"] + at["clocal"]
        if w.outage["O_s"] <= pstart <= w.outage["O_e"]:
            at["kind"] = kind = "out"
            at["pdur"] = rng.uniform(15, 60)
            at["psp"] = at["smtp"] = False
    if kind in AFF:
        at["status"] = EASY_STATUS[(w.cs, w.mode)] if w.level == "easy" else (500 if w.cs in ("auth", "cart") and w.mode == "breakage" else 502)
    else:
        at["status"] = {"ok": 200, "dec": 402, "out": 502}[kind]
    at["t"] = _times(w, at)
    # constant noise on the service N, every call that reaches it
    reached = w.N == "auth" or (w.N == "cart" and at["t"]["up"] == "cart")
    at["noise"] = bool(w.N) and reached and at["noise_u"] < w.q
    return at


def _quick(rng, w, key, a, force=False):
    while True:
        n = len(key["atts"])
        at = _attempt(rng, w, a, dec=key["dec"] and n == 0, force=force and n > 0)
        key["atts"].append(at)
        if at["status"] < 500 or n + 1 == 3 or not rng.random() < w.r:
            return
        a = at["t"]["fin"] + rng.uniform(3000, 12000)


def _late(rng, w, key):
    if not rng.random() < w.f:
        return
    la = key["atts"][-1]["t"]["fin"] + rng.uniform(4, 25) * MIN
    if w.outage and w.outage["O_s"] - 2000 <= la <= w.outage["O_e"]:
        la = w.outage["O_e"] + rng.uniform(30_000, 300_000)
    if la > w.W1 - 60_000:  # would print after the window: the checkout stays failed
        return
    key["atts"].append(_attempt(rng, w, la, late=True))


def _traffic(rng, w):
    w.seen, idems, keys = set(), set(), []
    nsec = int((w.W1 - w.W0) // 1000) - 20
    out = w.outage
    for sec in range(nsec):
        lam = w.base * 0.12 * w.mults[sec // 60]
        for _ in range(poisson(rng, lam)):
            a = w.W0 + sec * 1000 + rng.random() * 1000
            idem = _new_id(rng, idems, lambda: "ck_" + _b36(rng.randrange(36 ** 14)))
            dec = rng.random() < w.decline and not (out and out["O_s"] - 5000 <= a <= out["O_e"])
            key = {"idem": idem, "ip": ip(rng), "ua": rng.randrange(len(UAS)), "dec": dec, "atts": []}
            if w.expert and rng.random() < w.int_share:  # AM3.5: an ordinary checkout from an integration client
                c = w.ints[rng.randrange(len(w.ints))]
                key.update(ip=rng.choice(c["ips"]), ua=(c["ua"], False), int=c["ua"])
            _quick(rng, w, key, a)
            if all(at["status"] >= 500 for at in key["atts"]):
                _late(rng, w, key)
            keys.append(key)
    w.keys = keys
    aff = [(k, at) for k in keys for at in k["atts"] if at["kind"] == "aff"]
    if not aff:
        raise Bad("no failures")
    key, first = min(aff, key=lambda x: x[1]["t"]["fin"])
    assert first is key["atts"][0]
    key["atts"] = key["atts"][:1]  # first affected attempt: its key must end failed
    while len(key["atts"]) < 3 and rng.random() < w.r:
        a = key["atts"][-1]["t"]["fin"] + rng.uniform(3000, 12000)
        key["atts"].append(_attempt(rng, w, a, force=True))
    w.forced = key
    if w.expert:
        _traffic_am2(rng, w, idems)


def _new_key(rng, idems, addr, ua):
    return {"idem": _new_id(rng, idems, lambda: "ck_" + _b36(rng.randrange(36 ** 14))), "ip": addr, "ua": ua,
            "dec": False, "atts": []}


def _traffic_am2(rng, w, idems):
    """AM2.1: transient singles, the partner client's ordinary checkouts and its burst."""
    f, out = FIELD[w.cs], w.outage
    n_fail = sum(1 for k in w.keys if any(at["kind"] == "aff" for at in k["atts"])
                 and not any(at["status"] == 200 for at in k["atts"]))

    def arrivals(rate_h, pad_burst=False):
        t = w.W0
        while True:
            t += rng.expovariate(rate_h / H)
            if t > w.W1 - 5 * MIN:
                return
            if out["O_s"] - 60_000 <= t <= out["O_e"] + 60_000:
                continue
            if pad_burst and w.B_s - 3 * MIN <= t <= w.B_e + 3 * MIN:
                continue
            yield t
    w.tr_keys = []
    for t in arrivals(2 * w.tr_u):
        at = _attempt(rng, w, t, spec="tr")
        if at[f] == w.canary and w.quiet[0] <= t <= w.quiet[1]:
            continue  # dropped, not moved: the sibling's rate stays as it is
        key = _new_key(rng, idems, ip(rng), rng.randrange(len(UAS)))
        key["atts"] = [at, _attempt(rng, w, at["t"]["fin"] + rng.uniform(3000, 12000), spec="safe")]
        w.tr_keys.append(key)
    pua = (w.partner_ua, False)
    w.partner_keys = []
    for t in arrivals(w.partner_rate, pad_burst=True):
        key = _new_key(rng, idems, rng.choice(w.partner_ips), pua)
        key["partner"] = True
        key["atts"] = [_attempt(rng, w, t, spec="safe")]
        w.partner_keys.append(key)
    lo = max(15, math.ceil(0.10 * n_fail))
    if lo > 40:
        raise Bad("AM2 burst size")
    w.burst_keys = []
    for a in sorted(rng.uniform(w.B_s, w.B_e) for _ in range(rng.randint(lo, 40))):
        key = _new_key(rng, idems, rng.choice(w.partner_ips), pua)
        key["partner"] = key["burst"] = True
        while True:
            at = _attempt(rng, w, a, spec="burst")
            key["atts"].append(at)
            if len(key["atts"]) == 3 or not rng.random() < w.r:
                break
            a = at["t"]["fin"] + rng.uniform(3000, 12000)
        w.burst_keys.append(key)
    w.keys += w.tr_keys + w.partner_keys + w.burst_keys


def _b36(n):
    s = []
    for _ in range(14):
        n, r = divmod(n, 36)
        s.append(B36[r])
    return "".join(s)


# ---------------------------------------------------------------- facts and MUSTs

def _clusters(atts5):
    """atts5 sorted by true finish -> list of lists, a gap >= 10 min splits."""
    out = []
    for x in atts5:
        if out and x[1]["t"]["fin"] - out[-1][-1][1]["t"]["fin"] < 10 * MIN:
            out[-1].append(x)
        else:
            out.append([x])
    return out


def _known(w, at):
    """hosts an agent can tie to this attempt from the logs alone (SPEC 1.3)."""
    t = at["t"]
    out = []
    if t["up"] == "auth" or at["tc"] or (at["noise"] and w.N == "auth"):
        out.append(at["ah"])
    if t["up"] == "cart":
        out.append(at["ch"])
    if "pe" in t:
        out.append(at["ph"])
    return out


def _version_at(w, host, t):
    """version printed by the latest startup of host at or before t (None: started before the window)."""
    v = None
    for r in w.restarts:
        if r["host"] == host and r["s1"] <= t:
            v = r["version"]
    return v


def _facts(w):
    """count the answer and every lure from the facts; raise Bad on any failed MUST."""
    mh, hard = w.level != "easy", w.level in ("hard", "expert")
    keys = w.keys
    atts5 = sorted(((k, at) for k in keys for at in k["atts"] if at["status"] >= 500 and at["kind"] in ("aff", "out")),
                   key=lambda x: x[1]["t"]["fin"])
    cl = _clusters(atts5)
    kinds = [{at["kind"] for _, at in c} for c in cl]
    if any(len(k) != 1 for k in kinds):
        raise Bad("G15 mixed cluster")
    want = [{"out"}, {"aff"}] if hard else [{"aff"}]
    if kinds != want:
        raise Bad(f"G15 clusters {len(cl)}")
    dep = cl[-1]
    w.dep_first, w.dep_last = dep[0][1]["t"]["fin"], dep[-1][1]["t"]["fin"]
    ok200 = {id(k) for k in keys if any(at["status"] == 200 for at in k["atts"])}
    dep_keys = list({id(k): k for k, _ in dep}.values())
    failed = [k for k in dep_keys if id(k) not in ok200]
    w.failed = failed
    w.n_failed = len(failed)
    fid = {id(k) for k in failed}
    t0k, t0at = min(((k, at) for k, at in dep if id(k) in fid), key=lambda x: x[1]["t"]["fin"])
    w.T0, w.t0_key, w.t0_at = t0at["t"]["fin"], t0k, t0at
    if t0k is not w.forced:
        raise Bad("T0 key not the forced one")
    w.rids_5xx = len(dep)
    w.keys_any = len(dep_keys)
    w.late_succ = sum(1 for k in dep_keys if k["atts"][-1]["late"])
    w.no_late = w.n_failed + w.late_succ
    w.declined = sum(1 for k in keys if k["dec"])
    lo, hi = (120, 800) if w.level == "easy" else (30, 400)
    if not lo <= w.n_failed <= hi:
        raise Bad(f"G3 failed={w.n_failed}")
    lim = w.fh_end - (2.25 * H if w.end == "rollback_redeploy" else 1.25 * H)
    if w.T0 > lim:
        raise Bad("T0 late")
    L = w.T_end - w.T0
    if not ((20 if w.level == "easy" else 30) * MIN <= L <= (45 if w.level == "easy" else 60) * MIN):
        raise Bad("incident length")
    if w.dep_last > w.T_end + 60_000:
        raise Bad("failures after T_end")
    # retries / late
    if w.late_succ < 0.10 * w.n_failed:
        raise Bad("late successes")
    for v in (w.rids_5xx, w.keys_any, w.no_late, w.n_failed + w.declined):
        if v < 1.1 * w.n_failed:
            raise Bad("count lure")
    # G4 readings
    aff = [at for _, at in dep]
    readings = [min(at["t"]["fin"] for at in aff), min(at["a"] for at in aff)]
    if w.level == "easy":
        lt = {"auth": "ae", "cart": "ce", "payments": "pe"}[w.cs]
        readings.append(min(at["t"][lt] for at in aff))
        if w.T0 - w.T_d > 180_000:
            raise Bad("easy slow")
    else:
        readings.append(w.T_flag)
        if not 0 <= w.T0 - w.T_flag <= 60_000:
            raise Bad("T0 - T_flag")
    if any(mdist(x, w.T0) > 1 for x in readings):
        raise Bad("G4")
    # wrong clock lure
    w.L3 = min(_printed(w, at["gw"], at["t"]["fin"]) for k, at in dep if id(k) in fid)
    if hard and mdist(w.L3, w.T0) < 3:
        raise Bad("wrong clock lure")
    # outage
    w.out_failed = []
    if hard:
        oc = cl[0]
        okeys = list({id(k): k for k, _ in oc}.values())
        w.out_failed = [k for k in okeys if id(k) not in ok200]
        w.out_first, w.out_last = oc[0][1]["t"]["fin"], oc[-1][1]["t"]["fin"]
        if len(w.out_failed) < 15 or len(w.out_failed) < 0.10 * w.n_failed:
            raise Bad("outage count")
        per = {}
        for _, at in oc:
            for h in (at["ch"], at["ph"]):
                per[h] = per.get(h, 0) + 1
        if any(per.get(h, 0) < 3 for h in HOSTS["cart"] + HOSTS["payments"]):
            raise Bad("outage hosts")
        if w.T0 - w.out_last < 60 * MIN:
            raise Bad("outage near T0")
        dep_ids = {id(k) for k in dep_keys}
        if any(id(k) in dep_ids for k in okeys):
            raise Bad("key in both clusters")
    # prompt (9.1, G16)
    m = mod(w.T0) + w.jitter
    w.prompt_min = ((m + 15) // 30 * 30) % 1440
    pd = abs(w.prompt_min - mod(w.T0)) % 1440
    if min(pd, 1440 - pd) > 25:
        raise Bad("G16 prompt")
    if hard:
        for _, at in cl[0]:
            dd = abs(w.prompt_min - mod(at["t"]["fin"])) % 1440
            if min(dd, 1440 - dd) < 35:
                raise Bad("G16 outage near prompt")
    # host asymmetry G13 (and the solver's own rule) over every cluster
    w.asym, w.clusters = {}, []
    for c in cl:
        lo_t, hi_t = c[0][1]["t"]["fin"], c[-1][1]["t"]["fin"]
        n5, routed, n5f = {}, {}, {}
        for k in keys:
            cand = id(k) not in ok200 and not k.get("partner")  # AM2 reference chain step 3
            for at in k["atts"]:
                if lo_t <= at["t"]["fin"] <= hi_t:
                    for h in _known(w, at):
                        routed[h] = routed.get(h, 0) + 1
                        if at["status"] >= 500 and at["kind"] not in ("tr", "burst"):
                            n5[h] = n5.get(h, 0) + 1
                        if at["status"] >= 500 and cand:
                            n5f[h] = n5f.get(h, 0) + 1
        tot = len(c)
        qual = [h for s_ in ("auth", "cart", "payments") for h in HOSTS[s_]
                if n5.get(h, 0) >= 25 and n5.get(other(s_, h), 0) == 0]
        qual2 = [h for s_ in ("auth", "cart", "payments") for h in HOSTS[s_]
                 if n5.get(h, 0) >= 10 and n5.get(h, 0) >= tot / 2 and n5.get(other(s_, h), 0) == 0]
        kind = "outage" if c[0][1]["kind"] == "out" else "deploy"
        if kind == "deploy":
            w.asym = {h: {"routed": routed.get(h, 0), "5xx": n5.get(h, 0)}
                      for s_ in ("auth", "cart", "payments") for h in HOSTS[s_]}
        if mh:
            exp_q = [w.canary] if kind == "deploy" else []
            if qual != exp_q or qual2 != exp_q:
                raise Bad(f"G13 qualify {kind}")
            if w.expert and [h for s_ in ("auth", "cart", "payments") for h in HOSTS[s_]
                             if n5f.get(h, 0) >= 25 and n5f.get(other(s_, h), 0) == 0] != exp_q:
                raise Bad(f"AM2 qualify {kind}")
            for s_ in ("auth", "cart", "payments"):
                for h in HOSTS[s_]:
                    if h != w.canary and n5.get(h, 0) >= 10 and n5.get(other(s_, h), 0) < 3:
                        raise Bad("G13 other host")
            if kind == "deploy" and w.cs in ("cart", "payments"):
                rc = routed.get(w.canary, 0)
                if rc < 100 or n5.get(w.canary, 0) / rc < 0.15:
                    raise Bad("G13 canary rate")
        ck = list({id(k): k for k, _ in c}.values())
        w.clusters.append({"kind": kind, "first": ts(lo_t), "last": ts(hi_t), "attempts_5xx": tot,
                           "keys_any_5xx": len(ck), "failed_keys": sum(1 for k in ck if id(k) not in ok200)})
    if not mh:  # B5 control: the latest startup before T0 is the culprit on X
        last = max((r for r in w.restarts if r["s1"] < w.T0), key=lambda r: r["s1"])
        if last["svc"] != w.cs or last["version"] != w.v_bad:
            raise Bad("B5 easy")
        return
    # clean before: canary served >= 500 checkouts between T_X and T_flag, none failed
    f = FIELD[w.cs]
    served = 0
    for k in keys:
        for at in k["atts"]:
            if w.T_X <= at["a"] < w.T_flag and at[f] == w.canary:
                if at["status"] >= 500 and at["kind"] == "aff":
                    raise Bad("affected before T_flag")
                if w.cs != "payments" or "pe" in at["t"]:
                    if w.cs != "cart" or at["t"]["up"] == "cart":
                        served += 1
    if served < 500:
        raise Bad(f"clean before {served}")
    # failure share
    base = [k for k in keys if w.T0 <= k["atts"][0]["a"] <= w.T_end]
    w.share_actual = sum(1 for k in base if id(k) in fid) / max(1, len(base))
    if not 0.05 <= w.share_actual <= 0.15:
        raise Bad(f"share {w.share_actual:.3f}")
    # order MUSTs (G17) and B5 / B7
    T_r, T_dec = w.sib["s1"], w.decoy["Ti"]
    dec_last = max(r["s1"] for r in w.decoy["rs"].values())
    if not (w.T_X < T_r < T_dec <= w.T_flag - 2 * MIN and dec_last <= w.T_flag - 60_000):
        raise Bad("G17 order")
    before = [r for r in w.restarts if r["s1"] < w.T0]
    last = max(before, key=lambda r: r["s1"])
    if last["svc"] != w.nb or last["version"] == w.v_bad:
        raise Bad("G17 latest startup")
    cs_last = max((r for r in before if r["svc"] == w.cs), key=lambda r: r["s1"])
    if cs_last["host"] != w.sibling or cs_last["version"] != w.v_old:
        raise Bad("G17 culprit latest")
    can_last = max((r for r in before if r["host"] == w.canary), key=lambda r: r["s1"])
    if can_last["version"] != w.v_bad or can_last["s1"] != w.T_X:
        raise Bad("G17 canary latest")
    # AM1: at T0 at least two non culprit two host services show mixed versions
    mixed = [s_ for s_ in ("auth", "cart", "payments", "search") if s_ != w.cs
             and _version_at(w, HOSTS[s_][0], w.T0) != _version_at(w, HOSTS[s_][1], w.T0)]
    if len(mixed) < 2:
        raise Bad("AM1")
    for oc in w.other_canaries:
        if any(abs(oc["time"] - x) < 60 * MIN for x in (w.T_flag, T_dec)):
            raise Bad("AM1 timing")
    # G18 noise rates
    n = {}
    for k in keys:
        for at in k["atts"]:
            if w.N == "auth" or at["t"]["up"] == "cart":
                t = at["a"]
                per = "before" if t < w.T0 else ("during" if t <= w.T_end else "after")
                cls = "5xx" if at["status"] >= 500 else "ok"
                for sub in (per, cls):
                    c_ = n.setdefault(sub, [0, 0])
                    c_[0] += at["noise"]
                    c_[1] += 1
    for sub, (nx, kx) in n.items():
        if kx and abs(nx / kx - w.q) > 4 * math.sqrt(w.q * (1 - w.q) / kx) + 0.01:
            raise Bad(f"G18a {sub}")
    w.noise_n = n
    err_idem = {s_: 0 for s_ in JSON_SVCS}
    for k in keys:
        for at in k["atts"]:
            for s_ in _error_services(w, at):
                err_idem[s_] += 1
    top = sorted(err_idem.values(), reverse=True)
    if err_idem[w.N] != top[0] or top[0] < (1.5 if w.expert else 2.5) * top[1]:  # AM3: 1.5 on expert
        raise Bad(f"G18b {top[0] / max(1, top[1]):.2f}")
    # B6a (contract nights): most error lines on the deploy cluster rids is not the culprit
    if w.mode.startswith("contract"):
        cnt = {s_: 0 for s_ in JSON_SVCS}
        for _, at in dep:
            for s_ in _error_services(w, at):
                cnt[s_] += 1
        if max(cnt, key=lambda s_: (cnt[s_], -JSON_SVCS.index(s_))) == w.cs:
            raise Bad("B6a")
    # G19 rotation (contract_cart)
    if w.rotation["lure"]:
        good = 0
        for k in keys:
            for at in k["atts"]:
                if w.rotation["t"] <= at["a"] <= w.T_end and at["ch"] != w.canary:
                    if at["status"] >= 500 and at["kind"] not in ("tr", "burst"):
                        raise Bad("G19 non canary failed")
                    good += at["status"] == 200
        if good < 200:
            raise Bad("G19 count")
    if w.expert:
        _facts_am2(w, ok200)
        _facts_am3(w, ok200)


CODE_SVCS = {"contract_cart": ["payments", "cart"], "contract_payments": ["cart"]}
# true time field of the code line (naive start) and of the bad host's own line on an incident attempt
CODE_T = {"contract_cart": "pe", "contract_payments": "ce"}
BAD_T = {"auth": "ae", "cart": "ce", "payments": "pe"}


def _facts_am2(w, ok200):
    """AM2 MUSTs (a) to (g) and the two new lures."""
    if any(not any(at["status"] == 200 for at in k["atts"]) for k in w.tr_keys):
        raise Bad("AM2 transient without 200")
    if any(at["status"] == 200 for k in w.burst_keys for at in k["atts"]):
        raise Bad("AM2 burst got 200")
    if any(k["atts"][0]["status"] != 200 for k in w.partner_keys):
        raise Bad("AM2 partner ordinary failed")
    batts = [at for k in w.burst_keys for at in k["atts"]]
    w.code_svcs = CODE_SVCS.get(w.mode, [w.cs])
    per = {}
    for at in batts:
        for s_ in set(w.code_svcs + [w.cs]):
            per[at[FIELD[s_]]] = per.get(at[FIELD[s_]], 0) + 1
    w.burst_hosts = dict(sorted(per.items()))
    if any(per.get(h, 0) < 3 for s_ in set(w.code_svcs + [w.cs]) for h in HOSTS[s_]):
        raise Bad("AM2 burst hosts")
    w.b_first = min(at["t"]["fin"] for at in batts)
    w.b_last = max(at["t"]["fin"] for at in batts)
    if not (w.b_first < w.T0 < w.b_last and mdist(w.b_first, w.T0) >= 3 and w.T0 - w.b_first <= 11 * MIN):
        raise Bad("AM2 burst timing")
    w.b_bad = sum(1 for at in batts if _fault_on(w, at[FIELD[w.cs]], at["a"]))
    naive = [k for k in w.keys if id(k) not in ok200 and any(at["kind"] in AFF for at in k["atts"])]
    w.n_naive = len(naive)
    if w.n_naive != w.n_failed + len(w.burst_keys) or len(w.burst_keys) < max(8, 0.08 * w.n_failed):
        raise Bad("AM2 naive count")
    lt = CODE_T.get(w.mode, BAD_T[w.cs])
    w.naive_start = min(at["t"][lt] for k in naive for at in k["atts"] if at["kind"] in AFF)
    if mdist(w.naive_start, w.T0) < 3 or w.naive_start > w.T0:
        raise Bad("AM2 naive start")
    f = FIELD[w.cs]
    w.tr_per_host = {}
    for k in w.tr_keys:
        at = k["atts"][0]
        if at[f] == w.canary and w.T0 - 15 * MIN <= at["a"] <= w.T_end:
            raise Bad("AM2 quiet")
        for s_ in set(w.code_svcs + [w.cs]):
            w.tr_per_host[at[FIELD[s_]]] = w.tr_per_host.get(at[FIELD[s_]], 0) + 1
    w.L_rep = None
    if w.o_b:
        w.L_rep = min(at["t"][BAD_T[w.cs]] for k in w.failed for at in k["atts"] if at["kind"] == "aff") + w.o_b
        if mdist(w.L_rep, w.T0) < 2:
            raise Bad("AM2 reporter clock")


def _facts_am3(w, ok200):
    """AM3.2 cross table over the reference chain's deploy cluster span, and its MUSTs."""
    f_c, f_d = FIELD[w.cs], FIELD[w.nb]
    cand = sorted((at for k in w.keys if id(k) not in ok200 and not k.get("partner") for at in k["atts"]
                   if at["status"] >= 500), key=lambda at: at["t"]["fin"])
    dep = [cand[0]]
    for at in cand[1:]:
        dep = dep + [at] if at["t"]["fin"] - dep[-1]["t"]["fin"] < 10 * MIN else [at]
    if any(at["kind"] != "aff" for at in dep):
        raise Bad("AM3 deploy cluster")
    lo, hi = dep[0]["t"]["fin"], dep[-1]["t"]["fin"]
    cells = {(d, c): [0, 0] for d in HOSTS[w.nb] for c in HOSTS[w.cs]}
    for k in w.keys:
        cnd = id(k) not in ok200 and not k.get("partner")
        for at in k["atts"]:
            if lo <= at["t"]["fin"] <= hi and "pe" in at["t"]:
                c = cells[(at[f_d], at[f_c])]
                if at["status"] >= 500 and cnd:
                    c[0] += 1
                elif at["status"] == 200:
                    c[1] += 1
    new = w.decoy["host"] = next(iter(w.decoy["rs"]))
    old = w.decoy["old_host"] = other(w.nb, new)
    bad, good = w.canary, w.sibling
    w.cross = {"lo": lo, "hi": hi, "cells": cells}
    tot = sum(v[0] for v in cells.values())
    w.cross_share = cells[(new, bad)][0] / max(1, tot)
    if cells[(old, bad)][0] < 12:
        raise Bad("AM3 old decoy x bad failed")
    if cells[(new, good)][1] < 40:
        raise Bad("AM3 new decoy x good ok")
    if cells[(new, good)][0] or cells[(old, good)][0]:
        raise Bad("AM3 failure off the bad host")
    if w.cross_share < 0.70:
        raise Bad("AM3 decoy share")


def _error_services(w, at):
    """services that write an error level line for this checkout attempt."""
    out = []
    if at["noise"]:
        out.append(w.N)
    k = at["kind"]
    if k == "out":
        out += ["payments", "cart"]
    elif k in AFF:
        if w.mode in ("leak", "breakage"):
            out.append(w.cs)
            if w.cs == "payments":
                out.append("cart")
        elif w.mode == "contract_cart":
            out.append("payments")
        else:
            out.append("cart")
    return out


def _printed(w, host, t):
    return t + w.skew.get(host, 0)


# ---------------------------------------------------------------- diary

class Diary:
    def __init__(self, rng, w):
        self.rng, self.w = rng, w
        self.seq = 0
        self.gw = {h: [] for h in HOSTS["gateway"]}   # [t, seq, ip, req, status, bytes, ref, ua, rid, rt, urt, up, idem]
        self.js = {h: [] for h in JSON_HOSTS}          # [t, seq, level, logger, msg, extras]
        self.inn_cands = []
        self.client = None  # AM2.1c: `client` of the checkout being written (expert only)

    def j(self, host, t, level, logger, msg, extras=None):
        self.seq += 1
        f = [t, self.seq, level, logger, msg, extras]
        self.js[host].append(f)
        return f

    def req(self, host, t, level, logger, msg, rid, idem, op, status, dur, peer=None, code=None, err=None):
        ex = {"rid": rid}
        if idem:
            ex["idem"] = idem
            if code and self.client:
                ex["client"] = self.client
        ex.update(op=op, status=status, dur_ms=round(dur, 1))
        if peer:
            ex["peer"] = peer
        if code:
            ex["err"] = err
            ex["error_code"] = code
        return self.j(host, t, level, logger, msg, ex)

    def code_req(self, host, t, code, rid, idem, op, status, dur, peer=None, err=None):
        lv, lg, msg, e = CODES[code]
        return self.req(host, t, lv, lg, msg, rid, idem, op, status, dur, peer, code, err or e)

    def g(self, host, t_fin, a, ipaddr, method, path, status, ua_i, rid, urt, up, idem=None):
        self.seq += 1
        ua, web = UAS[ua_i] if isinstance(ua_i, int) else ua_i
        nbytes = BYTES.get(status) or (self.rng.randint(480, 540) if path.endswith("checkout")
                                       else self.rng.randint(200, 9000))
        ref = ("https://shop.example.in/cart" if path.endswith("checkout") else "https://shop.example.in/") if web else "-"
        self.gw[host].append([t_fin, self.seq, ipaddr, f"{method} {path}", status, nbytes, ref, ua, rid,
                              (t_fin - a) / 1000, "-" if urt is None else f"{urt / 1000:.3f}",
                              "-" if up is None else f"{ADDR[up]}:8080", idem])

    def route(self, svc, t):
        return _pick(self.rng, self.w, svc, t)

    def inn_window(self, host, t):
        dc = self.w.decoy
        if dc is None or host not in dc["rs"]:
            return False
        return dc["rs"][host]["s3"] <= t <= dc["Ti"] + dc["span"]

    # ---- checkouts from the story
    def checkouts(self):
        for key in self.w.keys:
            if self.w.expert:
                if key.get("partner") or key.get("int"):
                    self.client = "api"  # AM3.5: one coarse channel for every integration, the partner included
                else:
                    ua, web = UAS[key["ua"]]
                    self.client = "web" if web else ("ios" if "iOS" in ua else "android")
            for at in key["atts"]:
                self.checkout_attempt(key, at)
        self.client = None

    def checkout_attempt(self, key, at):
        w = self.w
        rid, idem, kind, t = at["rid"], key["idem"], at["kind"], at["t"]
        ah, ch, ph = at["ah"], at["ch"], at["ph"]
        up = ah if t["up"] == "auth" else ch
        self.g(at["gw"], t["fin"], at["a"], key["ip"], "POST", "/api/v1/checkout", at["status"], key["ua"], rid,
               t["urt"], up, idem)
        adur = at["adur"]
        aff = kind in AFF
        if at["noise"] and w.N == "auth":
            self.code_req(ah, t["ae"], "TOKEN_CACHE_ERROR", rid, idem, "POST /v1/verify", 200, adur)
        if aff and w.cs == "auth":
            code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "TOKEN_VERIFY_FAILED"
            self.culprit_line(ah, t["ae"], code, rid, idem, "POST /v1/verify", at["status"], adur)
            return
        if at["tc"]:
            self.code_req(ah, t["ae"], "TOKEN_CACHE_TIMEOUT", rid, idem, "POST /v1/verify", 200, adur)
        if at["noise"] and w.N == "cart":
            self.code_req(ch, t["cl"], "PRICE_CACHE_ERROR", rid, idem, "POST /v1/checkout", 200, at["clocal"])
        if aff and w.cs == "cart" and w.mode in ("leak", "breakage"):
            code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "CART_DECODE_FAILED"
            self.culprit_line(ch, t["ce"], code, rid, idem, "POST /v1/checkout", at["status"], t["ce"] - t["cs"])
            return
        cdur = t["ce"] - t["cs"]
        pdur = at["pdur"]
        op_c, op_p = "POST /v1/checkout", "POST /charge"
        if kind == "out":
            self.code_req(ph, t["pe"], "PSP_UNAVAILABLE", rid, idem, op_p, 502, pdur, peer="psp.example.net:443")
            self.code_req(ch, t["ce"], "UPSTREAM_ERROR", rid, idem, op_c, 502, cdur, peer=f"{ph}:8080")
            return
        if aff:
            if w.mode == "contract_cart":
                self.code_req(ph, t["pe"], "CHARGE_TOKEN_REJECTED", rid, idem, op_p, 401, pdur)
                self.code_req(ch, t["ce"], "CHARGE_REJECTED", rid, idem, op_c, 502, cdur, peer=f"{ph}:8080")
            elif w.mode == "contract_payments":
                self.req(ph, t["pe"], "info", "http", "charge captured", rid, idem, op_p, 200, pdur)
                self.code_req(ch, t["ce"], "ORDER_RESULT_INVALID", rid, idem, op_c, 502, cdur)
            else:  # payments is the culprit, cart is the caller
                code = "DB_POOL_TIMEOUT" if w.mode == "leak" else "PSP_AUTH_FAILED"
                self.culprit_line(ph, t["pe"], code, rid, idem, op_p, 503 if w.mode == "leak" else 502, pdur)
                ccode = "UPSTREAM_TIMEOUT" if w.mode == "leak" else "UPSTREAM_ERROR"
                self.code_req(ch, t["ce"], ccode, rid, idem, op_c, at["status"], cdur, peer=f"{ph}:8080")
            return
        if kind == "dec":
            self.code_req(ph, t["pe"], "CARD_DECLINED", rid, idem, op_p, 402, pdur, err=DECLINE_ERRS[at["derr"]])
            return
        if at["psp"]:
            self.code_req(ph, t["pe"], "PSP_SLOW", rid, idem, op_p, 200, pdur,
                          err=f"processor replied after {int(pdur)}ms")
        else:
            f = self.req(ph, t["pe"], "info", "http", "charge captured", rid, idem, op_p, 200, pdur)
            if self.inn_window(ph, t["pe"]):
                self.inn_cands.append(("mut", f, self.client))
        self.req("notify-01", t["ne"], "info", "http", "receipt queued", rid, idem, "POST /v1/receipts", 202, at["ndur"])
        if at["smtp"]:
            d = self.rng.uniform(10000.0, 10010.0)
            self.code_req("notify-01", t["ne"] + d, "SMTP_SLOW", rid, idem, "SMTP DATA", 451, d, peer="smtp-relay-01:587")

    def culprit_line(self, host, t, code, rid, idem, op, status, dur):
        svc = SVC_OF[host]
        if code == "DB_POOL_TIMEOUT":
            lim = {"auth": 1000, "cart": 2000}.get(svc)
            err = (f"waited {lim}ms for a db connection (max={POOL[svc]})" if lim
                   else f"caller deadline reached while waiting for a db connection (max={POOL[svc]})")
            self.req(host, t, "error", "db.pool", "could not get a db connection", rid, idem, op, status, dur,
                     code=code, err=err)
        else:
            self.code_req(host, t, code, rid, idem, op, status, dur)

    # ---- everything else at the gateway
    def other_requests(self, p_slow):
        w, rng = self.w, self.rng
        nsec = int((w.W1 - w.W0) // 1000) - 20
        p_q = w.rate["qto"] / (w.base * 3600 * 0.85 * 0.40)
        p_lrl = w.rate["lrl"] / (w.base * 3600 * 0.85 * 0.06)
        p_stale = w.rate["stale"] / (w.base * 3600 * 0.85 * 0.18)
        cum = [(0.40, "search"), (0.64, "product"), (0.76, "cart_get"), (0.82, "cart_post"), (0.88, "login")]
        self.search_ok = []
        for sec in range(nsec):
            lam = w.base * 0.88 * w.mults[sec // 60]
            for _ in range(poisson(rng, lam)):
                a = w.W0 + sec * 1000 + rng.random() * 1000
                u = rng.random() * 0.88
                cat = next(c for lim, c in cum if u < lim)
                rid = _rid(rng, w)
                cip, ua = ip(rng), rng.randrange(len(UAS))
                gh = HOSTS["gateway"][rng.randrange(2)]
                st = a + rng.uniform(0, 2)
                if cat in ("search", "product"):
                    sh = self.route("search", a)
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
                        self.code_req(sh, se, code, rid, None, op, status, dur)
                    else:
                        self.req(sh, se, "info", "http", "search served" if cat == "search" else "product served",
                                 rid, None, op, 200, dur)
                    self.g(gh, se + rng.uniform(1, 6), a, cip, "GET", path, status, ua, rid, dur, sh)
                elif cat in ("cart_get", "cart_post"):
                    ah = self.route("auth", a)
                    ch = self.route("cart", a)
                    tc = rng.random() < w.p_tc
                    adur = rng.uniform(150, 260) if tc else rng.uniform(6, 30)
                    ae = st + adur
                    cs = ae + rng.uniform(1, 2)
                    cdur = rng.uniform(5, 30)
                    ce = cs + cdur
                    op = "GET /v1/cart" if cat == "cart_get" else "POST /v1/cart/items"
                    nz = rng.random() < w.q
                    if nz and w.N == "auth":
                        self.code_req(ah, ae, "TOKEN_CACHE_ERROR", rid, None, "POST /v1/verify", 200, adur)
                    if tc:
                        self.code_req(ah, ae, "TOKEN_CACHE_TIMEOUT", rid, None, "POST /v1/verify", 200, adur)
                    if nz and w.N == "cart":
                        self.code_req(ch, ce, "PRICE_CACHE_ERROR", rid, None, op, 200, cdur)
                    if rng.random() < p_stale:
                        self.code_req(ch, ce, "CART_ITEM_STALE", rid, None, op, 200, cdur)
                    elif not nz and self.inn_window(ch, ce):
                        self.inn_cands.append(("new", ch, ce, rid, None, op, 200, cdur))
                    self.g(gh, ce + rng.uniform(1, 6), a, cip, "GET" if cat == "cart_get" else "POST",
                           "/api/v1/cart" if cat == "cart_get" else "/api/v1/cart/items", 200, ua, rid, cdur, ch)
                else:  # login
                    ah = self.route("auth", a)
                    u2 = rng.random()
                    if u2 < p_lrl:
                        dur, status = rng.uniform(1, 3), 429
                    elif u2 < p_lrl + 0.04:
                        dur, status = rng.uniform(30, 80), 401
                    else:
                        dur, status = rng.uniform(40, 120), 200
                    ae = st + dur
                    if status == 429:
                        self.code_req(ah, ae, "LOGIN_RATE_LIMITED", rid, None, "POST /v1/login", 429, dur)
                    self.g(gh, ae + rng.uniform(1, 6), a, cip, "POST", "/api/v1/login", status, ua, rid, dur, ah)
        t = w.W0
        lam = w.rate["bots"] / H
        while True:  # bots
            t += rng.expovariate(lam)
            if t > w.W1 - 20_000:
                break
            rid = _rid(rng, w)
            self.seq += 1
            self.gw[rng.choice(HOSTS["gateway"])].append(
                [t, self.seq, ip(rng), f"GET {rng.choice(BOT_PATHS)}", 404, 153, "-", rng.choice(BOT_UAS), rid,
                 0.0, "-", "-", None])

    # ---- processes, restarts, flags, heartbeats, background noise
    def processes(self):
        w, rng = self.w, self.rng
        self.procs = {}
        for h in JSON_HOSTS:
            pid = rng.randint(1000, 60000)
            v0 = w.v_old if SVC_OF[h] == w.cs else None
            segs = [(-math.inf, pid, w.W0 - rng.uniform(2, 40) * 24 * H, None, v0)]
            for r in (r for r in w.restarts if r["host"] == h):
                pid += rng.randint(200, 900)
                segs.append((r["s1"], pid, r["s1"], r, r["version"]))
            self.procs[h] = segs
        self.pkeys = {h: [s[0] for s in segs] for h, segs in self.procs.items()}

    def proc(self, h, t):
        return self.procs[h][bisect.bisect_right(self.pkeys[h], t) - 1]

    def knows(self, svc, version, name):
        w = self.w
        if w.client == "generic":
            return w.expert or name in FLAGS[svc]
        if name == UNRELEASED[svc]:
            return False
        return not (svc == w.cs and name == w.bad_flag and version == w.v_old)

    def flag_state(self, svc, t):
        w = self.w
        if w.expert:
            svc = "all"
        st, rev = {n: 0 for n in (GENERIC_FLAGS if w.expert else FLAGS[svc])}, w.rev0[svc]
        for ev in w.fevents:
            if ev["svc"] == svc and ev["t"] <= t:
                rev = ev["rev"]
                if ev["name"] in st:
                    st[ev["name"]] = ev["pct"]
        return st, rev

    def restarts_and_flags(self):
        w, rng = self.w, self.rng
        for r in w.restarts:
            h, s = r["host"], r["svc"]
            if r["kind"] == "drain":
                self.j(h, r["shut"], "info", "main", f"received SIGTERM, draining {r['inflight']} inflight requests")
            self.j(h, r["s1"], "info", "main", f"starting {s}", {"version": r["version"], "commit": w.commits[r["version"]]})
            self.j(h, r["s2"], "info", "db.pool", f"db pool ready, max={POOL[s]} min_idle=2")
            self.j(h, r["s3"], "info", "http", "listening on :8080")
            st, rev = self.flag_state(s, r["s3"])
            t = r["s3"]
            if w.expert:  # AM3.3: one snapshot line, every flag of the shop
                snap = ", ".join(f"{n} pct={st[n]}" for n in sorted(st))
                self.j(h, t + rng.uniform(5, 50), "info", "config", f"config snapshot loaded (rev {rev}): {snap}")
                continue
            for name in sorted(FLAGS[s]):
                if self.knows(s, r["version"], name):
                    t += rng.uniform(5, 50)
                    self.j(h, t, "info", "config", f"flag {name} loaded pct={st[name]} (rev {rev})")
        for ev in w.fevents:
            for h, t in sorted(ev["times"].items()):
                if _is_down(w, h, t):
                    continue
                if w.expert:
                    msg = f"config snapshot applied (rev {ev['rev']}): {ev['name']} pct={ev['pct']}"
                elif self.knows(ev["svc"], self.proc(h, t)[4], ev["name"]):
                    msg = f"flag {ev['name']} set pct={ev['pct']} (rev {ev['rev']})"
                else:
                    msg = f"flag {ev['name']} ignored: unknown flag (rev {ev['rev']})"
                self.j(h, t, "info", "config", msg)
        if w.rotation:
            ro = w.rotation
            until = ts(ro["t"] + 24 * H)
            for h, t in sorted(ro["times"].items()):
                self.j(h, t, "info", "token",
                       f"signing key rotated: kid {ro['kid_new']} active, kid {ro['kid_old']} accepted until {until}")

    def heartbeats(self):
        w, rng = self.w, self.rng
        for h in JSON_HOSTS:
            s = SVC_OF[h]
            M = POOL[s]
            t = w.W0 + rng.uniform(0, 60_000)
            while t <= w.W1:
                if not _is_down(w, h, t):
                    seg = self.proc(h, t)
                    act, infl = rng.randint(1, 6), rng.randint(0, 4)
                    if w.level == "easy" and s == w.cs and w.mode == "leak" and seg[4] == w.v_bad and t < w.endt[h]:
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
        quiet = [(rt["r"], rt["warns"]) for rt in w.routine]
        if w.outage:
            quiet.append((w.outage["rs"][sorted(w.outage["rs"])[0]], w.outage["warns"]))
        for r, nw in quiet:  # quiet restarts: 0 to 2 warns
            for _ in range(nw):
                code = "CACHE_MISS_HIGH" if r["svc"] == "search" else "WARMUP_SLOW"
                t = r["s3"] + rng.uniform(20_000, 240_000)
                if not _is_down(w, r["host"], t):
                    self.bg_code(r["host"], t, code)
        dc = w.decoy
        if dc is None:
            return
        s = dc["service"]
        cands = self.inn_cands
        n_req = min((dc["n"] - dc["ne"]) // 2, len(cands))
        for c in [cands[i] for i in sorted(rng.sample(range(len(cands)), n_req))]:
            code = INNOCENT_REQ[s]
            lv, lg, msg, err = self.inn_text(code)
            if c[0] == "mut":
                f = c[1]
                if c[2] and "idem" in f[5]:  # AM2.1c: the line now carries a code, so it carries `client`
                    f[5] = {k_: v_ for kv in f[5].items() for k_, v_ in
                            ((kv,) if kv[0] != "idem" else (kv, ("client", c[2])))}
                f[2], f[3], f[4] = lv, lg, msg
                f[5]["err"], f[5]["error_code"] = err, code
            else:
                _, h, t, rid, idem, op, st, dur = c
                self.req(h, t, lv, lg, msg, rid, idem, op, st, dur, code=code, err=err)
        hosts = sorted(dc["rs"])
        lo, hi = min(r["s3"] for r in dc["rs"].values()), dc["Ti"] + dc["span"]
        for i in range(dc["n"] - n_req):
            for _ in range(100):
                t = rng.uniform(lo, hi)
                h = rng.choice(hosts)
                if dc["rs"][h]["s3"] <= t and not _is_down(w, h, t):
                    break
            code = INNOCENT_ERR[s] if i < dc["ne"] else "WARMUP_SLOW"
            self.bg_code(h, t, code)

    def inn_text(self, code):
        lv, lg, msg, err = CODES[code]
        if code == "CACHE_MISS_HIGH":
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
    exp = {s: 0 for s in ("auth", "cart", "payments", "notify")}
    for k in w.keys:
        for at in k["atts"]:
            for s in _error_services(w, at):
                if s in exp:
                    exp[s] += 1
            exp["payments"] += at["kind"] == "dec" or at["psp"]
            exp["notify"] += at["smtp"]
            exp["auth"] += at["tc"]
            if at["kind"] in AFF and w.mode == "contract_cart":
                exp["cart"] += 1
    cart_calls = sum(w.base * 0.18 * m * 60 for m in w.mults)
    exp["auth"] += w.rate["lrl"] * hrs + w.rate["tc"] * hrs * 0.6
    exp["cart"] += w.rate["stale"] * hrs
    if w.N:
        exp[w.N] += w.q * cart_calls
    if w.decoy:
        exp[w.decoy["service"]] += w.decoy["n"]
    need = 1.6 * max(exp.values()) - (w.rate["qto"] + w.rate["isf"]) * hrs
    calls = sum(w.base * 0.64 * m * 60 for m in w.mults)
    return max(w.rate["slowq"] * hrs, need) / calls


def _diary(rng, w):
    d = Diary(rng, w)
    d.checkouts()
    d.other_requests(_p_slow(w))
    d.processes()
    d.restarts_and_flags()
    d.heartbeats()
    d.background()
    return d


# ---------------------------------------------------------------- files and key

def _format(w, d):
    """per host: sorted list of (printed_ms, seq, line)."""
    out = {}
    for h, facts in d.gw.items():
        rows = []
        for t, seq, cip, req, st, nb, ref, ua, rid, rt, urt, up, idem in facts:
            p = _printed(w, h, t)
            ids = f"rid={rid} idem={idem}" if idem else f"rid={rid}"
            rows.append((int(p), seq, f'{cip} - - [{ts(p)}] "{req} HTTP/1.1" {st} {nb} "{ref}" "{ua}" '
                                      f'{ids} rt={rt:.3f} urt={urt} up={up}'))
        rows.sort()
        out[h] = rows
    dumps = json.JSONEncoder(separators=(",", ":")).encode
    for h, facts in d.js.items():
        s = SVC_OF[h]
        rows = []
        for t, seq, lv, lg, msg, ex in facts:
            p = _printed(w, h, t)
            obj = {"time": ts(p), "level": lv, "service": s, "host": h, "pid": d.proc(h, t)[1],
                   "logger": lg, "msg": msg}
            if ex:
                obj.update(ex)
            rows.append((int(p), seq, dumps(obj)))
        rows.sort()
        out[h] = rows
    return out


def _paper_checks(w, d, files):
    """guarantees that need the printed layout (sizes, rotation, loudness)."""
    total = sum(len(r) for r in files.values())
    if not 150_000 <= total <= 250_000:
        raise Bad(f"G2 lines={total}")
    we = {s: 0 for s in JSON_SVCS}
    for h, facts in d.js.items():
        we[SVC_OF[h]] += sum(1 for f in facts if f[2] != "info")
    if any(we["search"] < 1.3 * v for s, v in we.items() if s != "search"):
        raise Bad("loudest")
    dc = w.decoy
    if dc:
        codes = (INNOCENT_REQ[dc["service"]], INNOCENT_ERR[dc["service"]], "WARMUP_SLOW")
        n = sum(1 for h in dc["rs"] for f in d.js[h] if f[5] and f[5].get("error_code") in codes
                and dc["Ti"] - 5000 <= f[0] <= dc["Ti"] + dc["span"] + 5000)
        ne = sum(1 for h in dc["rs"] for f in d.js[h] if f[5] and f[5].get("error_code") == INNOCENT_ERR[dc["service"]])
        if not 25 <= n <= 70 or ne < 2:
            raise Bad("decoy volume")
    newest = {h: files[h][-1][0] // H for h in files}
    for h in files:  # no hour gaps
        if len({r[0] // H for r in files[h]}) != newest[h] - files[h][0][0] // H + 1:
            raise Bad("gap")

    def in_gz(host, t):
        return newest[host] - int(_printed(w, host, t)) // H >= 2
    if not in_gz(w.t0_at["gw"], w.T0):
        raise Bad("G7 t0")
    gz_only = sum(1 for k in w.failed if all(in_gz(at["gw"], at["t"]["fin"]) for at in k["atts"]))
    if gz_only < 0.1 * w.n_failed:
        raise Bad("G7 share")
    # gz lure: key rules (deploy cluster) on non-gz files only
    vis_failed, vis_start = 0, None
    for k in w.keys:
        vis = [at for at in k["atts"] if not in_gz(at["gw"], at["t"]["fin"])]
        if any(at["kind"] == "aff" for at in vis) and not any(at["status"] == 200 for at in vis):
            vis_failed += 1
            tt = min(at["t"]["fin"] for at in vis if at["kind"] == "aff")
            vis_start = tt if vis_start is None else min(vis_start, tt)
    if abs(vis_failed - w.n_failed) < 0.1 * w.n_failed:
        raise Bad("gz lure count")
    if vis_start is not None and mdist(vis_start, w.T0) < 3:
        raise Bad("gz lure start")
    if w.wc_host:  # G8
        if sum(1 for f in d.gw[w.wc_host] if abs(f[0] - w.T0) <= 30 * MIN and "/api/v1/search" in f[3]) < 50:
            raise Bad("G8")
    if w.level == "expert" and w.o_b:  # AM2.2: the bad host's clock is measurable against both gateways
        gw_of = {f[8]: gh for gh, facts in d.gw.items() for f in facts}
        per = {}
        for f in d.js[w.canary]:
            if f[5] and "rid" in f[5]:
                gh = gw_of.get(f[5]["rid"])
                per[gh] = per.get(gh, 0) + 1
        if any(per.get(gh, 0) < 25 for gh in HOSTS["gateway"]):
            raise Bad("AM2 G8 json")
    if w.level == "expert":  # AM3.5: the broken client rule picks out the partner and nobody else
        atts = [(f[0], f[4], f[7], f[8], f[12]) for facts in d.gw.values() for f in facts if f[12]]
        err = {}
        for h, facts in d.js.items():
            for f in facts:
                if f[5] and "error_code" in f[5] and "rid" in f[5]:
                    err.setdefault(f[5]["rid"], set()).add(h)
        if _broken_clients(atts, err) != {w.partner_ua}:
            raise Bad("AM3.5 broken clients")
        sib = {}
        for k in w.keys:
            for at in k["atts"]:
                if k.get("int") and at["status"] == 200 and at[FIELD[w.cs]] == w.sibling and w.T0 <= at["a"] <= w.T_end:
                    sib[k["int"]] = sib.get(k["int"], 0) + 1
        w.int_sib = sib
        if any(sib.get(c["ua"], 0) < 5 for c in w.ints):
            raise Bad("AM3.5 integration through the sibling")
    lps = {}
    for h, rows in files.items():
        lps[SVC_OF[h]] = lps.get(SVC_OF[h], 0) + len(rows)
    return {"total": total, "lps": lps, "gz_only": gz_only, "vis_failed": vis_failed, "vis_start": vis_start,
            "we": we}


def _broken_clients(atts, err):
    """AM2 reference chain step 3. atts: (true finish ms, status, user agent, rid, idem) per checkout attempt;
    err: rid -> hosts writing a line with an error_code. Returns the user agents that are broken."""
    ok = {a[4] for a in atts if a[1] == 200}
    by = {}
    for a in atts:
        by.setdefault(a[2], []).append(a)
    out = set()
    for ua, xs in by.items():
        ft = [a for a in xs if a[1] >= 500 and a[4] not in ok]
        if not ft:
            continue
        lo, hi = min(a[0] for a in ft), max(a[0] for a in ft)
        fk = {a[4] for a in ft}
        hosts = set().union(*(err.get(a[3], set()) for a in xs if a[4] in fk))
        if (hi - lo <= 15 * MIN and not any(lo <= a[0] <= hi and a[1] == 200 for a in xs)
                and any(a[1] == 200 and not lo <= a[0] <= hi for a in xs)
                and any(set(HOSTS[s]) <= hosts for s in ("auth", "cart", "payments", "search"))):
            out.add(ua)
    return out


def _night(seed: int, level: str):
    if level not in ("easy", "medium", "hard", "expert"):
        raise ValueError("level must be easy, medium, hard or expert")
    whys = []
    for k in range(51):
        _PREFIX.clear()
        rng = random.Random(f"night:{seed}:{level}:{k}")
        try:
            w = _story(rng, seed, level)
            _traffic(rng, w)
            w.jitter = rng.randint(-10, 10)
            _facts(w)
            d = _diary(rng, w)
            files = _format(w, d)
            extra = _paper_checks(w, d, files)
        except Bad as e:
            whys.append(str(e))
            continue
        w.k, w.whys = k, whys
        return w, d, files, extra
    raise RuntimeError(f"no valid night for seed={seed} level={level} after 51 draws: {whys}")


def _prompt_time(m):
    if m == 0:
        return "around midnight"
    if m == 720:
        return "around noon"
    h, mm = divmod(m, 60)
    h12 = h % 12 or 12
    return f"around {h12}{':30' if mm else ''}{'am' if h < 12 else 'pm'}"


def _latest_version_before(w, svc, t):
    rs = [r for r in w.restarts if r["svc"] == svc and r["s1"] < t]
    return max(rs, key=lambda r: r["s1"])["version"] if rs else ""


def _key(w, extra, d):
    mh, hard = w.level != "easy", w.level in ("hard", "expert")
    traps = []
    if mh:
        traps += ["canary", "flag", "decoy_deploy", "sibling_restart", "constant_noise"]
    traps.append("retries")
    if hard:
        if w.mode.startswith("contract"):
            traps.append("contract")
        if w.mode == "contract_cart":
            traps.append("rotation_lure")
        traps += ["outage", "wrong_clock"]
        if w.end == "rollback_redeploy":
            traps.append("rollback_redeploy")
    fr = lambda n: {"failed_requests": n}  # noqa: E731
    lures = {}
    if mh:
        dec = {"service": w.decoy["service"], "version": w.decoy["version"]}
        lures["canary_deploy_start"] = {"start": hhmm(w.T_X)}
        lures["nearest_deploy"] = dict(dec)
        lures["service_latest_startup"] = {"version": w.v_old}
        lures["noisiest_checkout"] = {"service": w.N}
    if hard:
        if w.mode.startswith("contract"):
            lures["reporter"] = dict(dec)
        if w.mode == "contract_cart":
            lures["error_text"] = {"service": "auth", "version": _latest_version_before(w, "auth", w.T0)}
        o = w.outage
        lures["outage"] = {"service": o["pre"], "version": o["version"], "start": hhmm(w.out_first)}
        lures["count_with_outage"] = fr(w.n_failed + len(w.out_failed))
        lures["wrong_clock"] = {"start": hhmm(w.L3)}
        if w.end == "rollback_redeploy":
            lures["ending"] = dict(dec)
    lures["count_rids"] = fr(w.rids_5xx)
    lures["count_keys_any_5xx"] = fr(w.keys_any)
    lures["count_no_late"] = fr(w.no_late)
    lures["count_with_declined"] = fr(w.n_failed + w.declined)
    lures["loudest_service"] = {"service": "search"}
    lures["gz_files"] = {"start": None if extra["vis_start"] is None else hhmm(extra["vis_start"]),
                         "failed_requests": extra["vis_failed"]}
    iso = lambda dct: {h: ts(v) for h, v in sorted(dct.items())}  # noqa: E731
    flag = None
    if mh:
        bad = next(e for e in w.fevents if e["kind"] == "bad")
        near = next(e for e in w.fevents if e["kind"] == "near")
        flag = {"name": w.bad_flag, "pct": 100, "rev": bad["rev"], "time": ts(bad["times"][w.canary]),
                "client": w.client, "near_event": {"service": near["svc"], "name": near["name"], "time": ts(near["t"])},
                "scenery": [{"service": e["svc"], "name": e["name"], "pct": e["pct"], "time": ts(e["t"])}
                            for e in w.fevents if e["kind"] == "scenery"]}
    noise = None
    if mh:
        nn = w.noise_n
        rate = lambda sub: round(nn[sub][0] / nn[sub][1], 4) if sub in nn and nn[sub][1] else None  # noqa: E731
        noise = {"service": w.N, "code": NOISE_CODE[w.N], "q": round(w.q, 4),
                 "lines_on_checkouts": sum(1 for k in w.keys for at in k["atts"] if at["noise"]),
                 "rate_before": rate("before"), "rate_during": rate("during"), "rate_after": rate("after"),
                 "rate_5xx": rate("5xx"), "rate_ok": rate("ok")}
    o = w.outage
    key = {
        "service": w.cs,
        "version": w.v_bad,
        "start": hhmm(w.T0),
        "failed_requests": w.n_failed,
        "seed": w.seed,
        "level": w.level,
        "mode": w.mode,
        "prompt_time": _prompt_time(w.prompt_min),
        "traps": traps,
        "lures": lures,
        "window": {"start": ts(w.W0), "end": ts(w.W1)},
        "culprit": {
            "service": w.cs, "hosts": list(HOSTS[w.cs]), "canary_host": w.canary, "sibling_host": w.sibling,
            "version_old": w.v_old, "version_bad": w.v_bad,
            "version_fix": w.v_fix if w.end == "roll_forward" else None,
            "deploy_times": iso(w.deploy), "end": w.end, "end_times": iso(w.endt),
            "redeploy_times": iso({h: r["s1"] for h, r in w.redeploy.items()}) if w.redeploy else None,
            "t0": ts(w.T0), "t0_rid": w.t0_at["rid"], "t0_idem": w.t0_key["idem"], "p": round(w.p, 4),
            "share_target": None if w.share_target is None else round(w.share_target, 4),
            "share_actual": round(w.share_actual, 4) if mh else None,
        },
        "flag": flag,
        "decoy": None if not mh else {"service": w.decoy["service"], "version": w.decoy["version"],
                                      "deploy_times": iso({h: r["s1"] for h, r in w.decoy["rs"].items()})},
        "sibling_restart": None if not mh else {"host": w.sibling, "version": w.v_old, "kind": w.sib["kind"],
                                                "time": ts(w.sib["s1"])},
        "rotation": None if not w.rotation else {"time": ts(w.rotation["t"]), "kid_old": w.rotation["kid_old"],
                                                 "kid_new": w.rotation["kid_new"], "lure": w.rotation["lure"]},
        "noise": noise,
        "outage": None if not o else {
            "start": ts(o["O_s"]), "end": ts(o["O_e"]), "first_failure": ts(w.out_first),
            "failed_keys": sorted(k["idem"] for k in w.out_failed), "failed_count": len(w.out_failed),
            "pre_deploy": {"service": o["pre"], "version": o["version"],
                           "deploy_times": iso({h: r["s1"] for h, r in o["rs"].items()})}},
        "other_canaries": [{"service": c["service"], "host": c["host"], "version": c["version"],
                            "time": ts(c["time"])} for c in w.other_canaries],
        "routine_deploys": [{"service": r["service"], "version": r["version"], "host": r["host"],
                             "time": ts(r["r"]["s1"])} for r in w.routine],
        "wrong_clock": None if w.wc_host is None else {"host": w.wc_host, "offset_ms": w.offset},
        "retries": {"r": round(w.r, 4), "f": round(w.f, 4), "late_successes": w.late_succ},
        "asymmetry": w.asym,
        "clusters": w.clusters,
        "counts": {"rids_5xx": w.rids_5xx, "keys_any_5xx": w.keys_any, "keys_no_late": w.no_late,
                   "declined_keys": w.declined, "outage_failed_keys": len(w.out_failed),
                   "failed_keys_gz_only": extra["gz_only"], "total_lines": extra["total"],
                   "lines_per_service": dict(sorted(extra["lps"].items()))},
        "failed_keys": sorted(k["idem"] for k in w.failed),
        "redraws": w.k,
    }
    if w.expert:
        _key_am2(w, key)
    return key


def _key_am2(w, key):
    key["traps"] += ["shared_code", "client_burst"] + (["reporter_clock"] if w.o_b else []) + ["decoy_host"]
    codes = {s_: c for s_, c in [("auth", "TOKEN_VERIFY_FAILED"), ("cart", "CART_DECODE_FAILED"),
                                 ("payments", "PSP_AUTH_FAILED")] if s_ == w.cs}
    if w.mode == "contract_cart":
        codes = {"payments": "CHARGE_TOKEN_REJECTED", "cart": "CHARGE_REJECTED"}
    elif w.mode == "contract_payments":
        codes = {"cart": "ORDER_RESULT_INVALID"}
    key["shared_code"] = {
        "codes": codes, "services": w.code_svcs,
        "transient": {"rate_u": round(w.tr_u, 3), "count": len(w.tr_keys), "per_host": dict(sorted(w.tr_per_host.items())),
                      "quiet_host": w.canary, "quiet_from": ts(w.quiet[0]), "quiet_until": ts(w.quiet[1])}}
    batts = sum(len(k["atts"]) for k in w.burst_keys)
    key["client_burst"] = {
        "client": w.partner, "user_agent": w.partner_ua, "addresses": w.partner_ips,
        "window": {"start": ts(w.b_first), "end": ts(w.b_last)}, "ids": sorted(k["idem"] for k in w.burst_keys),
        "count": len(w.burst_keys), "attempts": batts, "hosts": w.burst_hosts,
        "on_bad_host_during_fault": w.b_bad, "ordinary_keys": len(w.partner_keys)}
    key["wrong_clock"]["hosts"] = [{"host": h, "offset_ms": o} for h, o in w.skew.items()]
    o = w.outage
    key["spacing"] = {"tx_to_outage_min": round(min(abs(w.T_X - o["O_s"]), abs(w.T_X - o["O_e"])) / MIN, 1)}
    key["lures"]["shared_code_naive"] = {"start": hhmm(w.naive_start), "failed_requests": w.n_naive}
    if w.o_b:
        key["lures"]["reporter_clock"] = {"start": hhmm(w.L_rep)}
    # AM3
    dc, cr = w.decoy, w.cross
    key["affinity"] = {"p": round(w.aff_p, 4), "pairs": [["cart", "payments"]]}
    key["decoy"].update(host=dc["host"], old_host=dc["old_host"])
    key["cross_table"] = {
        "window": {"start": ts(cr["lo"]), "end": ts(cr["hi"])}, "decoy_service": w.nb, "culprit_service": w.cs,
        "cells": [{"decoy_host": d, "culprit_host": c, "failed": v[0], "ok": v[1]} for (d, c), v in sorted(cr["cells"].items())],
        "failed_share_on_decoy_new_host": round(w.cross_share, 4)}
    key["lures"]["decoy_host"] = {"service": dc["service"], "version": dc["version"]}
    ik = [k for k in w.keys if k.get("int")]
    key["client_channel"] = {"partner_value": "api", "integration_clients": [
        {"user_agent": c["ua"], "addresses": c["ips"], "keys": sum(1 for k in ik if k["int"] == c["ua"]),
         "failed_keys": sum(1 for k in w.failed if k.get("int") == c["ua"]),
         "ok_via_sibling_during_incident": w.int_sib.get(c["ua"], 0)} for c in w.ints]}


def _write(out_dir, files):
    logs = Path(out_dir) / "logs"
    for s in HOSTS:
        (logs / s).mkdir(parents=True, exist_ok=True)
    for h, rows in files.items():
        newest = rows[-1][0] // H
        groups: dict[int, list[str]] = {}
        for r in rows:
            groups.setdefault(newest - r[0] // H, []).append(r[2])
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
    key = _key(w, extra, d)
    _write(out_dir, files)
    return key, w, d, files


def generate_night(seed: int, level: str, out_dir) -> dict:
    """Write out_dir/logs/<service>/<host>.log(.N[.gz]) and return the answer key."""
    return _generate(seed, level, out_dir)[0]


# ---------------------------------------------------------------- self check

def _selfcheck(stats=False):
    import hashlib
    import re
    import shutil
    import statistics
    gw_re = re.compile(r'^(\d+\.\d+\.\d+\.\d+) - - \[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z)\] '
                       r'"(GET|POST) (\S+) HTTP/1\.1" (\d{3}) (\d+) "([^"]*)" "([^"]*)" '
                       r'rid=([0-9a-f]{16})(?: idem=(ck_[a-z0-9]{14}))? rt=(\d+\.\d{3}) urt=(\d+\.\d{3}|-) up=(\S+)$')
    banned = re.compile(r"\b(seed|trap|culprit|innocent|lure|answer|bad deploy|incident|canary|outage|sibling|"
                        r"decoy|noise|burst|transient|partner|shared|affinity|affine)s?\b", re.I)
    root = Path("/tmp/gen_check")

    def tree_hash(p):
        hsh = hashlib.sha256()
        for f in sorted(p.rglob("*")):
            if f.is_file():
                hsh.update(str(f.relative_to(p)).encode())
                hsh.update(f.read_bytes())
        return hsh.hexdigest()

    def read(f):
        return (gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes()).decode()

    shutil.rmtree(root, ignore_errors=True)
    k1 = generate_night(3, "hard", root / "a")
    k2 = generate_night(3, "hard", root / "b")
    assert k1 == k2 and tree_hash(root / "a") == tree_hash(root / "b"), "not deterministic"
    shutil.rmtree(root, ignore_errors=True)
    print("determinism ok")

    def iso_ms(stamp):
        p = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        return (p - _EPOCH).total_seconds() * 1000

    def check_am2(key, gw, jl):
        """AM2 from the files: overcount, start shift, burst on both hosts, quiet gap, clock, spacing."""
        cb, sc = key["client_burst"], key["shared_code"]
        F, T0m = key["failed_requests"], mod(iso_ms(key["culprit"]["t0"]))
        skew = {x["host"]: x["offset_ms"] for x in key["wrong_clock"]["hosts"]}
        ok = {i for _, i, s, _ in gw if s == 200}
        codes = set(sc["codes"].values())
        code_lines = [x for x in jl if x[4] in codes]
        # reference chain step 3 on printed gateway lines: failed keys minus the partner's user agent
        five = sorted((t, i) for t, i, s, ua in gw if s >= 500 and i not in ok and ua != cb["user_agent"])
        cl = []
        for t, i in five:
            if cl and t - cl[-1][-1][0] < 10 * MIN:
                cl[-1].append((t, i))
            else:
                cl.append([(t, i)])
        assert len(cl) == 2 and len({i for _, i in cl[-1]}) == F and mod(cl[-1][0][0]) == T0m, "AM2 chain"
        naive = {x[2] for x in code_lines} - ok
        assert len(naive) == F + cb["count"] and len(naive) - F >= max(8, 0.08 * F) and len(naive) > 1.02 * F + 1
        ns = min(x[1] for x in code_lines if x[2] in naive)  # printed, uncorrected
        assert (T0m - mod(ns)) % 1440 >= 3, "AM2 start shift"
        for s_ in set(sc["services"] + [key["service"]]):
            for h in HOSTS[s_]:
                assert sum(1 for x in jl if x[0] == h and x[2] in set(cb["ids"])) >= 3, ("AM2 burst host", h)
        bad = key["culprit"]["canary_host"]
        own = [x[1] - skew.get(bad, 0) for x in jl if x[0] == bad and x[4] in codes and x[3] != cb["client"]
               and x[2] in ok]  # transient singles on the bad host
        t0 = iso_ms(key["culprit"]["t0"])
        assert not [t for t in own if t0 - 15 * MIN <= t < t0], "AM2 quiet"  # during the fault: _facts_am2 (e)
        if bad in skew:
            fk = set(key["failed_keys"])
            rep_ = min(x[1] for x in jl if x[0] == bad and x[2] in fk)
            assert mdist(rep_, t0) >= 2, "AM2 clock"
        tx, o = iso_ms(key["culprit"]["deploy_times"][bad]), key["outage"]
        assert not iso_ms(o["start"]) - 30 * MIN <= tx <= iso_ms(o["end"]) + 30 * MIN, "AM2.3"
        assert all(x[3] for x in jl), "AM2 client field"

    def check_am35(key, gwx, errh, pids):
        """AM3.5 and the restart fix from the files."""
        atts = [(t, st, ua, rid, i) for t, rid, i, st, ua, _ in gwx]
        assert _broken_clients(atts, errh) == {key["client_burst"]["user_agent"]}, "AM3.5 broken clients"
        for h, xs in pids.items():  # an old pid that stopped without SIGTERM writes nothing in its last 3 s
            xs.sort(key=lambda x: x[0])
            for (t0, p0, _), (t1, p1, m1) in zip(xs, xs[1:]):
                if p0 != p1 and not any(p == p0 and m.startswith("received SIGTERM") for _, p, m in xs):
                    assert t1 - t0 >= 3000, ("crash restart gap", h, t1 - t0)

    def check_am3(key, gwx, pay, cfg, starts):
        """AM3 from the files: cross table rebuilt by rid joins, one host decoy, flag snapshot lines."""
        cb, ct, dc, cu = key["client_burst"], key["cross_table"], key["decoy"], key["culprit"]
        addr = {f"{a}:8080": h for h, a in ADDR.items()}
        ok = {i for _, _, i, st, _, _ in gwx if st == 200}

        def cand(i, st, ua):
            return st >= 500 and i not in ok and ua != cb["user_agent"]
        five = sorted(t for t, _, i, st, ua, _ in gwx if cand(i, st, ua))
        lo = hi = five[0]
        for t in five[1:]:
            lo = lo if t - hi < 10 * MIN else t
            hi = t
        cells = {(d, c): [0, 0] for d in HOSTS[ct["decoy_service"]] for c in HOSTS[ct["culprit_service"]]}
        for t, rid, i, st, ua, up in gwx:
            if lo <= t <= hi and rid in pay:
                hs = {"cart": addr[up], "payments": pay[rid]}
                c = cells[(hs[ct["decoy_service"]], hs[ct["culprit_service"]])]
                if cand(i, st, ua):
                    c[0] += 1
                elif st == 200:
                    c[1] += 1
        want = {(x["decoy_host"], x["culprit_host"]): [x["failed"], x["ok"]] for x in ct["cells"]}
        assert cells == want, ("AM3 cross table", cells, want)
        new, old, bad, good = dc["host"], dc["old_host"], cu["canary_host"], cu["sibling_host"]
        assert new[-2:] == bad[-2:], "AM3 decoy host number"
        assert cells[(old, bad)][0] >= 12 and cells[(new, good)][1] >= 40, "AM3 cross table MUSTs"
        assert cells[(new, good)][0] == cells[(old, good)][0] == 0, "AM3 failure off the bad host"
        assert {h for h, v in starts if v == dc["version"]} == {new}, "AM3 one host decoy"
        events = {}
        for h, t, msg in cfg:
            assert msg.startswith("config snapshot "), msg
            assert not re.search(r"auth|cart|payment|search|notify", msg), msg
            if " applied " in msg:
                events.setdefault(msg, []).append(t)
        assert len(events) >= 7
        for msg, xs in events.items():
            assert len(xs) >= len(JSON_HOSTS) - 1 and max(xs) - min(xs) <= 3000, ("AM3 flag spread", msg)

    for level in ("easy", "medium", "hard", "expert"):
        for seed in range(6):
            out = root / f"{level}_{seed}"
            t_start = time.time()
            key, w, d, files = _generate(seed, level, out)
            secs = time.time() - t_start
            logs = out / "logs"
            assert sorted(p.name for p in logs.iterdir()) == sorted(HOSTS)
            nlines = 0
            gw = []  # (corrected true ms, idem, status, user agent)
            jl = []  # json lines with idem and error_code: (host, printed ms, idem, client, code)
            gwx, pay, cfg, starts, errh, pids = [], {}, [], [], {}, {}  # AM3: (true ms, rid, idem, status, ua, up), rid -> payments host
            skew = {x["host"]: x["offset_ms"] for x in key["wrong_clock"]["hosts"]} if level == "expert" else {}
            for svc in HOSTS:
                for h in HOSTS[svc]:
                    names = sorted(p.name for p in (logs / svc).iterdir() if p.name.startswith(h + "."))
                    n = len(names)
                    want = [f"{h}.log"] + ([f"{h}.log.1"] if n > 1 else []) + [f"{h}.log.{k}.gz" for k in range(2, n)]
                    assert sorted(want) == names, (h, names)
                    hours = []
                    for nm in want:
                        prev, hr = "", None
                        for line in read(logs / svc / nm).splitlines():
                            nlines += 1
                            assert not banned.search(line), line
                            if svc == "gateway":
                                m = gw_re.match(line)
                                assert m, line
                                stamp = m.group(2)
                                assert (m.group(10) is not None) == (m.group(4) == "/api/v1/checkout"), line
                                if m.group(10):
                                    p = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
                                    tms = (p - _EPOCH).total_seconds() * 1000
                                    if key["wrong_clock"] and key["wrong_clock"]["host"] == h:
                                        tms -= key["wrong_clock"]["offset_ms"]
                                    gw.append((tms, m.group(10), int(m.group(5)), m.group(8)))
                                    gwx.append((tms, m.group(9), m.group(10), int(m.group(5)), m.group(8), m.group(13)))
                            else:
                                o = json.loads(line)
                                assert list(o)[:7] == ["time", "level", "service", "host", "pid", "logger", "msg"]
                                assert "attempt" not in o
                                assert ("version" in o) == o["msg"].startswith("starting "), line
                                assert "idem" not in o or "rid" in o
                                stamp = o["time"]
                                if level == "expert":
                                    if svc == "payments" and "rid" in o:
                                        pay[o["rid"]] = h
                                    if o["logger"] == "config":
                                        cfg.append((h, iso_ms(stamp) - skew.get(h, 0), o["msg"]))
                                    if "version" in o:
                                        starts.append((h, o["version"]))
                                    if "error_code" in o and "rid" in o:
                                        errh.setdefault(o["rid"], set()).add(h)
                                    pids.setdefault(h, []).append((iso_ms(stamp), o["pid"], o["msg"]))
                                if "error_code" in o:
                                    assert o["error_code"] in CODES, line
                                    if "idem" in o:
                                        jl.append((h, iso_ms(o["time"]), o["idem"], o.get("client"), o["error_code"]))
                                elif level == "expert" and "idem" in o and (o["host"] == key["culprit"]["canary_host"]
                                                                            or o["idem"] in set(key["client_burst"]["ids"])):
                                    jl.append((h, iso_ms(o["time"]), o["idem"], "-", None))  # ok lines worth checking
                            assert stamp >= prev, (nm, stamp, prev)
                            prev = stamp
                            assert hr is None or stamp[:13] == hr, (nm, "mixed hours")
                            hr = stamp[:13]
                        hours.append(hr)
                    hs_ = [datetime.strptime(x, "%Y-%m-%dT%H") for x in hours]
                    assert all(a - b == timedelta(hours=1) for a, b in zip(hs_, hs_[1:])), (h, hours)
            assert nlines == key["counts"]["total_lines"]
            # count from the facts with the story rule
            fx = sum(1 for k in w.keys if any(at["kind"] == "aff" for at in k["atts"])
                     and not any(at["status"] == 200 for at in k["atts"]))
            assert fx == key["failed_requests"], (fx, key["failed_requests"])
            # and recounted from the printed gateway lines (10 min gap clusters, last = deploy)
            gw.sort()
            if level == "expert":
                check_am2(key, gw, jl)
                check_am3(key, gwx, pay, cfg, starts)
                check_am35(key, gwx, errh, pids)
                gw = []  # the plain 5xx clustering below does not apply on expert (AM2 reference chain)
            ok = {i for _, i, s, _ in gw if s == 200}
            five = [(t, i) for t, i, s, _ in gw if s >= 500]
            cl = []
            for t, i in five:
                if cl and t - cl[-1][-1][0] < 10 * MIN:
                    cl[-1].append((t, i))
                else:
                    cl.append([(t, i)])
            if level != "expert":
                dep = {i for _, i in cl[-1]}
                assert len(dep - ok) == key["failed_requests"], (len(dep - ok), key["failed_requests"])
                assert len(cl) == (2 if level == "hard" else 1)
                assert min(t for t, i in cl[-1] if i not in ok) // MIN == w.T0 // MIN
            _facts(w)  # every fact level MUST again (host asymmetry, flags, noise, outage, AM1, order)
            if level != "easy":
                bad = [e for e in w.fevents if e["name"] == w.bad_flag and e["pct"] > 0]
                assert len(bad) == 1 and bad[0]["times"][w.canary] == w.T_flag
                assert 0 <= w.T0 - w.T_flag <= 60_000
            assert not (out / "logs" / "answer.json").exists()
            print(f"{level:6s} seed={seed} lines={nlines} secs={secs:.1f} failed={key['failed_requests']} "
                  f"culprit={key['service']}/{key['mode']} end={key['culprit']['end']} redraws={key['redraws']}")
            shutil.rmtree(out, ignore_errors=True)
    print("selfcheck ok")
    if not stats:
        return
    print("\nlevel   culprits                     modes                                  failed min/med/max  lines min/max      secs max  redraws mean/max")
    for level in ("easy", "medium", "hard", "expert"):
        cul, mode, fail, lines, secs, rd = {}, {}, [], [], [], []
        for seed in range(30):
            t_start = time.time()
            w, d, files, extra = _night(seed, level)
            secs.append(time.time() - t_start)
            cul[w.cs] = cul.get(w.cs, 0) + 1
            mode[w.mode] = mode.get(w.mode, 0) + 1
            fail.append(w.n_failed)
            lines.append(extra["total"])
            rd.append(w.k)
            del w, d, files
        print(f"{level:7s} {dict(sorted(cul.items()))!s:28s} {dict(sorted(mode.items()))!s:38s} "
              f"{min(fail)}/{int(statistics.median(fail))}/{max(fail):<10d} {min(lines)}/{max(lines):<9d} "
              f"{max(secs):6.1f}    {sum(rd) / len(rd):.2f}/{max(rd)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--level", default="easy", choices=["easy", "medium", "hard", "expert"])
    ap.add_argument("--out")
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--stats", action="store_true", help="with --selfcheck: also the seeds 0..29 table")
    a = ap.parse_args(argv)
    if a.selfcheck:
        _selfcheck(a.stats)
        return
    if a.seed is None or not a.out:
        ap.error("--seed and --out are required")
    key = generate_night(a.seed, a.level, a.out)
    (Path(a.out) / "answer.json").write_text(json.dumps(key, indent=2, sort_keys=True) + "\n")
    print(f"wrote {a.out} ({key['counts']['total_lines']} lines, redraws={key['redraws']})")


if __name__ == "__main__":
    main()
