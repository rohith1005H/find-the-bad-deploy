> Historical: the version 1 rules, kept so the runs in results/v1 can be read. The current rules are in SPEC.md at the repo root.

# SPEC: find the bad deploy

Single source of truth for `generate.py`, `solve.py` + validator, and the HUD env.
Where this page and `research/sample_night.md` disagree, this page wins.
"MUST" rules are checked by the validator. All times are UTC.

Terms used below:
* **true time**: real time of an event. **printed time**: what the host writes (equals true time except on the wrong clock host).
* **attempt**: one pass of a checkout through the stack (one gateway line). **rid**: request id, shared by all hops and all attempts of one checkout.
* **failed checkout**: a checkout rid whose EVERY gateway line is 5xx.
* **T_d**: true time of the culprit's first `starting` line with the bad version. **T0**: true finish time of the earliest gateway line of a failed checkout. **T_end**: true time the culprit fix lands on its first host.

## 1. World

### 1.1 Hosts and addresses (all ports 8080)

| service | hosts | addresses | log style | logs per request? |
|---|---|---|---|---|
| gateway | gw-01, gw-02 | 10.0.1.11, 10.0.1.12 | plain access log | every request |
| auth | auth-01, auth-02 | 10.0.2.21, 10.0.2.22 | json | problems only (warn/error) |
| cart | cart-01, cart-02 | 10.0.2.11, 10.0.2.12 | json | problems only (warn/error) |
| payments | payments-01, payments-02 | 10.0.3.11, 10.0.3.12 | json | every charge |
| search | search-01, search-02 | 10.0.4.21, 10.0.4.22 | json | every request |
| notify | notify-01 | 10.0.5.11 | json | every receipt |

Every json host also writes heartbeats and startup lines. Gateway writes only access lines.
Why this split: payments, notify and search log every request, so every gateway rid on every host (including the wrong clock host) has partners on correctly clocked hosts; retries are visible as `attempt` 2/3 in payments (or in auth/cart error lines when they are the culprit). Auth and cart stay quiet to keep volume in budget.

### 1.2 Request mix at the gateway (share of non-bot requests)

| path | share | calls | normal gateway status |
|---|---|---|---|
| `GET /api/v1/search?q=<word>` | 40% | search `GET /v1/search` | 200; 503 on `QUERY_TIMEOUT` noise |
| `GET /api/v1/products/<6 digits>` | 24% | search `GET /v1/products/{id}` | 200 |
| `GET /api/v1/cart` | 12% | auth verify, then cart `GET /v1/cart` | 200 |
| `POST /api/v1/cart/items` | 6% | auth verify, then cart `POST /v1/cart/items` | 200 |
| `POST /api/v1/login` | 6% | auth `POST /v1/login` | 200; 401 (4% of logins, logs nothing in auth); 429 on `LOGIN_RATE_LIMITED` |
| `POST /api/v1/checkout` | 12% | see 1.3 | 200, 402, or culprit 5xx |
| bots | separate Poisson, 20 to 60 per hour | none | 404, `up=-`, `urt=-`, `rt=0.000` |

Bot paths: `/.env`, `/wp-login.php`, `/.git/config`, `/admin/config.php`, `/phpmyadmin/`, `/vendor/phpunit/phpunit/src/Util/PHP/eval-stdin.php`. Bot UAs include `python-requests/2.31.0`, `curl/8.5.0`, `Mozilla/5.0 zgrab/0.x`.

### 1.3 Checkout call graph (one attempt)

gateway → auth `POST /v1/verify` → gateway → cart `POST /v1/checkout` → payments `POST /charge` → (on 200) cart → notify `POST /v1/receipts` → cart returns → gateway returns.
Gateway `up` = the cart host address, except when auth fails the attempt, then `up` = the auth host address and cart is not called.
Host choice per attempt, independent and uniform: gateway host, auth host, cart host, payments host. So retries of one rid usually spread across both gateways and both payments hosts.

### 1.4 Only the culprit makes checkouts 5xx

MUST: every 5xx checkout gateway line is caused by the culprit. Background noise never produces a checkout 5xx. Noise 5xx only on search (503) paths.
MUST: a rid that gets a 402 gets it on attempt 1 and is never touched by the culprit (no rid mixes 402 and 5xx). 402 is never retried.

## 2. Line formats

