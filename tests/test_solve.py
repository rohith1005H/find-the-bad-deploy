"""solve.py on a tiny hand built night (SPEC formats, rotation by printed hour).

Story (true times, 2026-12-03 UTC): payments 3.8.0 deploys 00:44 and breaks charges
(PSP_AUTH_FAILED) from 00:52; gw-02 prints 300 s slow; search 5.12.0 restarts at 00:46:30
(innocent, lands near the skewed reading 00:47); one rid recovers on retry, one card is
declined, one failed rid lives only in a .gz file. Truth: payments 3.8.0 00:52 2.
"""

import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from solve import solve_night

DAY = datetime(2026, 12, 3, tzinfo=timezone.utc)
SKEW = {"gw-02": -300.0}
UA = "ShopApp/7.4.1 (iOS 18.1; iPhone14,5)"


def at(hms: str) -> datetime:
    h, m, s = hms.split(":")
    return DAY + timedelta(hours=int(h), minutes=int(m), seconds=float(s))


def stamp(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class Night:
    def __init__(self):
        self.lines = defaultdict(list)  # (service, host) -> [(printed, text)]

    def gw(self, host, hms, method, path, status, nbytes, rid, rt="0.300", up="10.0.2.11:8080"):
        t = at(hms) + timedelta(seconds=SKEW.get(host, 0.0))
        urt = "-" if up == "-" else rt
        text = (f'49.37.150.201 - - [{stamp(t)}] "{method} {path} HTTP/1.1" {status} {nbytes} "-" "{UA}" '
                f"rid={rid} rt={rt} urt={urt} up={up}")
        self.lines[("gateway", host)].append((t, text))

    def js(self, host, hms, level, logger, msg, pid, **extra):
        service = host.rsplit("-", 1)[0]
        obj = {"time": stamp(at(hms)), "level": level, "service": service, "host": host,
               "pid": pid, "logger": logger, "msg": msg, **extra}
        self.lines[(service, host)].append((at(hms), json.dumps(obj, separators=(",", ":"))))

    def write(self, root):
        for svc in ("gateway", "auth", "cart", "payments", "search", "notify"):
            (root / svc).mkdir(parents=True, exist_ok=True)
        for (svc, host), rows in self.lines.items():
            buckets = defaultdict(list)
            for t, text in sorted(rows, key=lambda r: r[0]):
                buckets[t.strftime("%Y%m%d%H")].append(text)
            for k, hour in enumerate(sorted(buckets, reverse=True)):
                data = ("\n".join(buckets[hour]) + "\n").encode()
                name = f"{host}.log" + (f".{k}" if k else "")
                if k >= 2:
                    (root / svc / f"{name}.gz").write_bytes(gzip.compress(data, compresslevel=6, mtime=0))
                else:
                    (root / svc / name).write_bytes(data)


def restart(n, host, hms_shutdown, old_pid, new_pid, version, commit, pool_max):
    base = at(hms_shutdown) - DAY
    def hms(dt):
        s = (base + timedelta(seconds=dt)).total_seconds()
        return f"{int(s // 3600)}:{int(s % 3600 // 60)}:{s % 60:.3f}"
    svc = host.rsplit("-", 1)[0]
    n.js(host, hms(0), "info", "main", "received SIGTERM, draining 0 inflight requests", old_pid)
    n.js(host, hms(2), "info", "main", f"starting {svc}", new_pid, version=version, commit=commit)
    n.js(host, hms(3.2), "info", "db.pool", f"db pool ready, max={pool_max} min_idle=2", new_pid)
    n.js(host, hms(5), "info", "http", "listening on :8080", new_pid)


def charge_ok(n, pay_host, pid, hms, rid, attempt=1):
    n.js(pay_host, hms, "info", "http", "charge captured", pid, rid=rid, attempt=attempt,
         op="POST /charge", status=200, dur_ms=250.0)


def charge_broken(n, pay_host, pid, cart_host, hms_pay, hms_cart, rid, attempt):
    n.js(pay_host, hms_pay, "error", "client.psp", "card processor rejected request signature", pid, rid=rid,
         attempt=attempt, op="POST /charge", status=502, dur_ms=210.0, err="psp 401 bad signature",
         error_code="PSP_AUTH_FAILED")
    n.js(cart_host, hms_cart, "error", "client.payments", "checkout failed, payments returned 502", 6152, rid=rid,
         attempt=attempt, op="POST /v1/checkout", status=502, dur_ms=240.0, peer=f"{pay_host}:8080",
         err="payments returned 502", error_code="UPSTREAM_ERROR")


def build(root):
    n = Night()
    P1, P2 = "payments-01", "payments-02"
    # Search traffic on both gateways all night: the clock partners.
    k = 0
    for hm in ("00:05", "00:20", "00:40", "01:00", "01:30", "02:00", "02:10"):
        for gw, sh, pid in (("gw-01", "search-01", 15000), ("gw-02", "search-02", 9100)):
            k += 1
            rid = f"5{k:015x}"
            if sh == "search-01" and hm >= "00:46":
                pid = 15600
            n.js(sh, f"{hm}:10.100", "info", "http", "search served", pid, rid=rid, attempt=1,
                 op="GET /v1/search", status=200, dur_ms=40.0)
            n.gw(gw, f"{hm}:10.103", "GET", "/api/v1/search?q=shoes", 200, 4200, rid, rt="0.045",
                 up="10.0.4.21:8080")
    # A bot and a bad login (no partners).
    n.gw("gw-01", "00:10:00.000", "GET", "/.env", 404, 153, "b000000000000001", rt="0.000", up="-")
    n.gw("gw-02", "01:40:00.000", "POST", "/api/v1/login", 401, 61, "b000000000000002", rt="0.020",
         up="10.0.2.21:8080")
    # A good checkout on the old version.
    charge_ok(n, P2, 7400, "00:30:00.300", "a000000000000001")
    n.js("notify-01", "00:30:00.305", "info", "http", "receipt queued", 22047, rid="a000000000000001",
         attempt=1, op="POST /v1/receipts", status=202, dur_ms=4.0)
    n.gw("gw-01", "00:30:00.500", "POST", "/api/v1/checkout", 200, 512, "a000000000000001")
    # Bad deploy, rolling.
    restart(n, P1, "00:44:00", 4800, 5300, "3.8.0", "e7d0b35", 20)
    restart(n, P2, "00:44:40", 7400, 7900, "3.8.0", "e7d0b35", 20)
    # Innocent deploy of search, then its noisy warn/error lines.
    restart(n, "search-01", "00:46:28", 15000, 15600, "5.12.0", "3fb18c2", 24)
    for i, (code, logger) in enumerate([("SHARD_COLD", "index"), ("CACHE_MISS_HIGH", "cache"),
                                        ("SHARD_COLD", "index"), ("WARMUP_SLOW", "main")]):
        n.js("search-01", f"00:46:{40 + i * 4}.000", "warn", logger, "warming up", 15600,
             err="not warm yet", error_code=code)
    n.js("search-01", "00:47:00.000", "error", "index", "replica sync failed", 15600,
         peer="10.0.4.30:9300", err="i/o timeout", error_code="INDEX_SYNC_FAILED")
    # Failed rid 1: attempt 1 on the slow gw-02 (true 00:52:10, printed 00:47:10), attempt 2 on gw-01.
    r = "f000000000000001"
    charge_broken(n, P1, 5300, "cart-01", "00:52:10.380", "00:52:10.390", r, 1)
    n.gw("gw-02", "00:52:10.400", "POST", "/api/v1/checkout", 502, 112, r, rt="0.260")
    charge_broken(n, P2, 7900, "cart-02", "00:52:20.080", "00:52:20.090", r, 2)
    n.gw("gw-01", "00:52:20.100", "POST", "/api/v1/checkout", 502, 112, r, rt="0.260", up="10.0.2.12:8080")
    # Recovered rid: 502 on gw-02, then 200 on gw-01.
    r = "e000000000000003"
    charge_broken(n, P2, 7900, "cart-02", "00:53:00.280", "00:53:00.290", r, 1)
    n.gw("gw-02", "00:53:00.300", "POST", "/api/v1/checkout", 502, 112, r, rt="0.260", up="10.0.2.12:8080")
    charge_ok(n, P1, 5300, "00:53:08.800", r, attempt=2)
    n.js("notify-01", "00:53:08.805", "info", "http", "receipt queued", 22047, rid=r, attempt=2,
         op="POST /v1/receipts", status=202, dur_ms=4.0)
    n.gw("gw-01", "00:53:09.000", "POST", "/api/v1/checkout", 200, 515, r)
    # Card declined: not ours.
    r = "d000000000000004"
    n.js(P2, "00:53:59.990", "warn", "http", "charge declined by issuer", 7900, rid=r, attempt=1,
         op="POST /charge", status=402, dur_ms=1500.0, err="issuer response 51 insufficient_funds",
         error_code="CARD_DECLINED")
    n.gw("gw-02", "00:54:00.000", "POST", "/api/v1/checkout", 402, 143, r, rt="1.530")
    # Failed rid 2: single attempt on gw-01, hour 00 -> gw-01.log.2.gz.
    r = "f000000000000002"
    charge_broken(n, P1, 5300, "cart-01", "00:55:00.180", "00:55:00.190", r, 1)
    n.gw("gw-01", "00:55:00.200", "POST", "/api/v1/checkout", 502, 112, r, rt="0.250")
    # Kill switch ends it.
    n.js(P1, "01:20:00.000", "info", "config", "config reloaded, payments.charge_v2=false", 5300)
    n.js(P2, "01:20:15.000", "info", "config", "config reloaded, payments.charge_v2=false", 7900)
    n.write(root)


def test_solver_on_hand_built_night(tmp_path):
    build(tmp_path / "logs")
    assert (tmp_path / "logs" / "gateway" / "gw-01.log.2.gz").exists()
    out = solve_night(tmp_path / "logs")
    notes = out.pop("notes")
    assert out == {"service": "payments", "version": "3.8.0", "start": "00:52", "failed_requests": 2}, notes
    assert notes["clock"]["gw-02"]["wrong_clock"] and abs(notes["clock"]["gw-02"]["offset_subtracted_s"] + 300) < 0.01
    assert notes["clock"]["gw-01"]["offset_subtracted_s"] == 0.0
    c = notes["counts"]
    assert (c["rids_with_any_5xx"], c["checkout_5xx_lines"], c["declined_rids"], c["gateway_unparsed"]) == (3, 4, 1, 0)
    assert solve_night(tmp_path)["service"] == "payments"  # parent dir of logs/ works too


def test_validator_leak_words_are_whole_words():
    from validate import LEAK_RE
    assert not LEAK_RE.search("checkout failed, payments failure; seedling trapdoor")
    assert [w.lower() for w in LEAK_RE.findall("Lures and an Incident, seed")] == ["lure", "incident", "seed"]
