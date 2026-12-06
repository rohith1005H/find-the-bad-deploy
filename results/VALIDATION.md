# Validation, version 2 (expert level with AM3)

Generator (`generate.py`), blind solver (`solve.py`) and checker (`validate.py`) run together on 2026-12-06, after amendment AM3 (SPEC.next.md: host affinity, one host decoy, flag lines without a service, coarse `client=api` channel, restart gap fix, fixed mode mix) was added to the `expert` level.
Raw per-night rows: `results/validation.json` (version 1's results are in `results/v1/`).

Runs, one night after another:
* the 12 task nights in `tasks.py` (`validate.py --tasks`): 2 easy, 2 medium, 4 hard, 4 expert (expert seeds 4402, 4401, 4414, 4405);
* a sweep of expert seeds 4401 to 4412 (`validate.py --seeds 4401-4412 --levels expert`).

The 0..29 means of 7.2 are measured on these nights only.

## Pass counts

| set | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| task nights | 2/2 | 2/2 | 3/4 | 4/4 | 11/12 |
| expert sweep 4401-4412 | - | - | - | 11/12 | 11/12 |

The solver scores 1.0 against the key on all 21 distinct nights above. The 2 failing nights are a known accepted spec gap (hard 0) and a generator bug (expert 4409), both below. Neither is a checker mistake.

## Task nights

| level/mode | nights | pass all | solver 1.0 | lines | failed_requests | redraws mean/max | failing checks |
|---|---|---|---|---|---|---|---|
| easy/all | 2 | 2 | 2 | 199932..220889 | 127..217 | 3.5/7 | - |
| easy/breakage | 1 | 1 | 1 | 199932..199932 | 127..127 | 0.0/0 | - |
| easy/leak | 1 | 1 | 1 | 220889..220889 | 217..217 | 7.0/7 | - |
| medium/all | 2 | 2 | 2 | 189808..207402 | 88..95 | 0.0/0 | - |
| medium/breakage | 2 | 2 | 2 | 189808..207402 | 88..95 | 0.0/0 | - |
| hard/all | 4 | 3 | 4 | 170864..201718 | 69..141 | 0.25/1 | outage_nearest_deploy_is_not_X |
| hard/breakage | 1 | 0 | 1 | 186774..186774 | 96..96 | 1.0/1 | outage_nearest_deploy_is_not_X |
| hard/contract_cart | 1 | 1 | 1 | 182520..182520 | 106..106 | 0.0/0 | - |
| hard/contract_payments | 2 | 2 | 2 | 170864..201718 | 69..141 | 0.0/0 | - |
| expert/all | 4 | 4 | 4 | 169707..217348 | 80..145 | 0.0/0 | - |
| expert/contract_cart | 2 | 2 | 2 | 169707..217072 | 89..93 | 0.0/0 | - |
| expert/contract_payments | 2 | 2 | 2 | 179906..217348 | 80..145 | 0.0/0 | - |

| approach | easy/all | medium/all | hard/all | expert/all |
|---|---|---|---|---|
| B1 | 0.40 | 0.40 | 0.40 | 0.40 |
| B3_auth | 0.00 | 0.15 | 0.07 | 0.00 |
| B3_cart | 0.15 | 0.00 | 0.07 | 0.15 |
| B3_payments | 0.15 | 0.15 | 0.15 | 0.15 |
| B4 | 0.80 | 0.50 | 0.00 | 0.00 |
| B5 | 1.00 | 0.40 | 0.40 | 0.40 |
| B6a | 1.00 | 0.70 | 0.47 | 0.40 |
| B6b | - | - | 0.40 | 0.40 |
| B7 | - | 0.70 | 0.70 | 0.70 |
| B8_shared_code_naive | - | - | - | 0.60 |
| B9_reporter_clock | - | - | - | 0.80 |
| B10_most_code_host | - | - | - | 0.70 |
| B11_decoy_host | - | - | - | 0.40 |
| B12_drop_api | - | - | - | 0.80 |
| canary_deploy_start | - | 0.80 | 0.80 | 0.80 |
| count_keys_any_5xx | 0.80 | 0.80 | 0.80 | 0.80 |
| count_no_late | 0.80 | 0.80 | 0.80 | 0.80 |
| count_rids | 0.80 | 0.80 | 0.80 | 0.80 |
| count_with_declined | 0.80 | 0.80 | 0.80 | 0.80 |
| count_with_outage | - | - | 0.80 | 0.80 |
| decoy_host | - | - | - | 0.40 |
| ending | - | - | 0.40 | 0.40 |
| error_text | - | - | 0.40 | 0.40 |
| gz_files | 0.60 | 0.60 | 0.60 | 0.60 |
| loudest_service | 0.70 | 0.70 | 0.70 | 0.70 |
| nearest_deploy | - | 0.40 | 0.40 | 0.40 |
| noisiest_checkout | - | 0.70 | 0.70 | 0.70 |
| outage | - | - | 0.20 | 0.20 |
| reporter | - | - | 0.40 | 0.40 |
| reporter_clock | - | - | - | 0.80 |
| service_latest_startup | - | 0.70 | 0.70 | 0.70 |
| shared_code_naive | - | - | - | 0.60 |
| wrong_clock | - | - | 0.80 | 0.80 |

## Sweep (expert seeds 4401-4412)

| level/mode | nights | pass all | solver 1.0 | lines | failed_requests | redraws mean/max | failing checks |
|---|---|---|---|---|---|---|---|
| expert/all | 12 | 11 | 12 | 160397..225302 | 63..184 | 0.333/2 | G14_only_X_with_flag_fails, story_no_failures_after_T_end |
| expert/breakage | 2 | 2 | 2 | 160397..197977 | 63..88 | 1.0/1 | - |
| expert/contract_cart | 3 | 3 | 3 | 212946..225302 | 93..184 | 0.0/0 | - |
| expert/contract_payments | 7 | 6 | 7 | 175752..217348 | 67..159 | 0.286/2 | G14_only_X_with_flag_fails, story_no_failures_after_T_end |

| approach | expert/all |
|---|---|
| B1 | 0.40 |
| B3_auth | 0.00 |
| B3_cart | 0.07 |
| B3_payments | 0.23 |
| B4 | 0.03 |
| B5 | 0.40 |
| B6a | 0.42 |
| B6b | 0.40 |
| B7 | 0.70 |
| B8_shared_code_naive | 0.60 |
| B9_reporter_clock | 0.82 |
| B10_most_code_host | 0.65 |
| B11_decoy_host | 0.40 |
| B12_drop_api | 0.80 |
| canary_deploy_start | 0.80 |
| count_keys_any_5xx | 0.80 |
| count_no_late | 0.80 |
| count_rids | 0.80 |
| count_with_declined | 0.80 |
| count_with_outage | 0.80 |
| decoy_host | 0.40 |
| ending | 0.40 |
| error_text | 0.40 |
| gz_files | 0.60 |
| loudest_service | 0.70 |
| nearest_deploy | 0.40 |
| noisiest_checkout | 0.70 |
| outage | 0.20 |
| reporter | 0.40 |
| reporter_clock | 0.80 |
| service_latest_startup | 0.70 |
| shared_code_naive | 0.60 |
| wrong_clock | 0.80 |

## How to read the lazy approach table

Lure rows (lower case) put one lure into an otherwise correct answer, so each shows what falling for that one trap costs. For example, `loudest_service` = 0.70 means the service is wrong but the other three fields are kept. Every lure scores below 1.0 on every night (G5).
Baselines (B rows) are whole lazy answers, per SPEC.next.md 7.2, plus the expert rows:
* B1, the loudest service: the start and count are given, so 0.40 means 0 on both service and version.
* B3, constants. On expert the culprit is payments on 7 of every 12 seeds (AM3.4), so `B3_payments` is about 0.175 over a full block of 12 plus any lucky `02:00` start. The sweep crosses two blocks and has 9 payments nights of 12, hence 0.23. See "Risks" below.
* B4, the shallow investigator: 0.00 on hard, 0.00 to 0.15 on expert (it gets the service on some loud nights).
* B5, the nearest deploy before the first failure: 1.00 on easy (control), 0.40 everywhere else.
* B6a / B6b, careful but without host correlation: 0.40 on every contract night.
* B7, the right service with the service level latest startup: 0.70, the version is always wrong.
* B8 `shared_code_naive` (expert): count = idems with a code line and no 200, start = earliest such line. 0.60 on every expert night.
* B9 `reporter_clock` (expert): start read on the bad host's own skewed clock. 0.80 when AM2.2 is on, 1.00 otherwise.
* B10 `most_code_host` (expert): service = the host with the most code lines all night, version = that host's latest startup before T0. **1.00 on every loud and contract_cart night, 0.40 on every contract_payments night**: there only cart writes the code, and cart is now the decoy service whose new host carries 78% to 91% of the failures. Mean 0.70 on the task nights, 0.65 on the sweep.
* B11 `decoy_host` (expert, new): blame the host freshly deployed in the 15 min before T0 that carries most failures, read from the logs. 0.40 on all 13 expert nights: it always lands on the new decoy host (service and version wrong). The key's lure `decoy_host` gives the same 0.40 and matched the logs reading on every night.
* B12 `drop_api` (expert, new): count = idems with a code line and no 200 whose lines never say `client=api`. 0.80 on all 13 expert nights: dropping `api` removes the partner burst but also the integration clients' real failed checkouts (5 to 22 keys, 7% to 15% of F), so the count misses the 2% tolerance every time.

## What the validator checks on expert (validate.py)

Expert gets every hard check and every AM2 check, plus AM3 (each a named check):
* `AM3_mode_mix`: the night's mode is item seed % 12 of the shuffled block list (AM3.4), and loud is always payments.
* `AM3_pair_cart_payments`, `AM3_affinity`: the culprit and decoy services are cart and payments; the share of attempts with the same host number on cart and payments, measured from rid joins (about 14 000 attempts a night), is within 0.03 of the key's `affinity.p` (seen: within 0.005 on all 13 nights).
* `AM3_decoy_one_host`: the decoy version starts only on the neighbour host with the bad host's number; its sibling (old decoy host) has no startup line in the window.
* Cross table (AM3.2), rebuilt from the log files over the reference chain's deploy cluster span (cart host from gateway `up`, payments host from the payments line with the rid; failed = candidate attempts, ok = 200): `AM3_cross_table_matches_key` (all 4 cells, span, services), `AM3_cross_failed_old_decoy_bad` (at least 12; seen 14 to 53), `AM3_cross_ok_new_decoy_good` (at least 40; seen 67 to 150), `AM3_cross_no_failure_avoiding_bad_host` (both good host cells have 0 failures, and no incident or candidate attempt in the cluster avoids the bad host), `AM3_cross_share_on_new_decoy` (at least 0.70 and equal to the key; seen 0.78 to 0.91).
* Flags (AM3.3): `AM3_flag_line_kind` (snapshot lines only on expert, old `flag ...` lines only off expert), `AM3_flag_all_hosts_3s` (every event is logged by every json host that is up, a host missing only while it is down between processes, one name, one pct, all lines within 3 s; replaces `flag_events_shape` on expert), `AM3_flag_names_no_service` (every name from the shop list, none containing a service word; the lint also checks every snapshot line), `flag_generic_loaded_all` (one `config snapshot loaded` line per process with all 12 names in order, 5 to 50 ms after `listening`), `AM3_flag_key_service_all`, `AM3_flag_off_on_bad_host_at_T_end`. The bad flag, T_flag, the sibling's line at T_flag, the near event and G14 flag state are read from the snapshot lines.
* Clients (AM3.5): `AM3_broken_client_rule` (the AM2 step 3 rule run on every exact gateway user agent picks the partner and nobody else; smallest number of own 200s inside a non partner client's failure window was 59), `AM3_client_field_api_only` (the only non app `client` value is `api`), `AM3_api_channel` (`api` lines belong to the partner and the integration clients only), `AM3_integration_clients_match_key` (3 clients, 1 or 2 addresses, keys, failed keys and 200s through the good host all equal to the key), `AM3_integration_ok_via_good_host` (each has at least 5 status 200 attempts through the good host with arrival in [T0, T_end]; seen 10 to 27). The partner is no longer found by its `client` name: every partner check now uses the user agent the rule picks.
* `AM3_restart_gap` (AM3.6): every process that stopped without SIGTERM wrote its last line at least 3 s before the next startup on that host. Passed on all 13 expert nights.
* G18b (5.6 MUST (b)): the noise service needs 1.5x the next service's error lines with `idem` on expert (2.5x on other levels).
* G9 words now include `affinity` and `affine`. Lint accepts the 5 integration user agents (checkout only, referer `-`) and `client=api`.
* Lure `decoy_host` and baselines B11 and B12 as above.

## Solver (solve.py)

One chain for every level, never told the level, reading only logs. Step 4 now follows AM3's reference chain (purity across the cross table) instead of "a host whose sibling has none of the failures while it carries most of them":
* the bad host h is the auth/cart/payments host that every candidate attempt of the cluster goes through, at least 25 of them, and
* for every other two host service whose host is known on every candidate attempt (cart and payments whenever the failing path reaches payments), both of its hosts carry at least 12 of them (cell (o, h) of the cross table).

On loud auth and loud cart nights (hard) only the culprit service is known on every failed attempt, so only the first condition applies. "Most failures" is never used: on expert the new decoy host carries 78% to 91% of the failures. The deploy cluster's notes now carry the cross table, and the expert solver test checks it cell by cell against the key's `cross_table`.

Solver vs key: exact on service, version, start (same minute) and failed_requests on the 12 task nights, expert seeds 4401 to 4424 and hard seeds 0 to 5 (35 nights, shared seeds counted once), with the old rule and with the new one. Smallest cross cell the new rule needed: 12 (expert 4415, payments-01 x cart-02), at the generator's own floor. The broken client rule excluded the partner and nothing else on all 24 expert nights.

The 25 failure floor is the spec's (G13); two hand built nights in tests/test_solve.py had only about 17 failed attempts, so their incident traffic was made denser (every 3 s instead of 8 s).

## Open items from the previous report

* **Hard seed 0: the culprit's X deploy is the nearest deploy before the outage (spec gap, accepted).** Still failing `outage_nearest_deploy_is_not_X`: notify 2.5.4 starts at 23:42:33, the canary auth-01 starts 5.17.0 = X at 23:42:59, the outage starts at 23:44:36. An agent blaming the outage on "the deploy right before it" gets service and version (0.6). Hard is frozen, so this is accepted and left as is. Expert closes the gap with AM2.3 (T_X at least 30 min from the outage), and `AM2_spacing` passed on all 13 expert nights.
* **Old process logging after an oom stop (expert 9 before).** Fixed on expert by AM3.6: `AM3_restart_gap` passes on all 13 expert nights. Hard keeps the old rule by design, so the race can still occur there (not seen on the hard nights run).
* **Mode skew on expert.** Gone: AM3.4 fixes the mix per block of 12 seeds and `AM3_mode_mix` passes on every expert night.

## Generator problems found, not fixed

* **Expert 4409: a culprit hop starts 24 ms after T_end and still fails (G14, `story_no_failures_after_T_end`).** rid 9585d38361447ef2, key ck_0zexqp4lbuxqbs, contract_payments, bad host payments-01 (clock -258.399 s), flag off at T_end 01:06:11.749 (key `culprit.end_times`). Gateway gw-01 printed 00:59:30.310, offset -401.832 s, so true finish 01:06:12.142, rt 0.410, arrival 01:06:11.732 (17 ms before T_end). payments-01 printed `charge captured` at 01:01:53.739 = true 01:06:12.138, dur_ms 364.7, so that hop started at 01:06:11.773, after T_end; cart-01 then wrote ORDER_RESULT_INVALID at 01:06:12.140 and the gateway returned 502. SPEC.next.md section 1 says a request may still fail only if its line's `time - dur_ms` is before T_end. Cause: the fault is decided at gateway arrival, not at the culprit hop's start. It is a 17 ms window at T_end, not specific to AM3 (hard uses the same decision), first hit here. The answer is unaffected (the key counts that key, the solver agrees).

## Risks

* **B3_payments on expert.** AM3.4 makes payments the culprit on 7 of every 12 seeds, so the constant answer "payments" scores 0.3 on service on 58% of nights: about 0.175 over a full block, before any lucky `02:00` start. The 7.2 MUST (at most 0.2 over seeds 0 to 29) has 0.025 of room. Worth measuring on 0 to 29 before freezing more expert tasks.

## Cheapest route to full marks on an expert night (from real nights)

A 50 line script (kept outside the repo) scored 1.0 on all 24 expert nights 4401 to 4424, with no clock work, no address map and no level knowledge:
1. failed keys = idems with a 5xx and no 200 at the gateway;
2. partner = the gateway user agent with the highest share of failed keys (its burst keys never succeed, so it tops every ordinary client); drop its keys;
3. time of each failed attempt = earliest json line on its rid; split on 10 min gaps;
4. deploy cluster = the one where some host is on every failed attempt (at least 25); that host is the answer (the outage cluster has none);
5. version = the `starting` line of the pid on that host's lines;
6. count = keys in the cluster; start = earliest line in the cluster written by any other host (the bad host's clock may be off, the others are true).

* Service and version: the purity step (one Counter and an equality) beats the decoy outright. AM3 catches "fresh deploy with most failures" (B11, lure 0.40) and "host with most code lines" on contract_payments (B10, 0.40), not an agent that checks which host is on every failure.
* Count: still cheap. `client=api` no longer names the partner, but its gateway user agent has the highest failed key share of any client, so one ratio finds it. Dropping all `api` lines (B12) is now wrong by 7% to 15%.
* Start: cheap. Reading any non bad host's line on the cluster's earliest rid avoids both wrong clocks without measuring them.