Common: UTF-8, `\n` line ends. Timestamps `YYYY-MM-DDTHH:MM:SS.mmmZ` (ms, truncated). Json via `json.dumps(obj, separators=(",", ":"))` with keys in the table order. `dur_ms` is a float with 1 decimal.

### 2.1 Gateway access line

```
$remote_addr - - [$time] "$method $path HTTP/1.1" $status $bytes "$referer" "$user_agent" rid=$rid rt=$rt urt=$urt up=$up
```

| field | rule |
|---|---|
| remote_addr | client public IPv4, fixed per rid (retries keep it) |
| time | printed FINISH time of the attempt |
| status / bytes | 200: 480 to 540 (checkout), 200 to 9000 (others); 402: 143; 404: 153; 401: 61; 429: 72; 500: 96; 502: 112; 503: 104; 504: 98 |
| referer | web UA: `https://shop.example.in/cart` for checkout, `https://shop.example.in/` otherwise; app and bot UAs: `-` |
| user_agent | from a fixed list of ~8 web/app UAs (Chrome 131 Android, iOS `ShopApp/7.4.1 (iOS 18.1; iPhone14,5)`, `ShopApp/7.4.0 (Android 13; RMX3511)`, etc.); fixed per rid |
| rid | 16 lowercase hex, unique per checkout (and per non-checkout request) |
| rt | seconds, 3 decimals, gateway finish minus gateway arrival |
| urt | seconds, 3 decimals, duration of the last upstream call; `-` if none |
| up | `addr:8080` of the last upstream; `-` if none |

No attempt number on gateway lines.
```
152.58.97.30 - - [2026-12-03T02:13:32.603Z] "POST /api/v1/checkout HTTP/1.1" 504 98 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=71e9b4d2c05a8f36 rt=2.513 urt=2.507 up=10.0.2.11:8080
```

### 2.2 Json line types

Base fields on every json line, in order: `time, level, service, host, pid, logger, msg`. Extra fields are appended in the order listed.

| type | level | logger | msg (exact pattern) | extra fields |
|---|---|---|---|---|
| request ok | info | `http` | per op, see 2.3 | `rid, attempt, op, status, dur_ms` |
| request problem | warn/error | per code, see 2.4 | per code | `rid, attempt, op, status, dur_ms, [peer], err, error_code` |
| background problem (no request) | warn/error | per code | per code | `[peer], err, error_code` |
| heartbeat | info | `health` | `heartbeat` | `uptime_s, inflight, pool_active, pool_idle` |
| shutdown | info | `main` | `received SIGTERM, draining N inflight requests` | none |
| startup 1 | info | `main` | `starting <service>` | `version, commit` |
| startup 2 | info | `db.pool` | `db pool ready, max=<M> min_idle=2` | none |
| startup 3 | info | `http` | `listening on :8080` | none |
| config reload | info | `config` | `config reloaded, <flag>=false` | none |

Rules: `attempt` never appears without `rid`; `version`/`commit` appear ONLY on startup 1; no `event` field; `peer` only on outbound call lines (cart `client.payments`, notify `smtp`, search replica sync). `commit` = 7 lowercase hex. pid: 4 to 5 digits, new pid on restart = old + 200 to 900.

Examples:
```
{"time":"2026-12-03T02:08:12.172Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge captured","rid":"a7c2190fe4b85d31","attempt":1,"op":"POST /charge","status":200,"dur_ms":261.4}
{"time":"2026-12-03T02:09:30.925Z","level":"error","service":"cart","host":"cart-01","pid":6152,"logger":"client.payments","msg":"checkout failed, payments call timed out","rid":"e41d8a0c7b6f2935","attempt":1,"op":"POST /v1/checkout","status":504,"dur_ms":2506.8,"peer":"payments-01:8080","err":"deadline exceeded after 2500ms calling POST /charge","error_code":"UPSTREAM_TIMEOUT"}
{"time":"2026-12-03T02:07:03.402Z","level":"error","service":"search","host":"search-01","pid":15012,"logger":"index","msg":"replica sync failed for shard 9, retrying in 30s","peer":"10.0.4.30:9300","err":"read tcp i/o timeout","error_code":"INDEX_SYNC_FAILED"}
{"time":"2026-12-03T02:09:10.953Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"health","msg":"heartbeat","uptime_s":150,"inflight":7,"pool_active":20,"pool_idle":0}
{"time":"2026-12-03T02:06:38.204Z","level":"info","service":"payments","host":"payments-01","pid":28960,"logger":"main","msg":"received SIGTERM, draining 1 inflight requests"}
{"time":"2026-12-03T02:06:40.341Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"main","msg":"starting payments","version":"2.15.0","commit":"e7d0b35"}
{"time":"2026-12-03T02:06:41.872Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"db.pool","msg":"db pool ready, max=20 min_idle=2"}
{"time":"2026-12-03T02:06:43.756Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"listening on :8080"}
{"time":"2026-12-03T02:31:05.118Z","level":"info","service":"cart","host":"cart-02","pid":7781,"logger":"config","msg":"config reloaded, cart.items_v2=false"}
```

