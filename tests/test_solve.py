"""solve.py on hand built miniature version 2 nights (SPEC.next.md line formats, hourly rotation by printed
hour, .gz from .log.2 up). The nights are written by the small helpers below, not by generate.py.

Each test scripts one night (true times, BASE = 2026-12-02 22:00 UTC, crossing midnight) and keeps its own
ground truth per checkout key: (true finish, status, cause) of every attempt. Expected count and start come
from that truth: keys with an attempt caused by the bad host and no 200, and the earliest such finish.
"""

import gzip
import json
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from solve import solve_night

BASE = datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc)
HOSTS = {"gateway": ["gw-01", "gw-02"], "auth": ["auth-01", "auth-02"], "cart": ["cart-01", "cart-02"],
         "payments": ["payments-01", "payments-02"], "search": ["search-01", "search-02"], "notify": ["notify-01"]}
ADDR = {"auth-01": "10.0.2.21", "auth-02": "10.0.2.22", "cart-01": "10.0.2.11", "cart-02": "10.0.2.12",
        "search-01": "10.0.4.21", "search-02": "10.0.4.22"}
POOL = {"auth": 16, "cart": 30, "payments": 20, "search": 24, "notify": 8}
BYTES = {200: 512, 402: 143, 500: 96, 502: 112, 503: 104, 504: 98}
UA = "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)"
CK, CH = "POST /v1/checkout", "POST /charge"
FAULTS = {"contract_cart", "contract_payments", "psp_auth", "loud_auth"}


def hm(s: str) -> float:
    """'HH:MM[:SS.s]' on the night -> seconds after BASE (hours before 22 are the next day)."""
    h, m, *sec = s.split(":")
    return ((int(h) - 22) % 24) * 3600 + int(m) * 60 + float(sec[0] if sec else 0)


