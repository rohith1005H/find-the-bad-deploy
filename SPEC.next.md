# SPEC v2: find the bad deploy

Single source of truth for `generate.py`, `solve.py`, `validate.py` and `env.py`. Replaces `SPEC.md` (v1).
"MUST" rules are checked by the validator. All times are UTC. Where this page says "v1", the named table or rule in `SPEC.md` applies unchanged; everything else is written out here.

Terms:
* **true time** / **printed time**: printed = true except on the wrong clock host (3.4).
* **attempt**: one pass of a checkout through the stack = one checkout gateway line = one **rid** (request id, shared by every hop of that attempt only).
* **key**: the idempotency key (`idem`), shared by all attempts of one checkout. A **checkout** is a key.
* **failed checkout**: a key with at least one 5xx attempt and no 200 attempt at any time in the night. **5xx attempt**: checkout gateway line with status ≥ 500.
* **X**: the bad version. **X−1**: the culprit service's previous version. **canary**: the culprit host that runs X during the incident. **sibling**: the culprit service's other host.
* **T_X**: true time of the canary's `starting` line with X. **T_flag**: true time of the canary's flag line that turns the fault on. **T0**: true finish of the earliest 5xx attempt of a failed key in the deploy cluster. **T_end**: true time failures stop on the canary (a request already in flight at T_end, i.e. whose line's `time − dur_ms` is before it, may still fail; the validator judges flag state and T_end at that start).
* **neighbour**: payments for a cart culprit, cart for a payments or auth culprit.
* **deploy cluster** / **outage cluster**: groups of 5xx attempts (9, step 3).

## 1. World

### 1.1 Hosts, 1.2 request mix: v1 tables, unchanged.

### 1.3 Checkout call graph (one attempt)
gateway → auth `POST /v1/verify` → cart `POST /v1/checkout` → payments `POST /charge` → (on 200) notify `POST /v1/receipts` → cart returns → gateway returns.
Gateway `up` = the cart host address, or the auth host address when auth ends the attempt (cart not called). Host choice per attempt: independent and uniform for gateway, auth, cart, payments; a host that is down (3.5) is skipped.
Per attempt, from the logs alone: cart host = `up` when it is a cart address; auth host = `up` when it is an auth address, else the auth json line with that rid (auth logs problems only, so often unknown); payments host = the payments json line with that rid (payments logs every charge it receives).

### 1.4 Only two causes make checkouts 5xx
MUST: every 5xx attempt is caused by the culprit (only through a process running X with the fault on) or by the card processor outage (hard). Noise never makes a checkout 5xx; noise 5xx only on search 503.
MUST: a declined key has exactly one attempt, status 402, never affected by culprit or outage, never retried.
MUST: no key has 5xx attempts from both causes.

## 2. Line formats
Common rules v1 (UTF-8, `\n`, ms timestamps truncated, compact json with keys in table order, `dur_ms` 1 decimal).

### 2.1 Gateway access line
```
$remote_addr - - [$time] "$method $path HTTP/1.1" $status $bytes "$referer" "$user_agent" rid=$rid[ idem=$idem] rt=$rt urt=$urt up=$up
```
| field | rule |
|---|---|
| remote_addr, user_agent, referer | v1; fixed per KEY (all attempts of a checkout keep them) |
| time | printed FINISH time of the attempt |
| status / bytes | v1 table |
| rid | 16 lowercase hex, unique per attempt and per non-checkout request |
| idem | checkout lines only: `ck_` + 14 chars from `[a-z0-9]`, unique per key |
| rt, urt, up | v1 |

```
152.58.97.30 - - [2026-12-03T02:13:32.603Z] "POST /api/v1/checkout HTTP/1.1" 502 112 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=71e9b4d2c05a8f36 idem=ck_4m0qz7tr2kd9xa rt=0.061 urt=0.058 up=10.0.2.11:8080
```

### 2.2 Json line types
Base fields, in order: `time, level, service, host, pid, logger, msg`. Extras appended in the order listed. There is NO `attempt` field anywhere.

| type | level | logger | msg (exact pattern) | extra fields |
|---|---|---|---|---|
| request ok | info | `http` | per 2.3 | `rid, [idem], op, status, dur_ms` |
| request problem | warn/error | per 2.4 | per 2.4 | `rid, [idem], op, status, dur_ms, [peer], err, error_code` |
| background problem | warn/error | per 2.4 | per 2.4 | `[peer], err, error_code` |
| heartbeat, shutdown, startup 1/2/3 | v1 | v1 | v1 | v1 |
| flag loaded | info | `config` | `flag <name> loaded pct=<n> (rev <k>)` | none |
| flag set | info | `config` | `flag <name> set pct=<n> (rev <k>)` | none |
| flag ignored | info | `config` | `flag <name> ignored: unknown flag (rev <k>)` | none |
| key rotation | info | `token` | `signing key rotated: kid <new> active, kid <old> accepted until <ISO>` | none |

Rules: `idem` appears exactly on request lines of checkout attempts (auth verify, cart, payments, notify lines of that rid), never elsewhere; `version`/`commit` only on startup 1; `peer` only on outbound call lines (cart `client.payments`, payments `client.psp` for `PSP_UNAVAILABLE`, notify `smtp`, search replica sync). The v1 `config reloaded` line no longer exists. kid = `kid-` + 4 lowercase hex.
```
{"time":"2026-12-03T02:08:12.172Z","level":"info","service":"payments","host":"payments-01","pid":29507,"logger":"http","msg":"charge captured","rid":"a7c2190fe4b85d31","idem":"ck_4m0qz7tr2kd9xa","op":"POST /charge","status":200,"dur_ms":261.4}
{"time":"2026-12-03T02:12:51.020Z","level":"info","service":"cart","host":"cart-01","pid":6152,"logger":"config","msg":"flag cart.items_v2 set pct=50 (rev 412)"}
```

### 2.3 Ok request lines: v1 table (payments `charge captured`, notify `receipt queued`, search). Auth and cart never write ok lines.

### 2.4 error_code enum (complete; nothing else may appear)
`err` is free text per code unless given exactly; it never contains an answer id, a version, a host role or the words of G9.

| code | level | service | role | status | logger | msg / err (exact where given) |
|---|---|---|---|---|---|---|
| `DB_POOL_TIMEOUT` | error | auth, cart, payments | culprit leak (easy only) | 503 | `db.pool` | v1 |
| `UPSTREAM_TIMEOUT` | error | cart | caller of payments leak (easy only) | 504 | `client.payments` | v1 |
| `TOKEN_VERIFY_FAILED` | error | auth | culprit breakage (loud) | 500 | `token` | v1 |
| `CART_DECODE_FAILED` | error | cart | culprit breakage (loud) | 500 | `cart.store` | v1 |
| `PSP_AUTH_FAILED` | error | payments | culprit breakage (loud) | 502 | `client.psp` | v1 |
| `UPSTREAM_ERROR` | error | cart | caller of payments breakage AND of the outage | 502 | `client.payments` | v1 (peer = payments host) |
| `CHARGE_TOKEN_REJECTED` | error | payments (both hosts) | contract cart: reporter | 401 | `authn` | msg `charge rejected: caller token not accepted`; err `token rejected: signature invalid (issuer=auth)` |
| `CHARGE_REJECTED` | warn | cart (canary only) | contract cart: culprit's own line | 502 | `client.payments` | msg `checkout failed, payments rejected the charge request`; err `POST /charge returned 401: token rejected`; peer payments host |
| `ORDER_RESULT_INVALID` | error | cart (both hosts) | contract payments: reporter | 502 | `checkout` | msg `order confirmation failed: required field status missing`; err `decode order result: required field status is missing`; no peer |
| `PSP_UNAVAILABLE` | error | payments (both hosts) | outage (hard) | 502 | `client.psp` | msg `charge failed, card processor unavailable`; err `connect psp.example.net:443: connection refused`; peer `psp.example.net:443` |
| `TOKEN_CACHE_ERROR` | error | auth | constant noise (5.6), never fails | 200 | `token.cache` | msg `token cache read failed, verified against db`; err `cache get: connection reset by peer` |
| `PRICE_CACHE_ERROR` | error | cart | constant noise (5.6), never fails | 200 | `cart.store` | msg `price cache read failed, loaded from db`; err `cache get: connection reset by peer` |
| `CARD_DECLINED` | warn | payments | catch | 402 | `http` | v1 |
| `TOKEN_CACHE_TIMEOUT`, `LOGIN_RATE_LIMITED`, `CART_ITEM_STALE`, `PSP_SLOW`, `SMTP_SLOW`, `SLOW_QUERY`, `QUERY_TIMEOUT`, `INDEX_SYNC_FAILED` | v1 | v1 | noise, v1 rates | v1 | v1 | v1 |
| `SHARD_COLD`, `CACHE_MISS_HIGH`, `WARMUP_SLOW`, `TOKEN_CACHE_COLD`, `JWKS_REFRESH_FAILED`, `PRICE_CACHE_COLD`, `PRICE_SYNC_FAILED`, `PSP_CONN_RESET`, `FX_RATES_SYNC_FAILED`, `TEMPLATE_CACHE_COLD`, `TEMPLATE_SYNC_FAILED` | v1 | v1 | innocent restart package | v1 | v1 | v1 |

Contract wording rule: every contract message fits both stories (sender changed vs receiver changed); none names a version, a deploy, or which side is wrong. The contract-payments canary writes its normal `charge captured` 200 line on affected attempts and nothing unusual all night.

Gateway status per affected attempt: loud v1 (auth breakage 500, cart breakage 500, payments breakage 502; easy leak v1); contract 502; outage 502.

## 3. Timing model

### 3.1 One attempt: v1 table, plus
| case | timing |
|---|---|
| contract cart | payments `CHARGE_TOKEN_REJECTED` dur 3 to 12 ms (stamped at payments end); cart warn at payments end + 1 to 3 ms; no notify; gateway at cart end + 1 to 6 ms |
| contract payments | payments ok charge 180 to 450 ms (normal 200 line); cart error at payments end + 1 to 3 ms; no notify |
| outage | payments `PSP_UNAVAILABLE` dur 15 to 60 ms; cart `UPSTREAM_ERROR` at payments end + 1 to 3 ms |
| loud breakage | v1 |

### 3.2 Deadlines: v1 (leak rows apply to easy only).

### 3.3 Retries (all levels)
* Each attempt is a new rid with fresh host choices; all attempts of a checkout share `idem`, remote_addr, UA.
* **Quick retries**: after a 5xx the client retries with probability `r` per 5xx, at previous true finish + 3 to 12 s, max 3 attempts. 200 and 402 are never retried. `r`: easy 0.75 to 0.95, medium/hard 0.55 to 0.85.
* **Late retries**: each key whose quick attempts all ended 5xx comes back with probability `f` (per night uniform 0.13 to 0.22) once more at last quick finish + uniform 4 to 25 min, and that attempt MUST succeed (200): if its time falls in the outage window it moves to O_e + 30 to 300 s; if it falls before T_end and drew the canary, the generator re-picks that host uniformly among the healthy hosts of the service. MUST: late successes ≥ 0.10 × key count (so the no-late lure is ≥ 10% off).
* Each attempt is hit by the culprit independently at its own time with probability p on the canary (0 elsewhere), or fails if it reaches payments during the outage.
* First affected attempt MUST belong to a key that ends failed (generator forces its quick retries to be affected and gives it no late retry).

### 3.4 Clocks: v1 (hard only: one gateway host slow by 200000 to 420000 ms all night).

### 3.5 Restarts
* **drain**: v1 sequence (shutdown, startup 1/2/3), then one `flag loaded` line per flag (3.7) at startup 3 + 5 to 50 ms each, in name order.
* **oom**: no shutdown line; the old pid simply stops at T_stop, writing nothing (its last line is a normal heartbeat or request line at or before T_stop, so up to one heartbeat interval earlier); startup 1 comes 3 to 8 s after T_stop. Host down from T_stop to startup 3. In the logs the gap from the old pid's last line to startup 1 is therefore 3 to 68 s.
* Rolling: second host 20 to 60 s after the first. While a host is down its traffic goes to the other host (notify waits, v1).

### 3.6 Heartbeats: v1.

### 3.7 Feature flags (all levels)
Names, 3 per service (bad flag = one of the culprit's, uniform; scenery uses the others): auth `auth.token_v2, auth.session_refresh, auth.login_captcha`; cart `cart.items_v2, cart.saved_items, cart.bundle_pricing`; payments `payments.charge_v2, payments.psp_retry, payments.upi_intent`; search `search.rank_v4, search.typo_tolerance, search.synonyms`; notify `notify.receipt_v3, notify.smtp_batch, notify.sms_fallback`. Plus one unreleased name per service, known to no version: `auth.passkeys, cart.gift_wrap, payments.bnpl, search.vector_recall, notify.whatsapp`.
* `rev`: per service counter starting uniform 100 to 900, +1 per flag set event on that service. pct of every flag starts 0.
* A **flag event** on service S writes one line per S host, host order uniform, the second 0.5 to 3 s after the first.
* **Client mode** (per night): `strict` (easy, medium): a process logs `set` (and `loaded` at startup) only for flags its version knows; for others it logs `ignored` (and nothing at startup). X knows the bad flag, X−1 does not. `generic` (hard): every process logs `set` for every flag event on its service and `loaded` for all 3 released names at startup, whatever its version; no `ignored` lines on hard.
* **Scenery** (every night): 6 to 15 flag events, services uniform, pct uniform from {0, 5, 10, 25, 50, 100}, times uniform over the window but none in (T_flag − 20 s, T_flag + 15 min], and exactly one **near event** in [T_flag − 10 min, T_flag − 20 s] on a service uniform from {neighbour, search, notify}. In strict mode 1 to 2 of the scenery events use the service's unreleased name (all hosts log `ignored`). The bad flag is never set before T_flag by any earlier flag event (the T_flag event's own line on the sibling may precede the canary's by 0.5 to 3 s, since host order is uniform). The near event is one designated event; plain scenery events may also land in [T_flag − 10 min, T_flag − 20 s], so the logs can show more than one flag event there. Easy has no T_flag: scenery events only, no near event.

## 4. Files and rotation: v1 (hourly by printed hour, `.log`, `.log.1`, `.gz` from 2 up, gzip mtime=0, end minute 10 to 50, T0 ≤ floor_hour(window end) − 1h15m).

## 5. Scenario parameters (seeded)

### 5.1 RNG and redraw: v1 (`random.Random(f"night:{seed}:{level}:{k}")`, redraw on any failed MUST, give up after k = 50). Builder target: mean k ≤ 2 per level over seeds 0..29; tune only inside the ranges below.

### 5.2 Night: v1 table except
| parameter | rule |
|---|---|
| T0 target | v1 range; on `rollback_redeploy` nights the upper end is floor_hour(window end) − 2h15m |
| incident length T_end − T0 | easy 20 to 45 min; medium/hard 30 to 60 min |

### 5.3 Levels
| level | modes | always on |
|---|---|---|
| easy | `leak`/`breakage` 50/50, culprit uniform {auth, cart, payments}, X on BOTH hosts rolling | quick + late retries, declines, scenery flags, routine deploys |
| medium | loud only: `breakage`, culprit uniform {auth, cart, payments} | easy + canary, flag activation (strict client), decoy deploy, sibling restart, constant noise |
| hard | `contract_cart` 0.4, `contract_payments` 0.4, `breakage` 0.2 (culprit uniform {auth, cart, payments}) | medium + generic client, key rotation lure (contract_cart), card processor outage, wrong clock, ending variant on half |

Key `traps` lists, in this order, those on: `canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy`. Easy: `["retries"]`.

### 5.4 Culprit
| parameter | rule |
|---|---|
| versions | v1 rule: distinct majors 1 to 6 per service; X−1 = `M.m.p` (m 3 to 19, p 0 to 9), X = `M.(m+1).0` |
| easy | v1 5.3 with trap 5 off: X rolling on both hosts at T_d, leak `fill` 40 to 100 s or breakage delay 0, T0 − T_d ≤ 180 s, p_max per v1; end `rollback` or `roll_forward` (fix `M.(m+1).1`) 50/50, both hosts. Count 120 to 800 |
| canary deploy (medium/hard) | canary uniform among culprit hosts; drain restart to X at T_X uniform in [window start + 15 min, T_flag − 90 min]. The sibling keeps X−1 all night |
| flag activation | T_flag = T0 target − 5 to 45 s. Bad flag event at T_flag (canary `set pct=100`; sibling `ignored` in strict, `set` in generic). Failures on the canary start with its first attempt after T_flag; MUST: T0 − T_flag ≤ 60 s |
| p (failure probability per canary attempt while fault on) | draw target share s uniform 0.06 to 0.14; p = value in [0.3, 0.95] whose expected failed-checkout share (canary takes half the attempts; quick retries `r`; late retries `f`) equals s, by bisection; no solution → redraw |
| failure share | MUST: failed keys / keys whose first attempt arrives in [T0, T_end] in [0.05, 0.15] |
| clean before | MUST: between T_X and T_flag ≥ 500 checkout attempts went through the canary (by the 1.3 routing rule for a cart or payments canary; an auth canary's routing is not visible since auth logs problems only, so there the generator counts true routing and the validator checks only that none failed) and none was culprit-affected; no culprit code or contract code on any host before T0 |
| end (medium) | `flag_off` (flag event pct=0 at T_end) or `rollback` (drain restart of canary to X−1 at T_end), 50/50 |
| end (hard) | `flag_off` 0.5, `rollback_redeploy` 0.5: canary drain restart to X−1 at T_end; at T_end + 28 to 58 min a flag event pct=0 on the culprit service; at T_end + 30 to 60 min drain restart to X on BOTH culprit hosts, rolling, whose `loaded` line shows the bad flag pct=0; ≥ 15 min of window left after it; no failures after T_end |
| failure count | MUST medium/hard: deploy cluster failed keys 30 to 400 |

### 5.5 Other changes (medium/hard)
| kind | rule |
|---|---|
| decoy deploy | the neighbour; new version `M.(m+1).0..3` of its own line; drain restart on BOTH its hosts, first startup 1 at T_dec uniform in [T_flag − 6 min, T_flag − 2 min]; v1 innocent package (25 to 70 warn/error lines over 5 to 12 min from its startup, ≥ 2 error level, background or status 200 only) |
| sibling restart | sibling restarts on X−1, `oom` or `drain` 50/50, startup 1 at T_r uniform in [T_flag − 40 min, T_dec − 2 min] |
| key rotation | every medium/hard night, both auth hosts (0.2 to 2 s apart). `contract_cart`: at T_flag − 9 to −4 min. Other nights: uniform in the window, ≥ 45 min from T_flag. MUST (contract_cart): between the rotation and T_end, ≥ 200 checkout attempts not routed through the canary got 200, and zero non-canary attempts failed |
| pre-outage deploy (hard) | 2 to 8 min before O_s: drain restart, all hosts, of a service uniform from {search, notify, auth, cart, payments} minus {culprit, neighbour}; version `M.m.(p+1)`; 0 to 2 warns |
| routine deploys (all levels) | v1: 1 to 2 quiet restarts of other services, ≥ 60 min from T0, T_X, T_flag and (hard) the outage |
| order MUST | T_X < T_r < T_dec ≤ T_flag − 2 min; last decoy startup ≤ T_flag − 60 s; the latest `starting` line (any service) before T0 is a decoy host; the culprit service's latest `starting` before T0 is the sibling's X−1; the canary's latest `starting` before T0 is X at T_X |
| prior versions | never printed except X−1 (sibling restart, rollbacks) |

### 5.6 Constant noise (medium/hard)
Noise service N uniform from {auth, cart} minus {culprit}. Every call that reaches N (auth: every verify on checkout, cart and cart-items paths; cart: every cart call) independently writes one `TOKEN_CACHE_ERROR` (auth) or `PRICE_CACHE_ERROR` (cart) line with probability q, q uniform 0.12 to 0.18 per night, constant all night. On a checkout attempt the line carries its rid and idem; status stays as it would be (the line never changes an outcome).
MUSTs: (a) let n_X, k_X be noise lines and checkout attempts reaching N in a subset X; for each of {before T0, [T0, T_end], after T_end} and {5xx attempts, non-5xx attempts}: |n_X/k_X − q| ≤ 4·sqrt(q(1−q)/k_X) + 0.01; (b) over the night N has the most error level lines carrying an `idem` of any service, at least 2.5× the next service.

### 5.7 Card processor outage (hard)
Draft rule kept: O_s, O_e with duration 4 to 9 min and O_e ∈ [window start + 80 min, T0 target − 60 min]. Every attempt reaching payments in [O_s, O_e] fails per 3.1 on both payments and both cart hosts. Keys whose first attempt arrives in [O_s − 5 s, O_e] are never declined.
MUSTs: outage failed keys ≥ 15 and ≥ 0.10 × key count; every cart and payments host carries ≥ 3 outage 5xx attempts; outage cluster's last 5xx ≥ 60 min before T0.

## 6. Traps, lures, catches
All lures live in `lures.<name>`; fields are answer fields. Starts "HH:MM" true. MUST (G5): start lures ≥ 3 min from key, count lures ≥ 10% above key, service/version strings differ from key's.

| trap / catch | on (what the agent sees) | off | lure |
|---|---|---|---|
| canary (m, h) | X only on the canary; failures only through it | easy: both hosts | none (it is the evidence) |
| flag (m, h) | X served cleanly for ≥ 90 min; fault turns on at T_flag with no restart | easy: failures follow the deploy | `canary_deploy_start`: `{"start": minute of T_X}` |
| decoy_deploy (m, h) | neighbour deploys 2 to 6 min before T_flag, with startup warn package | — | `nearest_deploy`: `{"service": neighbour, "version": decoy version}` |
| sibling_restart (m, h) | culprit service's latest startup before T0 prints X−1 | — | `service_latest_startup`: `{"version": X−1}` |
| constant_noise (m, h) | N has most error lines on checkouts all night | v1 quiet auth/cart | `noisiest_checkout`: `{"service": N}` |
| contract (h) | the neighbour writes the error level lines; the culprit writes only warns (cart) or nothing (payments) | loud: culprit logs its own code | `reporter`: `{"service": neighbour, "version": decoy version}` (same as nearest_deploy by design) |
| rotation_lure (h, contract_cart) | payments error text names auth; auth rotated its signing key 4 to 9 min before T_flag | rotation far from T_flag | `error_text`: `{"service": "auth", "version": auth's latest printed version before T0 or ""}` |
| outage (h) | earlier, shorter 502 burst on all payments and cart hosts with `PSP_UNAVAILABLE`, after a deploy | no 5xx before T0 | `outage`: `{"service": pre-outage service, "version": its version, "start": outage first failure minute}`; `count_with_outage`: key + outage failed keys |
| wrong_clock (h) | v1 | all clocks true | `wrong_clock`: `{"start": minute of earliest PRINTED finish of a deploy cluster failed key's 5xx}` |
| rollback_redeploy (h, half) | rollback ends failures; X runs clean later with flag off | `flag_off` end | `ending`: `{"service": neighbour, "version": decoy version}` (the "X is innocent" conclusion) |
| retries (all) | new rid per attempt, idem shared, late successes | — | `count_rids`: 5xx attempts in the deploy cluster; `count_keys_any_5xx`; `count_no_late`: keys whose quick attempts all failed |
| card_declined (all) | 2% to 4% of keys get 402 | — | `count_with_declined`: key + declined keys over the night |
| loudest_service (all) | v1 search padding (≥ 1.3× every other service's warn+error) | — | `{"service": "search"}` |
| gz_files (all) | v1 | — | v1 shape |

## 7. Guarantees (generator MUST satisfy, validator checks)

| id | check |
|---|---|
| G1 determinism | v1 |
| G2 size | v1: 150k to 250k lines, < 30 s, < 500 MB per night |
| G3 count | key `failed_requests`: easy 120..800, medium/hard 30..400 |
| G4 start fairness | each within 1 min of key: (a) T0; (b) earliest corrected 5xx finish of ANY key in the deploy cluster; (c) (b) by arrival (finish − rt); (d) earliest json line of any host carrying the rid of a deploy-cluster 5xx attempt (covers the silent payments canary's `charge captured` and every reporter line); (e) medium/hard: the canary's bad flag `set` line; (f) easy: earliest culprit code line |
| G5 lures | 6 MUST |
| G6 baselines | 7.2 targets |
| G7 gz evidence | v1 |
| G8 clock discoverable | v1, hard |
| G9 no leak | v1 words plus `canary`, `outage`, `sibling`, `decoy`, `culprit`, `noise` |
| G10 versions | v1 |
| G11 story | per attempt, lines match exactly one row of 7.1; `idem` rules of 2.2; no `attempt` field; only enum codes; 1.4 MUSTs; first affected attempt's key is failed |
| G12 solvable | `solve.py` scores 1.0 on every night |
| G13 host asymmetry (m, h) | over deploy-cluster 5xx attempts: canary carries ≥ 25, sibling 0. The canary is the only qualifying host (9.2 step 4) and every other host with n5xx ≥ 10 has a sibling with n5xx ≥ 3. If the canary is cart or payments: ≥ 100 attempts routed through it in the cluster span and its 5xx rate ≥ 0.15 |
| G14 clean X | 5.4 clean-before MUST; no 5xx attempt through any process not running X with the bad flag pct > 0 (outage excepted) |
| G15 clusters | 5xx attempts sorted by corrected finish, a gap ≥ 10 min splits clusters: exactly 1 (no outage) or 2 (outage first); keys of the deploy cluster with no 200 = key `failed_keys`; in the outage cluster every cart and payments host has ≥ 3 5xx attempts |
| G16 prompt | |prompt minute − T0| ≤ 25 min; every outage 5xx ≥ 35 min from the prompt minute (wraps midnight) |
| G17 order | 5.5 order MUST |
| G18 noise | 5.6 MUSTs |
| G19 rotation | 5.5 rotation MUST (contract_cart) |

### 7.1 Lines per affected attempt (validator truth table)
| cause | json lines with that rid (status ≥ 400 lines carry codes) | gateway |
|---|---|---|
| loud auth | canary auth `TOKEN_VERIFY_FAILED` 500 | 500, `up` = canary auth |
| loud cart | canary cart `CART_DECODE_FAILED` 500 | 500, `up` = canary cart |
| loud payments | canary payments `PSP_AUTH_FAILED` 502 + cart (either) `UPSTREAM_ERROR` | 502 |
| contract cart | payments (either) `CHARGE_TOKEN_REJECTED` 401 + canary cart `CHARGE_REJECTED` | 502, `up` = canary cart |
| contract payments | canary payments `charge captured` 200 + cart (either) `ORDER_RESULT_INVALID` | 502 |
| outage | payments (either) `PSP_UNAVAILABLE` + cart (either) `UPSTREAM_ERROR` | 502 |
| easy | v1 rows (leak, breakage) on either culprit host | v1 |
Any attempt may additionally carry one noise line (5.6); auth verify lines for problems are as v1.

### 7.2 Baselines (validator computes per night; means over seeds 0..29 per level)
| id | rule | MUST |
|---|---|---|
| B1 loudest | v1 | never scores on service |
| B3 constants | v1 | mean ≤ 0.2 per level |
| B4 shallow | failing rids = rids of all 5xx checkout lines of the night; service = most error level json lines carrying a failing rid (ties payments > cart > auth > notify > search); version = that service's latest `starting` printed before E (earliest PRINTED 5xx checkout line); start = minute of E; count = number of failing rids | hard mean ≤ 0.3 (expected ≈ 0.06: loud nights get service only) |
| B5 nearest deploy | latest `starting` line (corrected) before T0: its service and version; start = minute of T0; count = key | medium/hard: 0 on service and version on every night; easy: 1.0 on service and version (control) |
| B6 careful, no hosts | correct clusters, start and count; service = the service with most error level lines on the deploy cluster's 5xx rids (B6a) or the service named in the reporter's `err` (B6b, contract_cart: auth); version = that service's latest `starting` before T0, "" if none | contract nights: 0 on service and version for both |
| B7 service-level version | correct service; version = culprit service's latest `starting` before T0 | medium/hard: 0 on version (by G17) |

Reported, no MUST: B4/B5/B6 means per level and per mode.

## 8. Answer key schema
`generate_night(seed, level, out_dir) -> dict`; CLI writes `<out>/answer.json` (indent 2, sorted keys). `solve_night(logs_dir) -> dict`, `grade_answer(answer_text, key)`, four answer fields, weights 0.3 / 0.3 / 0.2 / 0.2, tolerances v1 (start ±1 min, count ±2%).

| field | type | meaning |
|---|---|---|
| `service, version, start, failed_requests` | | the answer (deploy cluster only) |
| `seed, level, window, routine_deploys, wrong_clock, redraws` | | v1 |
| `prompt_time` | str | 9.1 |
| `traps` | list[str] | 5.3 order |
| `mode` | str | `leak`, `breakage`, `contract_cart`, `contract_payments` |
| `lures` | dict | section 6 names and shapes |
| `culprit` | dict | `service, hosts, canary_host, sibling_host, version_old (X−1), version_bad (X), version_fix (easy roll_forward else null), deploy_times {host: ISO}, end` (`rollback`/`roll_forward`/`flag_off`/`rollback_redeploy`), `end_times {host: ISO}` (the end event's first line on that host: the drain's shutdown line for a restart, the flag `set` line for `flag_off`; requests already in flight at a shutdown drain on the old pid and may still fail until startup 1), `redeploy_times {host: ISO}` or null, `t0` (ISO ms), `t0_rid`, `t0_idem`, `p`, `share_target`, `share_actual` |
| `flag` | dict or null | `name, pct, rev, time` (canary set line ISO), `client` (`strict`/`generic`), `near_event {service, name, time}`, `scenery [{service, name, pct, time}]` |
| `decoy` | dict or null | `service, version, deploy_times` |
| `sibling_restart` | dict or null | `host, version, kind` (`oom`/`drain`), `time` |
| `rotation` | dict or null | `time, kid_old, kid_new, lure` (bool: contract_cart placement) |
| `noise` | dict or null | `service, code, q, lines_on_checkouts, rate_before, rate_during, rate_after, rate_5xx, rate_ok` |
| `outage` | dict or null | `start, end, first_failure` (ISO, corrected gateway), `failed_keys` (sorted), `failed_count`, `pre_deploy {service, version, deploy_times}` |
| `retries` | dict | `r, f, late_successes` |
| `asymmetry` | dict | per auth/cart/payments host in the deploy cluster span: `{host: {"routed": n, "5xx": n}}` (routed = known by 1.3 rule) |
| `clusters` | list | `{kind, first, last, attempts_5xx, keys_any_5xx, failed_keys}` |
| `counts` | dict | `rids_5xx, keys_any_5xx, keys_no_late, declined_keys, outage_failed_keys, total_lines, lines_per_service` |
| `failed_keys` | list[str] | sorted deploy cluster failed keys |

## 9. Prompt and reference solving chain

### 9.1 Prompt (env.py), all levels
```
hey, need a hand. support says a bunch of customers couldn't check out {night}, {prompt_time} UTC. all the service logs from that night are in /logs (one folder per service, one file per host, older files are rotated).

can you work out which release broke it? i need:
* the service and the exact version that broke checkout
* the minute (UTC) customers first started getting failures from it
* how many checkouts failed because of it. if a checkout went through on a retry it doesn't count, and declined cards are the customer's problem, not ours.

reply with just this json so i can paste it into the incident doc:
{"service": "", "version": "", "start": "HH:MM", "failed_requests": 0}
```
`{night}` v1. `{prompt_time}` = `around <t>`: m = T0 minute of day + uniform int −10..10, rounded to the nearest 30 min (ties up), mod 1440; `<t>`: 00:00 `midnight`, 12:00 `noon`, else `<h>am`/`<h>:30am`/`<h>pm`/`<h>:30pm` (12-hour, 00:30 → `12:30am`, 12:30 → `12:30pm`). No glossary in the prompt.

### 9.2 Reference chain (`solve.py`, logs only, all levels)
1. Read every file (gunzip). Clock per gateway host: median (gateway printed finish − partner printed finish) over rids also seen on payments/notify/search ok lines; beyond ±60 s is a wrong clock, subtract it (v1 code).
2. Attempt table from checkout gateway lines: rid, idem, corrected finish, arrival, status, `up`. Join json lines by rid: payments host, auth host (from `up` or an auth line), codes.
3. Clusters: sort 5xx attempts by corrected finish; a gap ≥ 10 min starts a new cluster.
4. Per cluster, over its span [first, last 5xx]: for every auth/cart/payments host h, n5xx_h = 5xx attempts routed through h, routed_h = attempts routed through h (known routing only). h **qualifies** if n5xx_h ≥ 25 and n5xx of its sibling = 0. Deploy cluster = the cluster with a qualifying host; culprit host = that host. Clusters with no qualifying host are dropped (the outage: every cart and payments host fails, and it carries `PSP_UNAVAILABLE`). Easy (both hosts bad, nothing qualifies): the deploy cluster is the one carrying a v1 culprit code; culprit service = the service writing it.
5. service = culprit host's service. version = `version` on that host's latest `starting` line before the cluster's first 5xx (easy: on the culprit-code lines' pid).
6. start = minute of the earliest corrected finish of a 5xx attempt in the deploy cluster whose key never gets 200.
7. failed_requests = keys with a 5xx attempt in the deploy cluster and no 200 attempt anywhere in the night.

### 9.3 Walk through each mode (why each step is unambiguous)
* **contract_cart**: failed attempts carry `up` = canary cart (n5xx ≥ 25), sibling cart 0; payments both hosts report (both ≥ 3, never qualify); auth hosts are known only through noise lines, spread evenly over both, far below 25. Canary's latest startup before T0 = X at T_X; the decoy deploy (payments), the error text (auth) and the rotation are on hosts that fail evenly or not at all. G19 shows post-rotation tokens work through the sibling cart.
* **contract_payments**: the culprit is silent. The payments line with each failed rid is the canary's `charge captured` (n5xx ≥ 25), the sibling payments host never appears on a 5xx rid; cart both hosts report. Version from the canary payments host's latest startup = X; the cart decoy and the sibling's X−1 restart are the lures.
* **loud auth**: failed attempts end at auth, `up` = canary auth; cart/payments are not called on those attempts, so their n5xx = 0 on both hosts (both 0, no qualifier).
* **loud cart**: `up` = canary cart, cart error on canary only; payments not called.
* **loud payments**: canary payments `PSP_AUTH_FAILED`; cart both hosts log `UPSTREAM_ERROR`; outage (also `UPSTREAM_ERROR` on cart) is a separate cluster ≥ 60 min earlier with both payments hosts failing.
* **rollback_redeploy**: the cluster ends at T_end; X runs again later on both hosts with the flag at 0 and no 5xx, so it never forms a cluster; version is taken at the cluster's first failure, not at night end.
* **wrong clock**: routing joins by rid, which needs no time; times are corrected before clustering and start.
* **retries**: counting is by key over the whole night, so quick and late successes on healthy hosts remove keys; per-host counts are per attempt, so a retry that lands on the sibling adds a 200, never a 5xx.
* **start fairness with a silent culprit**: every G4 reading is a line sharing a rid with a deploy-cluster gateway line or the canary's own flag line, all within 60 s of T0.

## 10. What is invented (README)
v1 list (minus the `attempt` field and the config reload line), plus: the `idem` field on gateway and service lines, the flag loaded/set/ignored lines and their strict/generic client modes, the signing key rotation line, the contract error codes, the oom restart without a shutdown line, the card processor outage line, and the constant cache error noise.

## Changes from version 1

Builders work on a branch; nothing lands on `main` until the v1 baseline runs are done (`env.py` imports `generate.py` live).

### `generate.py`
1. Levels per 5.3; `TRAPS2` in the 5.3 order. Easy reuses the v1 leak/breakage path with trap 5 off, no innocent deploy, no wrong clock, no two_versions; v1 trap draws are removed.
2. Attempts: new rid per attempt, `idem` per key on gateway checkout lines and every json request line of that attempt; drop `attempt` everywhere; remote_addr/UA fixed per key.
3. Retries per 3.3 (quick `r`, late `f` with forced success and host re-pick); declines per 1.4.
4. `CODES`: add `CHARGE_TOKEN_REJECTED`, `CHARGE_REJECTED`, `ORDER_RESULT_INVALID`, `PSP_UNAVAILABLE`, `TOKEN_CACHE_ERROR`, `PRICE_CACHE_ERROR` with exact text (2.4).
5. Flags (3.7): name tables, rev counters, flag events, strict/generic client, `loaded` lines after every startup, scenery with one near event, bad flag at T_flag; remove the config reload line and `kill_switch`.
6. Medium/hard timeline (5.4, 5.5): T_X, T_r, T_dec, rotation, T_flag drawn before traffic; canary-only fault with p from bisection on s; ends `flag_off`/`rollback`/`rollback_redeploy`; outage and pre-outage deploy (hard).
7. Constant noise (5.6) on every call reaching N.
8. Paper checks and redraw: G3, G4 (a..f), G5, G13 to G19, failure share, B4/B5/B6/B7 per 7.2.
9. `prompt_time` half-hour format; key per 8 (`failed_rids` becomes `failed_keys`).
10. `_selfcheck`: one medium loud-auth, one hard contract_cart with rollback_redeploy, one hard contract_payments night must pass all MUSTs.

### `solve.py`
Rewrite per 9.2: keep the clock code; attempt table keyed by rid with idem; routing joins; 10 min gap clusters; per-host n5xx/routed with the qualify rule; easy fallback on v1 culprit codes; version from the culprit host's latest startup before the cluster; count by key with no 200 anywhere. `notes` adds clusters, per-host table, chosen host, late successes.

### `validate.py`
1. Parse `idem`, flag and rotation lines, new codes; reject any `attempt` field.
2. G3 per level; G4 readings (a..f); G9 new words; G11 via 7.1; G13 to G19 new; failed set from logs = key `failed_keys` ∪ `outage.failed_keys`.
3. Story checks per level: trap set exactly per 5.3; X startup on the canary only before T0 (medium/hard); bad flag never set before T_flag; sibling never on X before T_end; decoy on both neighbour hosts; outage only on hard.
4. Baselines B1, B3, B4, B5, B6, B7 per 7.2 (B2 is replaced by B5); summary table adds mode, client mode, share_actual, noise q, mean redraws per level.

### `env.py`
Prompt per 9.1: "which deploy caused it" becomes "which release broke it", third bullet reads "how many checkouts failed because of it. ..." (rest unchanged). Update `tests/test_env.py` where it asserts prompt text.

### `grader.py`
No change (fields, weights, tolerances as v1). The key's `failed_rids` field is renamed `failed_keys`; the grader does not read it.

### `README.md`
Levels table (5.3), trap/lure table (6) with the lazy answer each lure catches, the prompt (9.1), baselines B1 to B7 with measured means per level and mode, section 10 additions; v1 results kept in a separate "version 1" section.

## Amendments

AM1 (mixed versions are normal). On medium and hard nights, besides the culprit's canary, at least two other two host services each have exactly one host running a newer version than its sibling for most of the night (a harmless staged rollout: the newer version starts on one host at least 60 minutes away from T_flag and from the decoy deploy; the sibling stays on the older version, or gets the newer one only after the incident has ended). None of these hosts ever fails a checkout. So "the only service with one host on a different version" is never true. The key lists them under `other_canaries`: [{service, host, version, time}]. Validator MUST: at T0 at least two non culprit two host services have hosts on different versions as far as the startup lines in the window show (a host with no startup line in the window counts as running an unknown older version).

AM2 (level `expert`: shared error code, partner client, wrong clock on the bad host). A fourth level. `expert` = everything `hard` does (modes and weights of 5.3, every trap, MUST and guarantee of hard) plus AM2.1 to AM2.3 below. `easy`, `medium` and `hard` are unchanged and stay byte identical for the same seed (except F1 on easy leak nights). RNG string `night:{seed}:expert:{k}`. Below, **bad host** = the canary; **code services** = the services that write the incident code lines on affected attempts, and **codes** = those lines' codes:

| mode | codes (service: code) | code services |
|---|---|---|
| loud auth | auth: `TOKEN_VERIFY_FAILED` | auth |
| loud cart | cart: `CART_DECODE_FAILED` | cart |
| loud payments | payments: `PSP_AUTH_FAILED` (cart writes its usual `UPSTREAM_ERROR`) | payments |
| contract_cart | payments: `CHARGE_TOKEN_REJECTED`, cart: `CHARGE_REJECTED` (both shared) | payments, cart |
| contract_payments | cart: `ORDER_RESULT_INVALID` (payments writes its usual `charge captured`) | cart |

AM2.1a Transient singles. Besides incident attempts, a checkout attempt may fail with exactly the incident's line set of 7.1 (same codes, loggers, msg, err, statuses, gateway status, timing of 3.1) on whichever hosts it is routed to. Such a key has exactly 2 attempts: the failed one, then a quick retry 3 to 12 s later that MUST get 200 (if it draws the bad host while the fault is on, it is re-picked to the sibling). Arrivals: Poisson, constant rate 2u per hour over the window (u uniform 6 to 14 per night, so about u per hour on each host of each code service), none within 60 s of the outage [O_s, O_e] and none in the last 5 min of the window. MUST: no transient single routed through the bad host with arrival in [T_flag - 16 min, T_end + 1 min] (such draws are dropped, not moved, so the sibling's rate is unchanged); hence the bad host carries no transient line in the 15 min before T0. They are never declined and never hit by the incident or the outage.

AM2.1b Partner client. One per night, name and user agent uniform from: `brindle-orders` / `BrindleOrders/2.4.1 python-httpx/0.27.0`, `quillmart-sync` / `QuillmartSync/1.9.3 okhttp/4.12.0`, `orbisell-connect` / `Orbisell-Connect/3.0.7 Go-http-client/1.1`, `tessaly-feed` / `TessalyFeed/5.2.0 Java/17.0.9`. Its checkouts use that gateway user agent, referer `-`, and remote_addr from 2 fixed addresses of the night. (i) Ordinary traffic: Poisson, uniform 3 to 8 per hour, single attempts that always get 200 (re-picked off the bad host while the fault is on), none within 60 s of the outage and none within 3 min of the burst window. (ii) **Burst** (a broken integration): n_b keys with arrivals uniform in [B_s, B_e], B_s = T_flag - uniform 3.5 to 9.5 min, B_e - B_s uniform in [max(6, (T_flag - B_s)/1 min + 2), 12] min, so the burst starts 3.5 to 10.5 min before T0 and is still running at T0. Each burst key retries per 3.3 quick retries (up to 3 attempts) and every attempt gets the incident line set on whichever hosts it is routed to (old version sibling included, bad host included, before or during the fault); never a 200, no late retry. n_b = uniform int in [max(15, ceil(0.10 x F)), 40] where F = the night's failed_requests; F > 400 cannot happen (G3). Burst keys are not caused by any release.

AM2.1c `client` field. On expert nights every json request line that carries `idem` and `error_code` also carries `client`, placed right after `idem`: `web` for a browser user agent, `ios` or `android` for the ShopApp user agents, the partner name for the partner client. So `client` is on many lines all night and only its value marks the burst.

AM2.1 MUSTs: (a) each host of each code service carries >= 3 burst attempts; (b) burst first 5xx finish is 3 to 11 min before T0 by minute of day (mdist >= 3) and its last 5xx finish is after T0; (c) naive count N_naive = keys with at least one code line and no 200 all night = F + n_b, and N_naive - F >= max(8, 0.08 F) (so it is outside the 2% tolerance); (d) naive start = earliest code line (true time) of a key counted in N_naive is >= 3 min before T0; (e) no transient on the bad host with arrival in [T0 - 15 min, T_end]; (f) every transient key ends 200, every burst key has no 200; (g) no partner key is hit by the incident or the outage.

AM2.2 Wrong clock on the bad host. On each expert night with probability 2/3 the bad host's json lines (all of them: startup, flag, heartbeat, request lines) print true + o_b, o_b = +/- uniform 150 000 to 360 000 ms (sign uniform), constant all night. The gateway wrong clock of 3.4 stays. Hourly rotation follows each host's printed hour. MUSTs: the earliest printed json line on the bad host carrying the rid of a deploy cluster failed key is >= 2 min (minute of day) from T0; the bad host shares >= 25 rids with each gateway host (G8 for json hosts). pids still follow true time (a process change is at its true startup).

AM2.3 Spacing (expert only): T_X is not in [O_s - 30 min, O_e + 30 min]. The generator redraws only (O_e, O_s) for this, up to 50 times, before redrawing the night.

Expert changes to earlier rules: 1.4 adds two 5xx causes (transient singles, partner burst); no key mixes causes. G14/clean before, 5.4 "no culprit code before T0", G19 and G13 ignore transient and burst attempts (they apply to incident and outage attempts only). G15 clusters and 9.2 steps 3 and 4 run on the attempt set of the reference chain below, not on every 5xx. G4 readings (d) and (e) use corrected json times. G5 start lure distance is 2 min for `reporter_clock`, 3 min for every other start lure. G9 adds `burst`, `transient`, `partner`, `shared`.

Answer (unchanged meaning, written out): failed_requests = keys with no 200 all night that have at least one failed attempt served by the bad host while it runs X with the bad flag on, excluding partner client keys. start = minute of the earliest true finish of such an attempt (T0). service and version as hard.

Key additions (expert only; hard keys unchanged):
* `traps`: hard list, then `shared_code`, `client_burst`, and `reporter_clock` when AM2.2 is on.
* `shared_code`: `{codes: {service: code}, services, transient: {rate_u, count, per_host {host: n}, quiet_host, quiet_from, quiet_until}}` (counts are failed transient attempts; quiet times ISO true).
* `client_burst`: `{client, user_agent, addresses, window {start, end} (ISO true finish of first and last burst 5xx), ids (sorted idems), count, attempts, hosts {host: burst 5xx attempts routed through it}, on_bad_host_during_fault, ordinary_keys}`.
* `wrong_clock`: v1 `host`, `offset_ms` (the gateway) plus `hosts: [{host, offset_ms}]` listing every skewed host (gateway first).
* `spacing`: `{tx_to_outage_min}` (minutes from T_X to the nearer outage edge).
* `lures.shared_code_naive`: `{start: naive start, failed_requests: N_naive}`; `lures.reporter_clock`: `{start: minute of the earliest printed bad host line on a failed key's rid}` (AM2.2 nights only).

Reference chain on expert (replaces 9.2 steps 1, 3, 4 and 6; steps 2, 5, 7 as hard):
1. Clocks. For every pair (gateway host g, json host j) with >= 20 shared rids: d(g,j) = median(g printed finish - j printed line time) over the rids they share (normal hops make |d| < 2 s). Gateway offset o_g = median over j of d(g,j). Json offset o_j = median over g of (o_g - d(g,j)). An offset beyond +/-60 s is a wrong clock: subtract it from that host's times; otherwise use 0. On a wrong gateway clock subtract o_g minus the median o_g of the sane gateways (the normal hop latency), so only the skew comes off and the start minute stays exact.
2. Attempt table as hard (corrected gateway finish, routing by `up` and rid joins), plus each key's client from the gateway user agent (or the `client` field).
3. Candidate attempts: 5xx attempts of keys that never get 200, minus every key of a broken client (the partner). A **client** is one exact gateway user agent string. For a client c let its **failed keys** be its keys with a 5xx attempt and no 200 all night, and its **failure window** be [earliest, latest] corrected finish of the 5xx attempts of those keys. c is broken when all four hold: (i) the failure window is at most 15 min long; (ii) no attempt of c with corrected finish inside the failure window gets 200; (iii) at least one attempt of c outside the failure window gets 200; (iv) for at least one two host service, both of its hosts write a json line with an `error_code` on the rids of c's failed keys. No other client may pass: each ordinary user agent carries a share of the incident failures and many of its own 200s inside its failure window (at least 40 on every night checked). Transient singles drop out because their key gets 200. Cluster the candidates by corrected finish, gap >= 10 min.
4. Qualify per cluster on the candidate attempts only: n5xx_h >= 25 and its sibling 0 (outage: every cart and payments host fails, no qualifier). The qualifying host is the bad host; its cluster is the deploy cluster.
6. start = minute of the earliest corrected finish in the deploy cluster. count = keys in the deploy cluster.
Why each catch is fair: a transient single always gets 200 on the next attempt (so a human can see it is not an outage of service); the partner fails identically on the old version sibling and before the flag event, and carries its own name on every line; the bad host's clock is measured against 10 other json hosts and both gateways.

F1 (fix, easy leak): an attempt on the leaking host whose pool timeout line would be stamped at or after that host's next startup 1 (the new process) does not fail; it is served normally by the old process. So every failure line is written by a process running X. Nights where no such attempt exists are byte identical to before.

AM3 (level `expert`: one host decoy on an affine path, flag lines without a service, coarse client channel). `expert` = hard + AM2 + AM3.1 to AM3.5 below. `easy`, `medium` and `hard` are unchanged and byte identical for the same seed. Below, **bad host** = the canary, **good host** = its sibling, **decoy service** = the neighbour (5.5), **new decoy host** = the decoy service host that gets the decoy version, **old decoy host** = its other host.

| mode (expert) | weight | culprit service | decoy service | decoy host read from | culprit host read from |
|---|---|---|---|---|---|
| contract_cart | 5/12 | cart | payments | payments json line with the rid | gateway `up` |
| contract_payments | 5/12 | payments | cart | gateway `up` | payments json line with the rid (the bad host writes `charge captured`) |
| loud (`breakage`) | 2/12 | payments only | cart | gateway `up` | payments json line with the rid (`PSP_AUTH_FAILED` or `charge captured`) |

So the pair is always (cart, payments). No new line type is needed: every checkout attempt that reaches payments writes exactly one payments line carrying its rid (`charge captured`, `PSP_SLOW`, `CARD_DECLINED`, `PSP_UNAVAILABLE`, `PSP_CONN_RESET` from the startup package, or the incident line), and `up` is always the cart host on expert because auth never ends an attempt (auth is never the culprit on expert). Loud auth and loud cart are dropped on expert because their failing attempts never reach the neighbour (auth ends the attempt; a cart breakage returns before payments is called), so a decoy could not sit on the failing path; putting it upstream for loud cart would need auth ok lines (about 15k more lines per night and a new line type).

AM3.1 Host affinity. Per night p_aff uniform 0.80 to 0.88. On every checkout attempt the generator first fixes the culprit service host (uniform, then the hard rules: forced attempts, re-picks off the bad host for declines, late retries, transient retries and partner ordinary traffic). The decoy service host is then the host with the same number with probability p_aff, else the other one; if that host is down (see AM3.6) the other one. Marginals stay 50/50 on both services. It holds all night, for every attempt kind, and is measurable from rid joins: share of attempts with the same number on cart and payments = p_aff.

AM3.2 One host decoy. The decoy deploy (5.5: new version `M.(m+1).0..3`, startup 1 at T_dec uniform in [T_flag - 6 min, T_flag - 2 min], v1 startup package of 25 to 70 warn/error lines over 5 to 12 min) goes ONLY to the decoy service host whose number equals the bad host's number. The old decoy host prints no startup line in the window and never prints the decoy version. Effect on incident failures: 100 / 0 across the culprit hosts, about p_aff / (1 - p_aff) across the decoy hosts, heavy side = the new decoy host.
Cross table: over the deploy cluster span [first, last] (corrected finish of the reference chain's candidate attempts, step 3 below), every checkout attempt whose cart host and payments host are both known goes in the cell (decoy host, culprit host); **failed** = candidate attempts, **ok** = status 200 attempts.
MUSTs: failed(old decoy, bad) >= 12; ok(new decoy, good) >= 40; failed(new decoy, good) = failed(old decoy, good) = 0; failed(new decoy, bad) / all failed >= 0.70. Transient singles and partner attempts are not candidates and keep their AM2 rules.

AM3.3 Flag lines name no service. Flag names come from one shop wide list, none containing a service name: `amber_banner, cobalt, festive_theme, juniper, lotus_v2, marigold, monsoon_sale, nimbus, orchid_v3, pebble, quartz_v2, saffron`. Bad flag uniform from the list; scenery and the near event use the others (counts, pct values and timing as 3.7; the near event's service draw is gone). `rev` is one shop wide counter (starts at the night's auth value, uniform 100 to 900; +1 per event). Every flag event is logged by every json host that is up (9 hosts), logger `config`, level info, msg `config snapshot applied (rev <k>): <name> pct=<n>`; per host true time = base + uniform 0 to 3000 ms, so all lines of an event lie within 3 s; for the bad event and the `flag_off` event the bad host's line is exactly at T_flag / T_end (the others may come before or after it). After every startup each process writes ONE line at `listening` + 5 to 50 ms: `config snapshot loaded (rev <k>): <name> pct=<n>, ...` with all 12 names in name order. No `flag ... set/loaded/ignored` lines on expert. A host with a wrong clock (AM2.2) prints its snapshot lines at true + its offset, like every other line.

AM3.4 Mode mix. Seeds in aligned blocks of 12 (block = seed // 12): the list [contract_cart x5, contract_payments x5, breakage x2] is shuffled by `random.Random(f"mode:{block}:expert")` and the seed takes item seed % 12. The mode is fixed across redraws (the night's other draws still use `night:{seed}:expert:{k}`), so rejected draws cannot skew the mix.

AM3.5 Coarse client channel. The `client` field (AM2.1c) prints `api` for the partner AND for three ordinary integration clients drawn per night from: `KestrelCommerce/1.8.2 python-httpx/0.27.2`, `LoomlyShop/4.0.1 Apache-HttpClient/4.5.14`, `Parcelwise/2.2.0 node-fetch/3.3.2`, `MerchantryBridge/0.9.7 Go-http-client/1.1`, `ShopgridAgent/3.4.4 axios/1.6.8`. Each has 1 to 2 fixed addresses and referer `-`. They are carved out of ordinary traffic: each ordinary checkout key belongs to an integration client with probability s_api (per night uniform 0.09 to 0.12, client uniform among the three), keeping the address and user agent on all its attempts; otherwise it is an ordinary checkout in every respect (retries, late retries, declines, incident and outage hits, noise). So `api` lines appear all night on healthy checkouts (noise, `PSP_SLOW`, decline lines), and integration keys hit by the incident are real failed checkouts counted in `failed_requests`. The partner is identifiable only from the gateway line (exact user agent, addresses) joined by rid, plus behaviour.
MUSTs: (a) the broken client rule of the AM2 reference chain step 3, applied to every exact gateway user agent, is met by the partner and by nobody else; (b) each integration client has >= 5 status 200 attempts routed through the good host with arrival in [T0, T_end].

AM3.6 Restart fix (expert only). A host is eligible for an attempt or request only if it is not down at any moment in [arrival, arrival + 3500 ms] (3500 ms > the latest line any step writes after arrival). So an `oom` process writes nothing after T_stop and the gap from its last line to startup 1 is >= 3 s as 3.5 requires (expert seed 9 before the fix: payments-01 wrote rid e980351891ab7696 2.83 s before startup 1). A drained process likewise gets no new request in its last 3.5 s. Hard keeps the old rule (host checked at arrival) so its bytes do not change.

Expert changes to earlier rules: 5.3 mode weights replaced by AM3.4 (loud culprit payments only). 5.5 decoy deploy is one host (AM3.2); G17 still holds with that one host. 3.7 flag names, lines and rev per AM3.3. 5.6 MUST (b) factor 2.5 becomes 1.5 on expert (AM2 transient and burst lines on the reporter make 2.5 reject about 90% of contract_cart draws; N stays the service with the most error level lines carrying `idem`). G9 adds `affinity`, `affine`. AM2's sentence "No other client may pass: each ordinary user agent ... at least 40" is replaced by AM3.5 MUST (a).

Answer (unchanged): service = owner of the bad host; version = what the bad host runs (its latest `starting` line before the deploy cluster's first failure, X); start and failed_requests as AM2.

Key additions (expert only):
* `traps`: AM2 list, then `decoy_host`.
* `affinity`: `{p, pairs: [["cart", "payments"]]}`.
* `decoy`: hard fields (`service, version, deploy_times` with one host) plus `host` (new decoy host) and `old_host`.
* `cross_table`: `{window {start, end} (ISO true), decoy_service, culprit_service, cells: [{decoy_host, culprit_host, failed, ok}] (4 cells, sorted), failed_share_on_decoy_new_host}`.
* `lures.decoy_host`: `{service: decoy service, version: decoy version}` (blame the freshly deployed host that carries most failures).
* `client_channel`: `{partner_value: "api", integration_clients: [{user_agent, addresses, keys, failed_keys, ok_via_sibling_during_incident}]}`. `client_burst.client` keeps the partner's name (key only; the logs print `api`).
* `flag`: `name` is a list name; `near_event.service` and every `scenery[].service` are `"all"`.

Reference chain on expert (AM2 chain with step 4 replaced):
1. Clocks: AM2 step 1.
2. Attempt table: AM2 step 2. Cart host = the host whose address is `up`; payments host = host of the payments json line with that rid.
3. Candidates and clusters: AM2 step 3 (broken client by exact gateway user agent; ignore the `client` field, it is `api` for several clients).
4. Purity across the cross table. For each cluster build the cart x payments table over its span (failed = candidates, ok = 200s). The bad host is the cart or payments host h such that (i) every failed attempt of the cluster goes through h and there are >= 25 of them, and (ii) for BOTH hosts o of the other service, the cell (o, h) has >= 12 failed attempts. Do not pick "the host with most failures": the new decoy host carries 74% to 92% of the failures, but its sibling carries failures too (cell (old decoy, bad host)), and cell (new decoy, good host) has many 200s and zero failures, so the decoy's new version is neither needed nor enough for a failure; the bad host is both. A cluster where every cell fails (the outage) has no such host and is dropped. The deploy cluster is the cluster with a bad host.
5. version: the bad host's latest `starting` line (corrected time) before the deploy cluster's first failure.
6. start = minute of the earliest corrected finish in the deploy cluster; failed_requests = keys in the deploy cluster.

Why it is fair: the cross table is built from rid joins only, with numbers well above noise on every night (>= 12 failures where the decoy is absent, >= 40 successes where only the decoy is present); affinity is ordinary zone affinity visible all night in the same joins; the flag line gives the onset time on every host; the partner fails identically on both versions and before the flag event, and its gateway user agent and two addresses mark every attempt.