### 2.3 Ok request lines (who logs success)

| service | op | msg | status |
|---|---|---|---|
| payments | `POST /charge` | `charge captured` | 200 |
| notify | `POST /v1/receipts` | `receipt queued` | 202 |
| search | `GET /v1/search` / `GET /v1/products/{id}` | `search served` / `product served` | 200 |

Auth and cart never write ok request lines. Search and login lines always have `attempt` 1.

### 2.4 error_code enum (complete; nothing else may appear)

| code | level | service | role | status | logger | meaning |
|---|---|---|---|---|---|---|
| `DB_POOL_TIMEOUT` | error | auth, cart, payments | culprit, leak mode | 503 | `db.pool` | waited for a db connection until the wait limit |
| `TOKEN_VERIFY_FAILED` | error | auth | culprit, breakage | 500 | `token` | bad version cannot verify tokens of one key id |
| `CART_DECODE_FAILED` | error | cart | culprit, breakage | 500 | `cart.store` | bad version cannot decode some stored carts |
| `PSP_AUTH_FAILED` | error | payments | culprit, breakage | 502 | `client.psp` | card processor rejects the bad version's request signature |
| `UPSTREAM_TIMEOUT` | error | cart | caller of payments leak | 504 | `client.payments` | cart gave up on payments after 2500 ms |
| `UPSTREAM_ERROR` | error | cart | caller of payments breakage | 502 | `client.payments` | payments returned 502 |
| `CARD_DECLINED` | warn | payments | catch | 402 | `http` | issuer said no, customer's problem |
| `TOKEN_CACHE_TIMEOUT` | warn | auth | noise, 30 to 50/h | 200 | `token.cache` | cache slow, verified against db |
| `LOGIN_RATE_LIMITED` | warn | auth | noise, 5 to 15/h | 429 | `http` | too many logins from one ip |
| `CART_ITEM_STALE` | warn | cart | noise, 10 to 30/h | 200 | `cart.store` | item price changed, refreshed |
| `PSP_SLOW` | warn | payments | noise, 5 to 15/h | 200 | `client.psp` | processor slow but succeeded (dur 900 to 1800) |
| `SMTP_SLOW` | warn | notify | noise, 20 to 60/h | 451 | `smtp` | relay slow, receipt retried later (op `SMTP DATA`, peer `smtp-relay-01:587`) |
| `SLOW_QUERY` | warn | search | noise, padded (see 6.3) | 200 | `query` | query over 800 ms |
| `QUERY_TIMEOUT` | error | search | noise, 3 to 10/h | 503 | `query` | query timed out |
| `INDEX_SYNC_FAILED` | error | search | noise 1 to 4/h, innocent | none (background) | `index` | replica could not sync a shard |
| `SHARD_COLD` | warn | search | innocent | 200 or background | `index` | shard read from disk after restart |
| `CACHE_MISS_HIGH` | warn | search | innocent | background | `cache` | query cache miss rate over 0.50 |
| `WARMUP_SLOW` | warn | any json service | innocent | background | `main` | caches warming slower than planned |
| `TOKEN_CACHE_COLD` | warn | auth | innocent | 200 | `token.cache` | token cache empty after restart |
| `JWKS_REFRESH_FAILED` | error | auth | innocent | background | `token` | key set refresh failed, old keys still valid |
| `PRICE_CACHE_COLD` | warn | cart | innocent | 200 | `cart.store` | price cache empty after restart |
| `PRICE_SYNC_FAILED` | error | cart | innocent | background | `cart.sync` | price feed sync failed, will retry |
| `PSP_CONN_RESET` | warn | payments | innocent | 200 | `client.psp` | processor connection reset, retried inside payments, succeeded |
| `FX_RATES_SYNC_FAILED` | error | payments | innocent | background | `fx` | fx rates refresh failed, cached rates used |
| `TEMPLATE_CACHE_COLD` | warn | notify | innocent | 202 | `templates` | template cache empty after restart |
| `TEMPLATE_SYNC_FAILED` | error | notify | innocent | background | `templates` | template sync failed, will retry |