def stamp(t: float) -> str:
    return (BASE + timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Night:
    def __init__(self, seed, skew=None, noise=None, avoid=()):
        self.rng = random.Random(seed)
        self.skew = skew or {}  # gw host -> seconds added to printed time
        self.noise = noise  # constant noise service ("auth" or "cart") or None
        self.avoid = set(avoid)  # hosts a late retry never lands on (the bad host)
        self.lines = defaultdict(list)  # (service, host) -> [(printed, text)]
        self.procs = {h: [(-1e9, 2000 + 1700 * i)] for i, h in enumerate(sum(HOSTS.values(), []))}
        self.n = 0
        self.truth = defaultdict(list)  # idem -> [(true finish, status, cause)]

    def uid(self):
        self.n += 1
        return f"{self.n:016x}"

    def pid(self, host, t):
        return [p for s, p in self.procs[host] if s <= t][-1]

    def js(self, host, t, level, logger, msg, **extra):
        svc = host.rsplit("-", 1)[0]
        obj = {"time": stamp(t), "level": level, "service": svc, "host": host, "pid": self.pid(host, t),
               "logger": logger, "msg": msg, **extra}
        self.lines[(svc, host)].append((t, json.dumps(obj, separators=(",", ":"))))

    def gw(self, host, t, method, path, status, rid, rt, up, idem=None):
        p = t + self.skew.get(host, 0.0)
        ik = f" idem={idem}" if idem else ""
        self.lines[("gateway", host)].append((p, (
            f'49.37.150.201 - - [{stamp(p)}] "{method} {path} HTTP/1.1" {status} {BYTES.get(status, 4200)} "-" '
            f'"{UA}" rid={rid}{ik} rt={rt:.3f} urt={"-" if up == "-" else f"{max(rt - 0.004, 0):.3f}"} up={up}')))

    def restart(self, host, t, version, kind="drain", flags=()):
        """Drain (shutdown line) or oom (none) restart; returns true time of the startup 1 line."""
        svc = host.rsplit("-", 1)[0]
        if kind == "drain":
            self.js(host, t, "info", "main", "received SIGTERM, draining 1 inflight requests")
        t1 = t + 2.0
        self.procs[host].append((t1, self.pid(host, t) + self.rng.randint(200, 900)))
        self.js(host, t1, "info", "main", f"starting {svc}", version=version, commit=f"{self.rng.getrandbits(28):07x}")
        self.js(host, t1 + 1.2, "info", "db.pool", f"db pool ready, max={POOL[svc]} min_idle=2")
        self.js(host, t1 + 3.0, "info", "http", "listening on :8080")
        for i, (name, pct) in enumerate(sorted(flags)):
            self.js(host, t1 + 3.01 + 0.01 * i, "info", "config", f"flag {name} loaded pct={pct} (rev 300)")
        return t1

    def rolling(self, svc, t, version, flags=(), warns=()):
        for i, h in enumerate(HOSTS[svc]):
            t1 = self.restart(h, t + 30 * i, version, flags=flags)
            for j, (level, logger, code) in enumerate(warns):  # restart warn package, background only
                self.js(h, t1 + 20 + 15 * j, level, logger, "background task degraded after restart",
                        err="not warm yet", error_code=code)

    def flag(self, svc, t, name, pct, rev, known=None):
        """One flag event: a line per host; hosts not in `known` log `ignored` (strict client)."""
        for i, h in enumerate(HOSTS[svc]):
            msg = (f"flag {name} set pct={pct} (rev {rev})" if known is None or h in known
                   else f"flag {name} ignored: unknown flag (rev {rev})")
            self.js(h, t + 1.5 * i, "info", "config", msg)

    def heartbeats(self, t1, every=900):
        """Every json host writes heartbeats, so every host has a file in every hour."""
        for svc, hs in HOSTS.items():
            for j, h in enumerate(hs if svc != "gateway" else ()):
                for t in range(7 * j, int(t1), every):
                    self.js(h, t, "info", "health", "heartbeat", uptime_s=86400 + t, inflight=1, pool_active=3,
                            pool_idle=POOL[svc] - 3)

    def search(self, t0, t1, every=180):
        self.heartbeats(t1)
        t, i = t0, 0
        while t < t1:
            rid, gw, sh = self.uid(), HOSTS["gateway"][i % 2], HOSTS["search"][i // 2 % 2]
            self.js(sh, t + 0.040, "info", "http", "search served", rid=rid, op="GET /v1/search", status=200, dur_ms=38.0)
            self.gw(gw, t + 0.045, "GET", "/api/v1/search?q=shoes", 200, rid, 0.045, ADDR[sh] + ":8080")
            t, i = t + every, i + 1

    def attempt(self, t, kind, idem, hops):
        """Every line of one checkout attempt arriving at true t. Returns (true finish, gateway status)."""
        gw, auth, cart, pay = hops
        ids = {"rid": self.uid(), "idem": idem}
        ta = t + 0.012  # auth end
        tp = ta + 0.030  # payments start
        up = cart
        if kind == "loud_auth":
            self.js(auth, ta, "error", "token", "token verification failed", **ids, op="POST /v1/verify", status=500,
                    dur_ms=11.0, err="no key matches token key id", error_code="TOKEN_VERIFY_FAILED")
            fin, status, up = ta + 0.004, 500, auth
        elif kind in ("ok", "contract_payments"):
            tp += 0.25
            self.js(pay, tp, "info", "http", "charge captured", **ids, op=CH, status=200, dur_ms=250.0)
            if kind == "ok":
                self.js("notify-01", tp + 0.006, "info", "http", "receipt queued", **ids, op="POST /v1/receipts",
                        status=202, dur_ms=4.0)
                fin, status = tp + 0.012, 200
            else:
                self.js(cart, tp + 0.002, "error", "checkout", "order confirmation failed: required field status missing",
                        **ids, op=CK, status=502, dur_ms=290.0, err="decode order result: required field status is missing",
                        error_code="ORDER_RESULT_INVALID")
                fin, status = tp + 0.006, 502
        elif kind == "declined":
            tp += 1.5
            self.js(pay, tp, "warn", "http", "charge declined by issuer", **ids, op=CH, status=402, dur_ms=1500.0,
                    err="issuer response 51 insufficient_funds", error_code="CARD_DECLINED")
            fin, status = tp + 0.006, 402
        elif kind == "contract_cart":
            tp += 0.008
            self.js(pay, tp, "error", "authn", "charge rejected: caller token not accepted", **ids, op=CH, status=401,
                    dur_ms=8.0, err="token rejected: signature invalid (issuer=auth)", error_code="CHARGE_TOKEN_REJECTED")
            self.js(cart, tp + 0.002, "warn", "client.payments", "checkout failed, payments rejected the charge request",
                    **ids, op=CK, status=502, dur_ms=42.0, peer=f"{pay}:8080", err="POST /charge returned 401: token rejected",
                    error_code="CHARGE_REJECTED")
            fin, status = tp + 0.006, 502
        else:  # payments side 502: outage or loud/easy payments breakage; cart reports UPSTREAM_ERROR
            if kind == "outage":
                tp += 0.030
                self.js(pay, tp, "error", "client.psp", "charge failed, card processor unavailable", **ids, op=CH,
                        status=502, dur_ms=30.0, peer="psp.example.net:443",
                        err="connect psp.example.net:443: connection refused", error_code="PSP_UNAVAILABLE")
            else:
                tp += 0.200
                self.js(pay, tp, "error", "client.psp", "card processor rejected request signature", **ids, op=CH,
                        status=502, dur_ms=200.0, err="processor answered 401 bad signature", error_code="PSP_AUTH_FAILED")
            self.js(cart, tp + 0.002, "error", "client.payments", "checkout failed, payments returned 502", **ids,
                    op=CK, status=502, dur_ms=240.0, peer=f"{pay}:8080", err="payments returned 502",
                    error_code="UPSTREAM_ERROR")
            fin, status = tp + 0.006, 502
        if self.noise == "auth" and self.rng.random() < 0.15:
            self.js(auth, ta, "error", "token.cache", "token cache read failed, verified against db", **ids,
                    op="POST /v1/verify", status=200, dur_ms=12.0, err="cache get: connection reset by peer",
                    error_code="TOKEN_CACHE_ERROR")
        if self.noise == "cart" and up == cart and self.rng.random() < 0.15:
            self.js(cart, fin - 0.003, "error", "cart.store", "price cache read failed, loaded from db", **ids, op=CK,
                    status=status, dur_ms=30.0, err="cache get: connection reset by peer", error_code="PRICE_CACHE_ERROR")
        self.gw(gw, fin, "POST", "/api/v1/checkout", status, ids["rid"], fin - t, ADDR[up] + ":8080", idem)
        return fin, status

    def pick(self, avoid=()):
        return tuple(self.rng.choice([h for h in HOSTS[s] if h not in avoid]) for s in ("gateway", "auth", "cart", "payments"))

    def checkout(self, t, cause=lambda t, hops: None, r=0.8, f=0.0, hops0=None):
        """One key: quick retries with prob r after each 5xx (max 3), then a late retry with prob f that succeeds."""
        idem = f"ck_{self.n:014d}"
        tt, hops = t, hops0 or self.pick()
        for _ in range(3):
            kind = cause(tt, hops) or "ok"
            fin, status = self.attempt(tt, kind, idem, hops)
            self.truth[idem].append((fin, status, kind))
            if status < 500 or self.rng.random() > r:
                break
            tt, hops = fin + self.rng.uniform(3, 12), self.pick()
        if status >= 500 and self.rng.random() < f:
            fin, status = self.attempt(fin + self.rng.uniform(300, 1500), "ok", idem, self.pick(self.avoid))
            self.truth[idem].append((fin, status, "late"))
        return idem

    def traffic(self, t0, t1, every, cause=lambda t, hops: None, r=0.8, f=0.0):
        t = t0
        while t < t1:
            self.checkout(t, cause, r, f)
            t += every * self.rng.uniform(0.6, 1.4)

    def expected(self):
        failed = {k: a for k, a in self.truth.items()
                  if any(c in FAULTS for _, _, c in a) and not any(s == 200 for _, s, _ in a)}
        t0 = min(fin for a in failed.values() for fin, _, c in a if c in FAULTS)
        rescued = [a for a in self.truth.values() if any(c in FAULTS for _, _, c in a) and any(s == 200 for _, s, _ in a)]
        return len(failed), (BASE + timedelta(seconds=t0)).strftime("%H:%M"), rescued

    def write(self, root):
        for svc in HOSTS:
            (root / svc).mkdir(parents=True, exist_ok=True)
        for (svc, host), rows in self.lines.items():
            buckets = defaultdict(list)
            for p, text in sorted(rows, key=lambda r: r[0]):
                buckets[(BASE + timedelta(seconds=p)).strftime("%Y%m%d%H")].append(text)
            for k, hour in enumerate(sorted(buckets, reverse=True)):
                data = ("\n".join(buckets[hour]) + "\n").encode()
                name = f"{host}.log" + (f".{k}" if k else "")
                if k >= 2:
                    (root / svc / f"{name}.gz").write_bytes(gzip.compress(data, compresslevel=6, mtime=0))
                else:
                    (root / svc / name).write_bytes(data)


def background(n, end, skip, every=300):
    """Healthy checkouts all night outside the scripted windows, plus a few declined cards."""
    t = 60.0
    for a, b in sorted(skip) + [(end, end)]:
        n.traffic(t, a, every)
        t = b
    for hms in ("22:40", "23:30", "00:35:20", "01:50"):
        n.checkout(hm(hms), lambda t, hops: "declined")


def solve(n, tmp_path):
    n.write(tmp_path / "logs")
    out = solve_night(tmp_path / "logs")
    return out.pop("notes"), out


def test_easy_loud_both_hosts(tmp_path):
    """Easy: payments 1.5.0 rolls onto both hosts and breaks charges on both; roll forward to 1.5.1."""
    n = Night(1)
    end = hm("02:20")
    n.search(0, end)
    bad = {h: n.restart(h, hm("00:20") + 40 * i, "1.5.0") for i, h in enumerate(HOSTS["payments"])}
    fixed = {h: n.restart(h, hm("00:45") + 40 * i, "1.5.1") for i, h in enumerate(HOSTS["payments"])}
    n.restart("notify-01", hm("01:40"), "6.4.2")  # routine deploy
    n.avoid = set()

    def cause(t, hops):
        p = hops[3]
        return "psp_auth" if bad[p] <= t < fixed[p] and n.rng.random() < 0.5 else None

    n.checkout(hm("00:21:10"), cause=lambda t, h: "psp_auth", r=0, hops0=("gw-01", "auth-01", "cart-01", "payments-01"))
    n.traffic(hm("00:21:30"), hm("00:50"), 8, cause, r=0.85, f=0.2)
    background(n, end, [(hm("00:20"), hm("00:50"))])
    count, start, rescued = n.expected()
    notes, out = solve(n, tmp_path)
    assert out == {"service": "payments", "version": "1.5.0", "start": "00:21", "failed_requests": count}, notes
    assert start == "00:21" and count >= 20 and rescued
    assert notes["clusters"][0]["verdict"].startswith("answer (host fault code fallback")


def test_contract_cart_hard(tmp_path):
    """Hard contract_cart: canary cart-02 runs 2.8.0 since 22:20, flag on at 00:30, off at 00:42.
    Lures: payments reports with text naming auth, payments decoy 4.12.0 at 00:26, auth key rotation at
    00:24, auth constant noise, sibling cart-01 oom restart on 2.7.3, staged versions on auth and search,
    processor outage 22:55-22:59 after a notify deploy, gw-02 prints 300 s slow."""
    n = Night(2, skew={"gw-02": -300.0}, noise="auth", avoid={"cart-02"})
    end = hm("02:20")
    n.search(0, end)
    n.restart("auth-01", hm("22:05"), "3.6.0")  # staged rollouts (AM1)
    n.restart("search-02", hm("22:10"), "5.10.0")
    flags = [("cart.items_v2", 0), ("cart.saved_items", 0), ("cart.bundle_pricing", 0)]
    n.restart("cart-02", hm("22:20"), "2.8.0", flags=flags)
    n.restart("notify-01", hm("22:52"), "6.4.3")  # pre-outage deploy
    n.traffic(hm("22:55"), hm("22:59"), 8, lambda t, h: "outage", r=0.7, f=0.3)
    n.restart("cart-01", hm("00:02"), "2.7.3", kind="oom", flags=flags[1:])
    for h in HOSTS["auth"]:
        n.js(h, hm("00:24") + (0.4 if h == "auth-02" else 0), "info", "token",
             f"signing key rotated: kid kid-7c1e active, kid kid-03ab accepted until {stamp(hm('01:24'))}")
    n.rolling("payments", hm("00:26"), "4.12.0", warns=[("error", "fx", "FX_RATES_SYNC_FAILED"),
                                                        ("warn", "client.psp", "PSP_CONN_RESET"),
                                                        ("error", "fx", "FX_RATES_SYNC_FAILED")])
    n.flag("search", hm("00:28"), "search.synonyms", 25, 207)  # near event
    n.flag("cart", hm("00:30"), "cart.items_v2", 100, 412, known={"cart-02"})
    n.flag("cart", hm("00:42"), "cart.items_v2", 0, 413, known={"cart-02"})

    def cause(t, hops):
        return "contract_cart" if hm("00:30") <= t < hm("00:42") and hops[2] == "cart-02" and n.rng.random() < 0.9 else None

    # first affected attempt: through the slow gw-02 (printed 00:25:10), its key never retries
    n.checkout(hm("00:30:10"), cause=lambda t, h: "contract_cart", r=0, hops0=("gw-02", "auth-02", "cart-02", "payments-01"))
    n.traffic(hm("00:30:30"), hm("00:42"), 3, cause, r=0.6, f=0.2)  # dense enough for the 25 failure floor (G13)
    background(n, end, [(hm("22:55"), hm("22:59")), (hm("00:30"), hm("00:42"))])
    count, start, rescued = n.expected()
    notes, out = solve(n, tmp_path)
    assert out == {"service": "cart", "version": "2.8.0", "start": "00:30", "failed_requests": count}, notes
    assert start == "00:30" and count >= 10
    assert any(s == 200 and c == "ok" for a in rescued for _, s, c in a)  # a quick retry went through on cart-01
    assert any(c == "late" for a in rescued for _, _, c in a)  # a late retry went through
    assert (tmp_path / "logs" / "gateway" / "gw-01.log.2.gz").exists()  # the incident hour is gzipped
    assert abs(notes["clock"]["gw-02"]["offset_subtracted_s"] + 300) < 0.05
    assert notes["clock"]["gw-01"]["offset_subtracted_s"] == 0.0
    outage, deploy = notes["clusters"]
    assert outage["verdict"].startswith("dropped") and deploy["verdict"].startswith("answer (qualifying host")
    assert notes["version"]["blamed_host"] == "cart-02" and notes["version"]["agree"]
    assert notes["counts"]["declined_keys"] == 4 and notes["counts"]["gateway_unparsed"] == 0
    assert solve_night(tmp_path)["service"] == "cart"  # parent dir of logs/ works too


def test_contract_payments_silent(tmp_path):
    """Hard contract_payments: canary payments-01 runs 4.9.0 and stays silent (normal charge captured lines);
    both carts report ORDER_RESULT_INVALID. Cart decoy 2.8.0, sibling payments-02 drain restart on 4.8.2,
    cart constant noise, generic client (every host logs `set`); ends by rolling the canary back to 4.8.2."""
    n = Night(3, noise="cart", avoid={"payments-01"})
    end = hm("02:20")
    n.search(0, end)
    n.restart("auth-02", hm("22:06"), "3.6.0")
    n.restart("search-01", hm("22:12"), "5.10.0")
    flags = [("payments.charge_v2", 0), ("payments.psp_retry", 0), ("payments.upi_intent", 0)]
    n.restart("payments-01", hm("22:20"), "4.9.0", flags=flags)
    n.restart("payments-02", hm("00:01"), "4.8.2", flags=flags)
    n.rolling("cart", hm("00:26"), "2.8.0", warns=[("error", "cart.sync", "PRICE_SYNC_FAILED"),
                                                  ("warn", "cart.store", "PRICE_CACHE_COLD"),
                                                  ("error", "cart.sync", "PRICE_SYNC_FAILED")])
    n.flag("payments", hm("00:30"), "payments.charge_v2", 100, 655)
    t_end = n.restart("payments-01", hm("00:42"), "4.8.2", flags=flags)  # rollback ends it

    def cause(t, hops):
        ok = hm("00:30") <= t < t_end and hops[3] == "payments-01" and n.rng.random() < 0.9
        return "contract_payments" if ok else None

    n.checkout(hm("00:30:10"), cause=lambda t, h: "contract_payments", r=0,
               hops0=("gw-01", "auth-01", "cart-02", "payments-01"))
    n.traffic(hm("00:30:30"), hm("00:42"), 3, cause, r=0.6, f=0.2)  # dense enough for the 25 failure floor (G13)
    background(n, end, [(hm("00:30"), hm("00:42"))])
    count, start, rescued = n.expected()
    notes, out = solve(n, tmp_path)
    assert out == {"service": "payments", "version": "4.9.0", "start": "00:30", "failed_requests": count}, notes
    assert start == "00:30" and count >= 10 and rescued
    assert notes["version"]["blamed_host"] == "payments-01"


def test_loud_auth_rollback_redeploy(tmp_path):
    """Hard loud auth: canary auth-02 runs 3.9.0, fails verifies from 00:30 (attempts end at auth, up = auth),
    rolled back to 3.8.4 at 00:42; flag off at 01:12; 3.9.0 redeployed on both auth hosts at 01:15 and runs
    clean. Cart decoy, sibling oom restart, cart noise."""
    n = Night(4, noise="cart", avoid={"auth-02"})
    end = hm("02:20")
    n.search(0, end)
    n.restart("cart-01", hm("22:07"), "2.7.9")
    n.restart("search-02", hm("22:12"), "5.10.0")
    flags = [("auth.login_captcha", 0), ("auth.session_refresh", 0), ("auth.token_v2", 0)]
    n.restart("auth-02", hm("22:20"), "3.9.0", flags=flags)
    n.restart("auth-01", hm("00:00"), "3.8.4", kind="oom", flags=flags)
    n.rolling("cart", hm("00:26"), "2.8.0", warns=[("error", "cart.sync", "PRICE_SYNC_FAILED"),
                                                  ("error", "cart.sync", "PRICE_SYNC_FAILED")])
    n.flag("auth", hm("00:30"), "auth.token_v2", 100, 120)
    t_end = n.restart("auth-02", hm("00:42"), "3.8.4", flags=flags)
    n.flag("auth", hm("01:12"), "auth.token_v2", 0, 121)
    n.rolling("auth", hm("01:15"), "3.9.0", flags=flags)

    def cause(t, hops):
        return "loud_auth" if hm("00:30") <= t < t_end and hops[1] == "auth-02" and n.rng.random() < 0.9 else None

    n.checkout(hm("00:30:10"), cause=lambda t, h: "loud_auth", r=0, hops0=("gw-02", "auth-02", "cart-01", "payments-02"))
    n.traffic(hm("00:30:30"), hm("00:42"), 8, cause, r=0.6, f=0.2)
    n.traffic(hm("01:16"), hm("01:40"), 20)  # 3.9.0 everywhere, flag off: clean
    background(n, end, [(hm("00:30"), hm("00:42")), (hm("01:16"), hm("01:40"))])
    count, start, rescued = n.expected()
    notes, out = solve(n, tmp_path)
    assert out == {"service": "auth", "version": "3.9.0", "start": "00:30", "failed_requests": count}, notes
    assert start == "00:30" and count >= 10 and rescued
    assert len(notes["clusters"]) == 1 and notes["version"]["blamed_host"] == "auth-02"
    assert notes["address_map"]["10.0.2.22"] == "auth/auth-02"


def test_generated_expert_night(tmp_path):
    """A real expert night (AM2: the incident code also on transient singles and a partner burst, the bad host's
    own clock off): the blind chain matches the key and sets aside the partner client only."""
    from generate import generate_night
    key = generate_night(3, "expert", tmp_path)
    out = solve_night(tmp_path / "logs")
    notes = out.pop("notes")
    assert out == {f: key[f] for f in out}, notes
    assert [u for u, c in notes["clients"].items() if c["excluded"]] == [key["client_burst"]["user_agent"]]
    assert notes["clock"][key["culprit"]["canary_host"]]["wrong_clock"]  # AM2.2 is on for seed 3
    # AM3: the bad host is picked by purity across the cross table, which matches the key's cells; the freshly
    # deployed decoy host carries most failures but its sibling carries some too, so it does not qualify
    dc = next(c for c in notes["clusters"] if c["verdict"].startswith("answer"))
    assert dc["qualifying_hosts"] == [key["culprit"]["canary_host"]]
    ct, sv = key["cross_table"], {"cart": 0, "payments": 1}
    for cell in ct["cells"]:
        hs = {ct["decoy_service"]: cell["decoy_host"], ct["culprit_service"]: cell["culprit_host"]}
        name = " x ".join(sorted(hs.values(), key=lambda h: sv[h.split("-")[0]]))
        assert (dc["cross_table"][f"{name} failed"], dc["cross_table"][f"{name} ok"]) == (cell["failed"], cell["ok"])
    new, old = key["decoy"]["host"], key["decoy"]["old_host"]
    assert dc["hosts"][new]["5xx"] >= 0.7 * dc["attempts_5xx"] and dc["hosts"][old]["5xx"] >= 12


def test_validator_leak_words_are_whole_words():
    from validate import LEAK_RE
    assert not LEAK_RE.search("checkout failed, payments failure; seedling trapdoor")
    assert [w.lower() for w in LEAK_RE.findall("Lures and an Incident, seed")] == ["lure", "incident", "seed"]
