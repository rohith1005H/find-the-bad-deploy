# Validation, version 2

Generator (`generate.py`), blind solver (`solve.py`) and checker (`validate.py`) run together for the first time on 2026-12-06.
Raw per-night rows: `results/validation.json` (version 1's results are in `results/v1/`).

Runs: the 12 frozen task nights (`validate.py --tasks`), plus a sweep of seeds 0 to 9 at every level and seeds 10 to 19 on hard (40 nights).
Seeds 0 to 29 were not run (about 1 minute per night, at most 2 nights at a time), so the "means over seeds 0..29" MUSTs of 7.2 are measured on these 40 nights only.

## Pass counts

| set | before checker fixes | after |
|---|---|---|
| frozen 12 | 2/12 | 10/12 (easy 3/4, medium 4/4, hard 3/4) |
| sweep 40 | not run before | 38/40 (easy 9/10, medium 10/10, hard 19/20) |

The solver scores 1.0 against the key on all 52 nights.
The 4 nights still failing are generator or spec problems, listed below. They are not checker mistakes.
## Frozen task nights

| level/mode | nights | pass all | solver 1.0 | lines | failed_requests | redraws mean/max | failing checks |
|---|---|---|---|---|---|---|---|
| easy/all | 4 | 3 | 4 | 158077..220889 | 127..217 | 2.5/7 | G14_only_X_with_flag_fails, easy_no_failures_after_end |
| easy/breakage | 2 | 2 | 2 | 199932..218127 | 127..188 | 1.0/2 | - |
| easy/leak | 2 | 1 | 2 | 158077..220889 | 201..217 | 4.0/7 | G14_only_X_with_flag_fails, easy_no_failures_after_end |
| medium/all | 4 | 4 | 4 | 161615..207402 | 66..124 | 0.0/0 | - |
| medium/breakage | 4 | 4 | 4 | 161615..207402 | 66..124 | 0.0/0 | - |
| hard/all | 4 | 3 | 4 | 170864..201718 | 69..141 | 0.25/1 | outage_nearest_deploy_is_not_X |
| hard/breakage | 1 | 0 | 1 | 186774..186774 | 96..96 | 1.0/1 | outage_nearest_deploy_is_not_X |
| hard/contract_cart | 1 | 1 | 1 | 182520..182520 | 106..106 | 0.0/0 | - |
| hard/contract_payments | 2 | 2 | 2 | 170864..201718 | 69..141 | 0.0/0 | - |

| approach | easy/all | medium/all | hard/all |
|---|---|---|---|
| B1 | 0.40 | 0.40 | 0.40 |
| B3_auth | 0.00 | 0.07 | 0.07 |
| B3_cart | 0.15 | 0.07 | 0.07 |
| B3_payments | 0.15 | 0.15 | 0.15 |
| B4 | 0.80 | 0.42 | 0.00 |
| B5 | 1.00 | 0.40 | 0.40 |
| B6a | 1.00 | 0.62 | 0.47 |
| B6b | - | - | 0.40 |
| B7 | - | 0.70 | 0.70 |
| canary_deploy_start | - | 0.80 | 0.80 |
| count_keys_any_5xx | 0.80 | 0.80 | 0.80 |
| count_no_late | 0.80 | 0.80 | 0.80 |
| count_rids | 0.80 | 0.80 | 0.80 |
| count_with_declined | 0.80 | 0.80 | 0.80 |
| count_with_outage | - | - | 0.80 |
| ending | - | - | 0.40 |
| error_text | - | - | 0.40 |
| gz_files | 0.60 | 0.60 | 0.60 |
| loudest_service | 0.70 | 0.70 | 0.70 |
| nearest_deploy | - | 0.40 | 0.40 |
| noisiest_checkout | - | 0.70 | 0.70 |
| outage | - | - | 0.20 |
| reporter | - | - | 0.40 |
| service_latest_startup | - | 0.70 | 0.70 |
| wrong_clock | - | - | 0.80 |

## Sweep (seeds 0-9 every level, 10-19 hard)

| level/mode | nights | pass all | solver 1.0 | lines | failed_requests | redraws mean/max | failing checks |
|---|---|---|---|---|---|---|---|
| easy/all | 10 | 9 | 10 | 174693..224435 | 120..346 | 0.4/3 | G14_only_X_with_flag_fails, easy_no_failures_after_end |
| easy/breakage | 4 | 4 | 4 | 174693..197194 | 120..172 | 0.25/1 | - |
| easy/leak | 6 | 5 | 6 | 176450..224435 | 140..346 | 0.5/3 | G14_only_X_with_flag_fails, easy_no_failures_after_end |
| medium/all | 10 | 10 | 10 | 160761..229009 | 62..125 | 0.0/0 | - |
| medium/breakage | 10 | 10 | 10 | 160761..229009 | 62..125 | 0.0/0 | - |
| hard/all | 20 | 19 | 20 | 160330..227002 | 48..146 | 0.75/4 | outage_nearest_deploy_is_not_X |
| hard/breakage | 5 | 4 | 5 | 171056..198320 | 59..101 | 0.6/1 | outage_nearest_deploy_is_not_X |
| hard/contract_cart | 5 | 5 | 5 | 160330..198380 | 53..113 | 0.6/2 | - |
| hard/contract_payments | 10 | 10 | 10 | 168653..227002 | 48..146 | 0.9/4 | - |

| approach | easy/all | medium/all | hard/all |
|---|---|---|---|
| B1 | 0.40 | 0.40 | 0.40 |
| B3_auth | 0.03 | 0.09 | 0.04 |
| B3_cart | 0.15 | 0.06 | 0.07 |
| B3_payments | 0.12 | 0.15 | 0.18 |
| B4 | 0.80 | 0.41 | 0.00 |
| B5 | 1.00 | 0.40 | 0.40 |
| B6a | 1.00 | 0.61 | 0.45 |
| B6b | - | - | 0.40 |
| B7 | - | 0.70 | 0.70 |
| canary_deploy_start | - | 0.80 | 0.80 |
| count_keys_any_5xx | 0.80 | 0.80 | 0.80 |
| count_no_late | 0.80 | 0.80 | 0.80 |
| count_rids | 0.80 | 0.80 | 0.80 |
| count_with_declined | 0.80 | 0.80 | 0.80 |
| count_with_outage | - | - | 0.80 |
| ending | - | - | 0.40 |
| error_text | - | - | 0.40 |
| gz_files | 0.60 | 0.60 | 0.60 |
| loudest_service | 0.70 | 0.70 | 0.70 |
| nearest_deploy | - | 0.40 | 0.40 |
| noisiest_checkout | - | 0.70 | 0.70 |
| outage | - | - | 0.20 |
| reporter | - | - | 0.40 |
| service_latest_startup | - | 0.70 | 0.70 |
| wrong_clock | - | - | 0.80 |

## How to read the lazy approach table

Lure rows (lower case) put one lure into an otherwise correct answer, so each shows what falling for that one trap costs. For example, `loudest_service` = 0.70 means the service is wrong but the other three fields are kept. Every lure scores below 1.0 on every night (G5).
Baselines (B rows) are whole lazy answers, per SPEC.next.md 7.2:
* B1, the loudest service: the start and count are given, so 0.40 means 0 on both service and version.
* B3, constants: at most 0.18 per level.
* B4, the shallow investigator: service = most error lines on 5xx rids, nearest deploy before the first printed 5xx, count = 5xx rids. It scores 0.00 on hard and about 0.41 on medium (loud nights give away the service, but the version is the sibling's X−1, the start is fine on some nights and the count is rids).
* B5, the nearest deploy before the first failure: 1.00 on easy (control), 0.40 on medium and hard, so 0 on service and version on every night.
* B6a / B6b, careful but without host correlation: 0.40 on every contract night, so 0 on service and version. On hard breakage nights B6a gets the service (0.7) but never the version.
* B7, the right service with the service-level latest startup: 0.70, so the version is always wrong (it is the sibling's X−1).

Shortcuts that look only at services, deploys, the loudest or noisiest line, or the latest startup do not pay on medium or hard. The one exception found is below (outage-nearest deploy on hard seed 0).

## Checker fixes (validate.py)
1. `easy_end_restarts` / `easy_no_failures_after_end`: `end_times` is the drain's SIGTERM line. The new process starts 1.5 to 3.5 s later, and in-flight requests may fail on the old pid until then. (Before: startup expected exactly at `end_times`, and every drained request was counted as a failure.)
2. `story_sibling_oom_gap`: the old pid's last line can be up to a heartbeat interval before it stops, so the allowed gap is 3 to 68 s (before: 3 to 13 s).
3. `story_clean_before`: an auth canary's routing is invisible (auth logs problems only), so for auth only "no 5xx" is checked. The 500-attempt count is checked for cart and payments.
4. `flag_scenery_count`: the near event is not counted among the 6 to 15 scenery events (the key's `flag.scenery` doesn't count it either).
5. `flag_never_set_before`: the sibling's line of the T_flag event itself may come 0.5 to 3 s before the canary's. Only an earlier event setting the bad flag fails.
6. `flag_one_near_event`: checks the designated near event (key `flag.near_event`). Plain scenery may also land in the 10-minute window.
7. G14 flag state and `story_no_failures_after_T_end` are judged at the request's start (`time − dur_ms`), so a request in flight at the flag-off is allowed.
8. The outage lure is split in two: `outage_nearest_deploy_is_not_X` (hard: the latest startup before the outage is the culprit's X) and `outage_lure_is_nearest_deploy` (soft, reported only).

The `key_schema` check passed on every night, so no key field name changes were needed.

## Spec wording changed (SPEC.next.md)
oom gap as seen in the logs (3.5); bad flag "never set before" and the near-event wording (3.7); the clean-before routing for an auth canary (5.4); T_end and in-flight requests (terms); the meaning of `end_times` (8).

## Generator or spec problems found, not fixed
* **G1, drained request logged by the new process (generator, easy leak).** Seen on easy 1103 and easy 0. A request in flight at the end drain writes its `DB_POOL_TIMEOUT` line with the NEW pid (running the fix or rollback version), stamped after startup 1 and before `db pool ready`.
  * easy 1103: payments-02 SIGTERM at 04:57:36.267, startup pid 35596 version 3.8.1 at 04:57:38.166, then rid 55aa9a21f306ab24 `DB_POOL_TIMEOUT` with pid 35596 at 04:57:38.171 (arrival 04:57:35.61).
  * easy 0: rid fc236e0da1f0fec6, payments-01 pid 21944 running 3.3.8, at 02:44:38.042.
  * It fails G14 and "failures stop at restart". It does not change any answer field (the solver and the key agree).
* **G2, the culprit's X deploy can be the nearest deploy before the outage (spec gap, hard).** The spec puts T_X anywhere in [window start + 15 min, T_flag − 90 min] and does not keep it away from the outage.
  * hard 0 (a frozen task, loud auth): notify 2.5.4 (the pre-outage deploy) starts at 23:42:33, then the canary auth-01 starts **5.17.0 = X** at 23:42:59, and the outage starts at 23:44:36. An agent that blames the outage burst on "the deploy right before it" gets service and version right (0.6).
  * hard 13: the latest startup before the outage is auth 1.20.0, not the pre-outage deploy (harmless, but the key's `outage` lure is not what a lazy reader computes).
  * Suggested rule: T_X at least 30 min from the outage, and the pre-outage deploy is the latest startup before O_s.
* **tests/test_leak.py fails on the current uncommitted tasks.py.** `assert str(seed) not in slug`: seed 0 is `hard-03` and seed 4 is `hard-04`. The digit match is a false alarm (there's no real leak), but the test will stay red until the test or the seeds change. Not my files.

## Cheapest route to full marks on a hard night (from real nights)
Tested on hard 3301 (contract_payments), hard 3 (contract_cart) and hard 0 (loud auth). It gave exactly the key on all three (service, version, start, count):

1. List the error codes per service: the contract code (`CHARGE_REJECTED` / `ORDER_RESULT_INVALID`) or the loud code shows up next to the outage's `PSP_UNAVAILABLE`.
2. Find the host.
   * contract_cart and loud nights: `grep CHARGE_REJECTED` (or the loud code) shows it on **one host only**, the canary. One grep gives service and host.
   * contract_payments: take the rids of `ORDER_RESULT_INVALID` and grep them in payments. Every one is a `charge captured` line on the canary. That's one pipeline.
3. `grep starting` on that host: its latest startup before the first failure is X.
4. A 10-line script: take the idems on the code's lines, minus idems with any 200 checkout line at the gateway. That gives the count; the earliest code line of a failed idem gives the start.

That is 4 deliberate steps, with no clock correction and no clustering: the code lines are on true-clock json hosts and already pick out only deploy-cluster attempts.
None of the lures catch this route, because it never looks at deploys by time, at loudness, or at the reporter's error text.

* **Service:** one grep gives it away on contract_cart and loud nights (the culprit's own code is on the canary only, by design of 2.4). On contract_payments it takes one join, not one grep.
* **Version:** never one grep; it takes host, then startup (two greps).
* **Start:** not one grep. The first 5xx in the gateway is the outage, and the wrong clock shifts gateway times. But the first contract or loud code line is within 1 minute (G4d).
* **Count:** not one grep. `grep -c` of the code gives the rid count, which is the `count_rids` lure (at least 10% high). It needs the idem minus 200 step.

The hard part of a hard night is knowing to correlate by host and by idem, not the amount of work. Anyone who thinks "which host do the failing requests go through" gets there in minutes.