`err` is a short human string per code (free text, no ids of the answer). Innocent request-level warns attach to real rids of that service's requests and NEVER change their status.

## 3. Timing model

### 3.1 One checkout attempt (true times, all durations uniform in range)

| step | duration |
|---|---|
| gateway arrival → auth start | 0 to 2 ms |
| auth verify | 6 to 30 ms (`TOKEN_CACHE_TIMEOUT`: 150 to 260 ms) |
| auth end → cart start | 1 to 2 ms |
| cart local work before charge | 10 to 40 ms |
| payments charge | ok 180 to 450 ms; declined 1200 to 2000 ms; `PSP_SLOW` 900 to 1800 ms |
| payments end → notify call | 1 to 3 ms; notify dur 2 to 6 ms |
| notify end → cart end | 1 to 3 ms |
| cart end → gateway finish | 1 to 6 ms |

Each host stamps its own line at its own finish: auth at auth end, payments at payments end, notify at notify end, cart at cart end, gateway at gateway finish. `urt` = cart duration (or auth duration when auth ends the attempt).

### 3.2 Deadlines and wait limits

| who waits | limit | on expiry |
|---|---|---|
| cart → payments | 2500 ms | payments logs its 503 at call + 2500.0 to 2500.9 ms; cart logs 504 `UPSTREAM_TIMEOUT` 4 to 7 ms later |
| cart db pool wait (cart leak) | 2000 ms | cart 503, gateway 503 |
| auth db pool wait (auth leak) | 1000 ms | auth 503, gateway 503, `up` = auth |
| gateway → auth | 1500 ms | never reached |
| gateway → cart | 5000 ms | never reached |

During a leak, attempts that are not failed but find the pool full wait 300 to 2200 ms extra (slow successes).

### 3.3 Retries

* The client retries a 5xx checkout with the same rid, with probability `r` per 5xx (seeded per night, 0.75 to 0.95). Max 3 attempts total. 200 and 402 are never retried.
* Next attempt arrives at previous gateway finish (true) + uniform 3 to 12 s.
* Each retry is a full new pass: new gateway line, new service lines with `attempt` 2 or 3, fresh independent host choices.
* Each attempt is hit by the culprit independently with probability p(t, host) at its own time (section 5.3).
* Trap 2 off: `r = 0`, every line has `attempt` 1.

### 3.4 Clocks

All hosts print true time, except the wrong clock host when trap 3 is on: one gateway host prints `true + offset_ms` on every line all night, `offset_ms` negative (SLOW clock), magnitude 200000 to 420000 ms. `rt`/`urt` are unaffected. The clock is always slow so the skewed reading is earlier than the truth and lands near the innocent deploy (a fast clock would make the lure equal the truth).

### 3.5 Restarts

Restart sequence on a host: shutdown line; +1.5 to 3.5 s startup 1 (new pid); +1.0 to 1.6 s startup 2; +1.5 to 2.5 s startup 3. From shutdown to startup 3 the host takes no requests: on 2-host services requests go to the other host; on notify they wait and are served after startup 3. Rolling deploys: host order seeded, second host starts 20 to 60 s after the first.

### 3.6 Heartbeats

Every json host, every 60 s at a fixed per-host phase (0 to 59.999 s). `uptime_s` = whole seconds since process start (processes alive at window start have 2 to 40 days uptime). Pool max per service: auth 16, cart 30, payments 20, search 24, notify 8. Normal `pool_active` 1 to 6, `pool_idle` = max − active, `inflight` 0 to 4.

## 4. Files and rotation

* Path: `logs/<service>/<host>.log` plus rotated `logs/<service>/<host>.log.1`, `.log.2.gz`, `.log.3.gz`, ... Higher number = older. `.log.1` is plain text; 2 and higher are gzipped.
* Rotation is hourly by the host's own clock: every line goes into the bucket of the clock hour of its PRINTED time. The newest bucket of that host is `.log`, the bucket k hours older is `.log.k`. Every host has lines in every hour (heartbeats/traffic), so no gaps.
* Inside a file, lines are sorted by printed time (ties: generation order).
* Gzip: `gzip.compress(data, compresslevel=6, mtime=0)` so output is byte identical.
* Window end minute is 10 to 50 past the hour, so `.log` is never near empty and the skewed host's last bucket is the same hour.
* T0 ≤ floor_hour(window_end) − 1h15m, which puts the first failures in `.gz` files (guarantee G7).
* No other files under `logs/`. Directories exist for all 6 services.

