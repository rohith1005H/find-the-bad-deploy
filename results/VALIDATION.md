# Validation, version 2 (with the expert level)

Generator (`generate.py`), blind solver (`solve.py`) and checker (`validate.py`) run together on 2026-12-06, after the `expert` level (SPEC.next.md AM2) was added.
Raw per-night rows: `results/validation.json` (version 1's results are in `results/v1/`).

Runs, one night after another:
* the 12 task nights in `tasks.py` (`validate.py --tasks`): 2 easy, 2 medium, 4 hard, 4 expert;
* a sweep of expert seeds 0 to 9 (`validate.py --seeds 0-9 --levels expert`);
* easy 0 and easy 1103 again, the two F1 nights of the previous report (not kept in `validation.json`, both pass).

The 0..29 means of 7.2 are measured on these nights only.

## Pass counts

| set | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| task nights | 2/2 | 2/2 | 3/4 | 4/4 | 11/12 |
| expert sweep 0-9 | - | - | - | 9/10 | 9/10 |
| F1 recheck (easy 0, 1103) | 2/2 | - | - | - | 2/2 |

The solver scores 1.0 against the key on all 24 nights. The 2 failing nights are a known accepted spec gap (hard 0) and a generator bug (expert 9), both below. Neither is a checker mistake.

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
| expert/all | 4 | 4 | 4 | 174131..223751 | 69..144 | 1.5/5 | - |
| expert/breakage | 2 | 2 | 2 | 203849..223751 | 77..144 | 2.5/5 | - |
| expert/contract_cart | 1 | 1 | 1 | 174131..174131 | 69..69 | 1.0/1 | - |
| expert/contract_payments | 1 | 1 | 1 | 217102..217102 | 123..123 | 0.0/0 | - |

| approach | easy/all | medium/all | hard/all | expert/all |
|---|---|---|---|---|
| B1 | 0.40 | 0.40 | 0.40 | 0.40 |
| B3_auth | 0.00 | 0.15 | 0.07 | 0.00 |
| B3_cart | 0.15 | 0.00 | 0.07 | 0.15 |
| B3_payments | 0.15 | 0.15 | 0.15 | 0.15 |
| B4 | 0.80 | 0.50 | 0.00 | 0.07 |
| B5 | 1.00 | 0.40 | 0.40 | 0.40 |
| B6a | 1.00 | 0.70 | 0.47 | 0.47 |
| B6b | - | - | 0.40 | 0.40 |
| B7 | - | 0.70 | 0.70 | 0.70 |
| B8_shared_code_naive | - | - | - | 0.60 |
| B9_reporter_clock | - | - | - | 0.85 |
| B10_most_code_host | - | - | - | 0.85 |
| canary_deploy_start | - | 0.80 | 0.80 | 0.80 |
| count_keys_any_5xx | 0.80 | 0.80 | 0.80 | 0.80 |
| count_no_late | 0.80 | 0.80 | 0.80 | 0.80 |
| count_rids | 0.80 | 0.80 | 0.80 | 0.80 |
| count_with_declined | 0.80 | 0.80 | 0.80 | 0.80 |
| count_with_outage | - | - | 0.80 | 0.80 |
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

## Sweep (expert seeds 0-9)

| level/mode | nights | pass all | solver 1.0 | lines | failed_requests | redraws mean/max | failing checks |
|---|---|---|---|---|---|---|---|
| expert/all | 10 | 9 | 10 | 163967..210648 | 55..165 | 1.7/7 | story_sibling_oom_gap |
| expert/breakage | 5 | 5 | 5 | 188390..210648 | 55..165 | 2.4/7 | - |
| expert/contract_cart | 1 | 1 | 1 | 168979..168979 | 71..71 | 0.0/0 | - |
| expert/contract_payments | 4 | 3 | 4 | 163967..200941 | 75..138 | 1.25/2 | story_sibling_oom_gap |

| approach | expert/all |
|---|---|
| B1 | 0.40 |
| B3_auth | 0.12 |
| B3_cart | 0.03 |
| B3_payments | 0.15 |
| B4 | 0.12 |
| B5 | 0.40 |
| B6a | 0.52 |
| B6b | 0.40 |
| B7 | 0.70 |
| B8_shared_code_naive | 0.60 |
| B9_reporter_clock | 0.86 |
| B10_most_code_host | 0.76 |
| canary_deploy_start | 0.80 |
| count_keys_any_5xx | 0.80 |
| count_no_late | 0.80 |
| count_rids | 0.80 |
| count_with_declined | 0.80 |
| count_with_outage | 0.80 |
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
Baselines (B rows) are whole lazy answers, per SPEC.next.md 7.2, plus three expert rows:
* B1, the loudest service: the start and count are given, so 0.40 means 0 on both service and version.
* B3, constants: at most 0.15 per level.
* B4, the shallow investigator: service = most error lines on 5xx rids, nearest deploy before the first printed 5xx, count = 5xx rids. 0.00 on hard. On expert it gets the service on some loud nights (0.07 to 0.12).
* B5, the nearest deploy before the first failure: 1.00 on easy (control), 0.40 on medium, hard and expert, so 0 on service and version on every night.
* B6a / B6b, careful but without host correlation: 0.40 on every contract night. On loud nights B6a gets the service (0.7) but never the version.
* B7, the right service with the service level latest startup: 0.70, so the version is always wrong (it is the sibling's X-1).
* B8 `shared_code_naive` (expert): the key's service and version, with count = idems that have a code line and no 200 anywhere, start = earliest such line. 0.60 on every expert night: the count is off by the burst (at least 10%) and the start is at least 3 min early.
* B9 `reporter_clock` (expert): the key's answer with the start read from the bad host's own lines, uncorrected. 0.80 on the nights where AM2.2 skews that host, 1.00 on the others (11 of 16 expert nights seen had the skew on).
* B10 `most_code_host` (expert): service = the host with the most code lines all night, version = that host's latest startup before T0, start and count from the key. **1.00 on every loud and contract_cart expert night**, 0.40 on contract_payments nights (the code is written by the cart reporters there). The transient singles and the burst do not hide the bad host by volume: its incident lines outnumber them.

## What the validator checks on expert (validate.py)

Expert gets every hard check, plus:
* Clocks: offsets are measured for json hosts too (median of corrected gateway finish minus json line time over shared rids) and must match the key's `wrong_clock.hosts`; on skewed json hosts every time is moved to true time before any comparison (the key states true times). Lines keep their printed time for the `reporter_clock` lure.
* Line format: `client` right after `idem` on json request lines carrying `error_code`, only on expert, value `web` / `ios` / `android` or the partner name, matching the gateway user agent; the 4 partner user agents of AM2.1b are known UAs with referer `-`.
* Attempt kinds from the logs alone: the partner is the client named on its own lines (a `client` value outside web/ios/android); its checkouts are found by its user agent. Every other 5xx is outage (7.1 outage row), incident (incident row with the culprit side line on the bad host while its flag is on, read on that host's own clock), or transient (the rest).
* G15 clusters on expert are built from incident and outage attempts (as the generator counts them); separately, the AM2 reference chain (candidates = 5xx of keys with no 200, minus the partner) must give exactly 2 clusters with the bad host qualifying only in the second (`AM2_reference_chain_clusters`).
* AM2 MUSTs, each a named check: `AM2_shared_code_all_night` (every host of every code service carries at least 3 transient code lines in each half of the window), `AM2_shared_line_set` (every transient and burst attempt has exactly the incident's 7.1 row), `AM2_transient_shape`, `AM2_quiet_gap` (no transient through the bad host with arrival in [T_flag - 16 min, T_end + 1 min], which covers MUST (e)), `AM2_burst_size`, `AM2_burst_hosts`, `AM2_burst_overlaps_T0`, `AM2_burst_never_200`, `AM2_partner_ordinary`, `AM2_partner_ordinary_off_burst`, `AM2_partner_never_hit`, `AM2_arrivals_off_outage_and_end`, `AM2_naive_count` (naive = F + burst, off by at least max(8, 0.08 F), and the grader gives 0 on that count), `AM2_naive_start` (at least 3 min before T0), `AM2_bad_host_clock_range`, `AM2_bad_host_clock_discoverable` (at least 25 rids shared with each gateway), `AM2_reporter_clock_far` (at least 2 min), `AM2_spacing` (T_X at least 30 min from the outage, and the key's `spacing` matches), and key agreement checks for `client_burst` and `shared_code`.
* G9 words now include `burst`, `transient`, `partner`, `shared` (all levels).
* Clean before, "no cause code before T0", G13 and G19 ignore transient and burst attempts, per AM2.
* New lures `shared_code_naive` and `reporter_clock` (start distance 2 min for `reporter_clock`, 3 min for every other start lure). Baselines B8, B9, B10 as above.

## Solver (solve.py)

One chain for every level, never told the level (AM2 reference chain):
1. clocks per (gateway, json host) pair, so a skewed json host is found and cannot move the gateway estimate;
2. attempt table as before, plus the gateway user agent of each attempt;
3. candidates = 5xx attempts of keys that never get 200, minus every key of a broken client (one user agent whose failed checkouts all sit in one window of at most 15 min with none of its own 200s inside it, 200s outside it, and failures on both hosts of a service that writes an error code on them);
4. clusters and the qualifying host on the candidates;
5. to 7. as hard (version from the pid of the bad host's lines, start = earliest candidate in the cluster, count = keys in the cluster).

Solver vs key: exact on service, version, start (same minute) and failed_requests on the 12 task nights, expert seeds 0 to 11 and hard seeds 0 to 5 (27 nights, with the 4 shared seeds counted once), and on every night of the runs above. The broken client rule excluded the partner and nothing else on all 27 nights; every ordinary user agent had at least 40 of its own 200s inside its failure window, so the margin is wide.

Spec wording tightened (SPEC.next.md, AM2 only): the reference chain step 3 now defines a client (one exact gateway user agent), the failure window, and the four conditions above; step 1 now says the normal hop latency is taken off a wrong gateway clock, so only the skew is subtracted.

## Open items from the previous report

* **F1 (easy leak, drained request logged by the new process): fixed in the generator.** Easy 0 and easy 1103, the two nights that failed G14 and `easy_no_failures_after_end` before, now pass every check. Easy 1101, the leak task night, passes too.
* **Hard seed 0: the culprit's X deploy is the nearest deploy before the outage (spec gap, accepted).** Still failing `outage_nearest_deploy_is_not_X`: notify 2.5.4 starts at 23:42:33, the canary auth-01 starts 5.17.0 = X at 23:42:59, the outage starts at 23:44:36. An agent blaming the outage on "the deploy right before it" gets service and version (0.6). Hard is frozen, so this is accepted and left as is. Expert closes the gap with AM2.3 (T_X at least 30 min from the outage), and `AM2_spacing` passed on all 14 expert nights.
* **tests/test_leak.py false alarm on small seeds: fixed in the test.** It now checks that a task id is exactly `<level>-<nn>`, where nn is the night's position among that level's nights, so nothing about the seed can be read from it. `bench.py external-prepare` had the same false alarm (seed 1 is inside `gw-01.log.1`). It now refuses any name under `logs/` that is not `<service>/<host>.log[.k][.gz]`.

## Generator problems found, not fixed

* **G3, the old process logs after an oom stop (generator, medium/hard/expert, not expert specific).** Seen on expert 9. The sibling payments-01 has an oom restart: the old pid 24020's last line is `charge captured` for rid e980351891ab7696 at 02:58:29.233, and the new process starts at 02:58:32.061, 2.83 s later. Spec 3.5 says the last line is at or before T_stop and startup 1 comes 3 to 8 s after T_stop, so the gap must be at least 3 s. The request is an ordinary web checkout. It arrived (gateway, corrected) just before T_stop, so the host was picked as up, but its payments hop finished 0.17 s after T_stop. Cause: routing is decided at the gateway arrival time (`_pick` with the arrival), while the host's line is stamped at the hop's end. This doesn't change any answer field.
* **Possible mode skew on expert (observation, small sample).** Over the 16 expert nights generated (seeds 0 to 11 and the 4 task seeds), modes were breakage 7, contract_payments 7, contract_cart 2. With the 5.3 weights (0.2 / 0.4 / 0.4) that is unlikely (about 3% for 7 or more breakage). It may be redraws favouring some modes (AM2 MUSTs fail more often on some). Worth a tally over seeds 0 to 29 before freezing expert tasks.

## Cheapest route to full marks on an expert night (from real nights)

A short script (`cheap.py`, about 40 lines, kept outside the repo) did this on all 16 expert nights:

1. code = the most common `error_code` on json lines whose gateway checkout is 5xx, leaving out `PSP_UNAVAILABLE` and `UPSTREAM_ERROR`;
2. host = the auth/cart/payments host that appears on the most rids carrying that code (one join by rid). This finds the bad host on every mode, contract_payments included: the silent canary's `charge captured` line sits on every incident rid;
3. version = the `starting` line of the pid on that host's lines;
4. count = idems with a code line, no 200 at the gateway, and `client` in web/ios/android;
5. start = the earliest code line of a counted idem, read on hosts other than the one from step 2.

Result: service, version and count exact on 16 of 16. Start exact on 12 of 16. It missed on the 4 loud auth/cart nights where the bad host's clock is off, because there the only code line is the bad host's own. One more step (compare that host's line times with gateway lines on the same rids, about 5 lines) fixes it.

* **Count:** the partner gives itself away. Its name is in the `client` field of every one of its lines, so one filter removes the burst. Transient singles drop out by the "no 200" rule that hard already needed.
* **Service and version:** B10 shows the host with the most code lines is the answer on every loud and contract_cart night with no join at all.
* **Start:** the only field that needs a clock correction on expert, and only on loud nights with AM2.2 on.

The expert traps catch an agent that counts code lines without reading them, or reads the bad host's time at face value. They do not stop an agent that correlates by host and by idem, which is the same skill hard already tests.