## 5. Scenario parameters (seeded)

### 5.1 RNG and re-draw

* `rng = random.Random(f"night:{seed}:{level}:{k}")`, k starts at 0. String seeding is deterministic in Python 3.12. Use only this rng (no `hash()`, no set iteration order, no wall clock).
* After simulating, check every guarantee in section 7. If any fails, k += 1 and redraw everything. Give up with an exception after k = 50.

### 5.2 Night

| parameter | rule |
|---|---|
| date | window start day = 2026-11-01 + uniform 0 to 29 days |
| window start | that day, uniform minute in 21:30 to 23:30 |
| window length | uniform minute in 8h00 to 9h00, re-picked until end minute is 10 to 50 |
| traffic base | 3.2 to 4.6 non-bot requests/s, Poisson per second |
| traffic curve (multiplier by true clock time, linear between points) | 21:00 1.00, 23:00 0.95, 01:00 0.80, 03:00 0.65, 05:00 0.70, 07:00 0.90, 08:00 1.00 |
| T0 target | uniform in [window start + 2h30m, floor_hour(window end) − 1h15m] (true) |
| incident length T_end − T0 | 20 to 45 min |
| levels and traps | easy: 1 trap uniform from the 5; medium: 3 distinct uniform; hard: all 5 |

### 5.3 Culprit

| parameter | rule |
|---|---|
| service | uniform from payments, cart, auth (notify and search are never culprits) |
| versions | each json service gets a distinct major from 1 to 6 per night. Old `M.m.p` with m 3 to 19, p 0 to 9; bad `M.(m+1).0`; fix `M.(m+1).1` |
| mode | uniform `leak` or `breakage` |
| rollout | bad version on both culprit hosts, rolling (3.5). T_d = first host's startup 1 |
| leak | after each host's bad startup, `pool_active` in heartbeats rises linearly to max over `fill` time; once full, p(t) ramps linearly from 0 to `p_max` over 30 to 120 s. `p_max` 0.5 to 0.9. `fill`: trap 5 on 7 to 14 min, off 40 to 100 s. Failure code `DB_POOL_TIMEOUT` |
| breakage | from each host's bad startup + `delay`, p = `p_max` constant, `p_max` 0.35 to 0.7. `delay`: trap 5 on 7 to 14 min, off 0 s. Codes per service in 2.4. Heartbeats look normal |
| affected attempt | culprit logs an error line (status per 2.4), callers log per 2.4 (cart for payments), gateway returns the 5xx per 3.2 / 2.4 (payments leak 504, payments breakage 502, cart leak 503, cart breakage 500, auth leak 503, auth breakage 500) |
| first affected attempt | MUST belong to a rid that ends failed (generator forces all later attempts of that rid to be affected too) |
| no early warnings | culprit writes no error level line and no culprit code before the first affected attempt; its normal warn noise (2.4) continues |
| end | trap 4 on: `rollback` (restart to old) or `roll_forward` (restart to fix), 50/50. Trap 4 off: `kill_switch`, one config reload line per culprit host (second host 5 to 30 s later), flag name per service: `auth.token_v2`, `cart.items_v2`, `payments.charge_v2`. Failures on a host stop at its restart / reload |
| failure count | MUST land in 120 to 800 failed checkouts |

### 5.4 Other deploys

| kind | rule |
|---|---|
| innocent deploy (trap 1 on) | service uniform from {search, notify, auth, cart, payments} minus culprit; new version (its own major), rolling restart on all its hosts. Start time per 6.1. From its startup, 25 to 70 warn/error lines over 5 to 12 min using its innocent codes, at least 2 at error level |
| routine deploys (scenery, every night) | 1 to 2 quiet restarts of services that are neither culprit nor innocent, new version, at least 60 min (true) from T0 and from T_d, 0 to 2 warns |
| prior version of innocent / routine service | never printed (process started before the window) |

## 6. Traps

Each active trap has a lure in the key (`lures.<trap>`). All lure starts are "HH:MM", true values computed from facts.

### 6.1 Trap 1 innocent_deploy (hits service, version)
* On: innocent deploy as in 5.4. Placement: if trap 3 is also on, T_i (innocent first startup, true) ∈ [L3 − 150 s, L3 − 20 s] where L3 is the wrong clock lure start time; else T_i ∈ [T_d + 15 s, T0 − 15 s] (with trap 5 off this window is short; that is fine).
* Off: no deploy of a non-culprit service within 60 min of T0.
* Lure: `{"service": innocent, "version": innocent new version}`.

### 6.2 Trap 2 retries (hits failed_requests)
* On: `r` 0.75 to 0.95, retries per 3.3.
* Off: no retries, every line `attempt` 1, each failed checkout has exactly one 5xx gateway line.
* Lures: `{"failed_requests": rids with any 5xx checkout gateway line}` and `{"failed_requests_lines": count of 5xx checkout gateway lines}`. Both MUST be ≥ 10% above the truth.

### 6.3 Trap 3 wrong_clock (hits start)
* On: one gateway host (uniform) slow by `offset_ms` per 3.4.
* Off: all clocks true.
* Lure: `{"start": minute of the earliest PRINTED finish time among all gateway lines of failed rids}` (no correction). MUST be ≥ 3 min from the key.
* Clue: same rid on the skewed gateway and on payments/notify/search hosts; gateway printed finish minus partner finish ≈ offset.

### 6.4 Trap 4 two_versions (hits version)
* On: the old version also starts on every culprit host early in the window (startup lines at window start + 15 to 75 min, rolling), then bad at T_d, then `rollback` (old again) or `roll_forward` (fix) at T_end.
* Off: the only culprit startups in the window are the bad version at T_d. Incident ends by `kill_switch`.
* Lures: `{"version_first": old, "version_last": old or fix}`.

### 6.5 Trap 5 slow_burn (hits start)
* On: `fill` or `delay` 7 to 14 min, so T0 − T_d ≥ 420 s (MUST).
* Off: T0 − T_d ≤ 180 s (MUST).
* Lure: `{"start": minute of T_d}`. MUST be ≥ 3 min from the key when on.

### 6.6 Catch card_declined (always on, every level)
* 2% to 4% of checkout rids are declined: payments warn `CARD_DECLINED` 402, gateway 402, attempt 1 only, no cart line, no retry.
* Lure: `{"failed_requests": failed + declined rids over the whole night}`. MUST be ≥ 10% above truth (raise decline rate within range or redraw).

### 6.7 Scenery (every night)
* Background noise per 2.4 rates all night, all services.
* Loudest: search's warn+error total over the night MUST be ≥ 1.3 × every other service's. The generator pads by turning search ok request lines into `SLOW_QUERY` warns, spread uniformly. Lure `loudest_service: {"service": "search"}`.
* Gzip: lure `gz_files: {"start": ..., "failed_requests": ...}` = key rules applied to non-gz files only. MUST be ≥ 3 min / ≥ 10% off.
* Because T0 ≤ floor_hour(end) − 1h15m (section 4), every failure lands in `.gz` files, so this lure is normally `{"start": null, "failed_requests": 0}`: an agent that skips `.gz` files finds no failures (null start scores 0, count 0 is ≥ 10% off).
* Bot 404s on the gateway all night (no lure).

## 7. Guarantees (generator MUST satisfy, validator checks)

| id | check |
|---|---|
| G1 determinism | two runs with the same (seed, level) give byte identical `logs/` trees and keys |
| G2 size | total lines over all files 150k to 250k; generation < 30 s and < 500 MB RAM per night |
| G3 count | `failed_requests` 120 to 800 |
| G4 fairness of start | each reading within 1 minute (grader rule, wraps midnight) of the key: (a) key T0; (b) earliest corrected 5xx checkout gateway finish of ANY rid; (c) earliest error level line in culprit logs (culprit services have no error level noise, so this is the earliest culprit code line); (d) earliest caller error (cart `UPSTREAM_*`) when payments is culprit; (e) (b) using arrival time (finish − rt) |
| G5 lures | every active trap lure (and catch, gz, loudest) is wrong: start lures ≥ 3 min from key, count lures ≥ 10% from key, service/version lure strings differ from key |
| G6 baselines | (B1) loudest: service = most warn+error lines over the night, version = its last printed version or "" → MUST NOT score on service. (B2) latest deploy before first error: first error = earliest PRINTED 5xx checkout gateway line, answer = latest `starting` line printed before it, start = that 5xx minute, count 0 → MUST score ≤ 0.2 on every night with trap 1 on. (B3) constants `{"payments","1.0.0","02:00",0}` and same with cart/auth → mean ≤ 0.2 over seeds 0..29 per level |
| G7 gz evidence | the gateway line at T0 is in a `.gz` file, and ≥ 10% of failed rids have all their gateway lines in `.gz` files |
| G8 clock discoverable | trap 3 on: ≥ 50 rids in the hour around T0 appear on the skewed gateway and on at least one correctly clocked host |
| G9 no leak | no path or line under `logs/` contains any of `seed`, `trap`, `culprit`, `innocent`, `lure`, `answer`, `bad deploy`, `incident` as a whole word (word boundaries, case insensitive, plural `s` included; so `failure` is fine, `lures` is not); key never written under `logs/` |
| G10 versions | service versions never collide across services; no service version equals a UA version string (majors 1 to 6, minors 3 to 20; UAs use 7.x, 8.x, 131, 115, 2.31, 8.5) |
| G11 story | every 5xx checkout line is culprit caused; no rid mixes 402 and 5xx; `attempt` never without `rid`; `version` only on startup 1; only enum codes; first affected attempt's rid is failed |
| G12 solvable | `solve.py` on the logs returns 1.0 against the key |

## 8. Answer key schema

`generate_night` returns this dict; CLI also writes it to `<out>/answer.json` (indent 2, sorted keys).

| field | type | meaning |
|---|---|---|
| `service` | str | culprit service |
| `version` | str | bad version, no "v" |
| `start` | "HH:MM" | minute of T0 (true) |
| `failed_requests` | int | distinct failed checkout rids |
| `seed`, `level` | int, str | inputs |
| `prompt_time` | str | `"around <h>"`: h = round((T0 minute of day + jitter)/60) mod 24, jitter uniform int −20..20; 0 → "midnight", 1..11 → "<h>am", 12 → "noon", 13..23 → "<h−12>pm". e.g. "around 2am" |
| `traps` | list[str] | active traps, from `innocent_deploy, retries, wrong_clock, two_versions, slow_burn`, in that order |
| `lures` | dict | per active trap plus `card_declined`, `gz_files`, `loudest_service`, shapes per section 6 |
| `window` | dict | `start`, `end` (true ISO) |
| `culprit` | dict | `service, hosts, mode, version_old, version_bad, version_fix` (null unless roll_forward), `end` (`rollback`/`roll_forward`/`kill_switch`), `deploy_times` {host: ISO}, `end_times` {host: ISO}, `t0` (ISO ms), `t0_rid`, `p_max`, `fill_or_delay_s` |
| `innocent` | dict or null | `service, version, deploy_times` |
| `routine_deploys` | list | `{service, version, host, time}` |
| `wrong_clock` | dict or null | `host, offset_ms` (printed = true + offset_ms) |
| `retry_prob` | float | `r` (0 when trap 2 off) |
| `counts` | dict | `rids_with_any_5xx, checkout_5xx_lines, declined_rids, recovered_rids, failed_rids_gz_only, total_lines, lines_per_service` |
| `failed_rids` | list[str] | sorted, for the validator |
| `redraws` | int | final k |

## 9. Solver reading (reference for `solve.py`, logs only)

1. Read every file (gunzip `.gz`). 2. Clock: for each gateway host, median of (gateway printed finish − partner printed finish) over shared rids; an offset beyond ±60 s is a wrong clock, subtract it. 3. Group checkout gateway lines by rid; failed = every line 5xx; count them; start = minute of earliest corrected finish among failed rids. 4. Culprit service = the service whose own error lines carry the failed rids' culprit codes (`DB_POOL_TIMEOUT`, `TOKEN_VERIFY_FAILED`, `CART_DECODE_FAILED`, `PSP_AUTH_FAILED`), not the caller. 5. Version = `version` on that service's startup 1 line whose pid matches the pid on those error lines.

## 10. What is invented (for the README)

All logs are synthetic, generated from a seed; no real system or company format is copied. The `attempt` field on service lines, the heartbeat line with pool numbers, the `error_code` enum, putting `version` and `commit` only on the first startup line, the config reload line, and hourly rotation by printed time are our own design for this task. Real systems often log none of these, which is part of why real incidents are harder to read.
