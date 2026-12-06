# Find the bad deploy: results

Error runs are listed at the end and excluded from every mean. A model name followed by an agent in brackets, e.g. `(external_unsandboxed)`, was not run on the sandboxed claude_cli harness.

## Mean reward per level

Cell: mean reward (runs, share of perfect 1.0 runs).

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| claude-haiku-5-5 | 1.000 (1, 100%) | 1.000 (2, 100%) | 0.700 (4, 50%) | 0.300 (4, 0%) | 0.636 (11, 45%) |
| claude-sonnet-5-5 | 1.000 (1, 100%) | 1.000 (2, 100%) | 0.800 (4, 50%) | 0.950 (4, 75%) | 0.909 (11, 73%) |
| gemini-4-hydrogen (external_unsandboxed) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (4, 100%) | 1.000 (4, 100%) | 1.000 (8, 100%) |

## Mean reward per level and mode

| model | level | mode | mean | runs |
|---|---|---|---|---|
| claude-haiku-5-5 | easy | leak | 1.000 | 1 |
| claude-haiku-5-5 | medium | breakage | 1.000 | 2 |
| claude-haiku-5-5 | hard | breakage | 1.000 | 1 |
| claude-haiku-5-5 | hard | contract_cart | 0.400 | 1 |
| claude-haiku-5-5 | hard | contract_payments | 0.700 | 2 |
| claude-haiku-5-5 | expert | contract_cart | 0.000 | 2 |
| claude-haiku-5-5 | expert | contract_payments | 0.600 | 2 |
| claude-sonnet-5-5 | easy | leak | 1.000 | 1 |
| claude-sonnet-5-5 | medium | breakage | 1.000 | 2 |
| claude-sonnet-5-5 | hard | breakage | 1.000 | 1 |
| claude-sonnet-5-5 | hard | contract_cart | 1.000 | 1 |
| claude-sonnet-5-5 | hard | contract_payments | 0.600 | 2 |
| claude-sonnet-5-5 | expert | contract_cart | 0.900 | 2 |
| claude-sonnet-5-5 | expert | contract_payments | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | hard | breakage | 1.000 | 1 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_cart | 1.000 | 1 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_payments | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_cart | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_payments | 1.000 | 2 |

## Per field accuracy

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| claude-haiku-5-5 | 64% | 64% | 64% | 64% |
| claude-sonnet-5-5 | 91% | 91% | 100% | 82% |
| gemini-4-hydrogen (external_unsandboxed) | 100% | 100% | 100% | 100% |

## Traps

Runs on nights where the trap (or always on catch/scenery) was present. *fell for* = the answer field matches that trap's lure (grader tolerance); *right* = the field matches the key.

| trap / field | model | runs | fell for | right |
|---|---|---|---|---|
| canary_deploy_start / start | claude-haiku-5-5 | 10 | 0% | 60% |
| canary_deploy_start / start | claude-sonnet-5-5 | 10 | 0% | 100% |
| canary_deploy_start / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| count_keys_any_5xx / failed_requests | claude-haiku-5-5 | 11 | 0% | 64% |
| count_keys_any_5xx / failed_requests | claude-sonnet-5-5 | 11 | 0% | 82% |
| count_keys_any_5xx / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| count_no_late / failed_requests | claude-haiku-5-5 | 11 | 9% | 64% |
| count_no_late / failed_requests | claude-sonnet-5-5 | 11 | 0% | 82% |
| count_no_late / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| count_rids / failed_requests | claude-haiku-5-5 | 11 | 0% | 64% |
| count_rids / failed_requests | claude-sonnet-5-5 | 11 | 0% | 82% |
| count_rids / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| count_with_declined / failed_requests | claude-haiku-5-5 | 11 | 0% | 64% |
| count_with_declined / failed_requests | claude-sonnet-5-5 | 11 | 0% | 82% |
| count_with_declined / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| count_with_outage / failed_requests | claude-haiku-5-5 | 8 | 0% | 50% |
| count_with_outage / failed_requests | claude-sonnet-5-5 | 8 | 0% | 75% |
| count_with_outage / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| decoy_host / service | claude-haiku-5-5 | 4 | 25% | 50% |
| decoy_host / service | claude-sonnet-5-5 | 4 | 0% | 100% |
| decoy_host / service | gemini-4-hydrogen (external_unsandboxed) | 4 | 0% | 100% |
| decoy_host / version | claude-haiku-5-5 | 4 | 25% | 50% |
| decoy_host / version | claude-sonnet-5-5 | 4 | 0% | 100% |
| decoy_host / version | gemini-4-hydrogen (external_unsandboxed) | 4 | 0% | 100% |
| ending / service | claude-haiku-5-5 | 5 | 40% | 40% |
| ending / service | claude-sonnet-5-5 | 5 | 20% | 80% |
| ending / service | gemini-4-hydrogen (external_unsandboxed) | 5 | 0% | 100% |
| ending / version | claude-haiku-5-5 | 5 | 40% | 40% |
| ending / version | claude-sonnet-5-5 | 5 | 20% | 80% |
| ending / version | gemini-4-hydrogen (external_unsandboxed) | 5 | 0% | 100% |
| error_text / service | claude-haiku-5-5 | 3 | 33% | 0% |
| error_text / service | claude-sonnet-5-5 | 3 | 0% | 100% |
| error_text / service | gemini-4-hydrogen (external_unsandboxed) | 3 | 0% | 100% |
| error_text / version | claude-haiku-5-5 | 3 | 0% | 0% |
| error_text / version | claude-sonnet-5-5 | 3 | 0% | 100% |
| error_text / version | gemini-4-hydrogen (external_unsandboxed) | 3 | 0% | 100% |
| gz_files / failed_requests | claude-haiku-5-5 | 11 | 0% | 64% |
| gz_files / failed_requests | claude-sonnet-5-5 | 11 | 0% | 82% |
| gz_files / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| gz_files / start | claude-haiku-5-5 | 11 | 0% | 64% |
| gz_files / start | claude-sonnet-5-5 | 11 | 0% | 100% |
| gz_files / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| loudest_service / service | claude-haiku-5-5 | 11 | 0% | 64% |
| loudest_service / service | claude-sonnet-5-5 | 11 | 0% | 91% |
| loudest_service / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| nearest_deploy / service | claude-haiku-5-5 | 10 | 30% | 60% |
| nearest_deploy / service | claude-sonnet-5-5 | 10 | 10% | 90% |
| nearest_deploy / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| nearest_deploy / version | claude-haiku-5-5 | 10 | 30% | 60% |
| nearest_deploy / version | claude-sonnet-5-5 | 10 | 10% | 90% |
| nearest_deploy / version | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| noisiest_checkout / service | claude-haiku-5-5 | 10 | 20% | 60% |
| noisiest_checkout / service | claude-sonnet-5-5 | 10 | 10% | 90% |
| noisiest_checkout / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| outage / service | claude-haiku-5-5 | 8 | 0% | 50% |
| outage / service | claude-sonnet-5-5 | 8 | 0% | 88% |
| outage / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| outage / start | claude-haiku-5-5 | 8 | 0% | 50% |
| outage / start | claude-sonnet-5-5 | 8 | 0% | 100% |
| outage / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| outage / version | claude-haiku-5-5 | 8 | 0% | 50% |
| outage / version | claude-sonnet-5-5 | 8 | 0% | 88% |
| outage / version | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| reporter / service | claude-haiku-5-5 | 7 | 43% | 43% |
| reporter / service | claude-sonnet-5-5 | 7 | 14% | 86% |
| reporter / service | gemini-4-hydrogen (external_unsandboxed) | 7 | 0% | 100% |
| reporter / version | claude-haiku-5-5 | 7 | 43% | 43% |
| reporter / version | claude-sonnet-5-5 | 7 | 14% | 86% |
| reporter / version | gemini-4-hydrogen (external_unsandboxed) | 7 | 0% | 100% |
| reporter_clock / start | claude-haiku-5-5 | 4 | 0% | 0% |
| reporter_clock / start | claude-sonnet-5-5 | 4 | 0% | 100% |
| reporter_clock / start | gemini-4-hydrogen (external_unsandboxed) | 4 | 0% | 100% |
| service_latest_startup / version | claude-haiku-5-5 | 10 | 0% | 60% |
| service_latest_startup / version | claude-sonnet-5-5 | 10 | 0% | 90% |
| service_latest_startup / version | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| shared_code_naive / failed_requests | claude-haiku-5-5 | 4 | 75% | 0% |
| shared_code_naive / failed_requests | claude-sonnet-5-5 | 4 | 0% | 75% |
| shared_code_naive / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 4 | 0% | 100% |
| shared_code_naive / start | claude-haiku-5-5 | 4 | 100% | 0% |
| shared_code_naive / start | claude-sonnet-5-5 | 4 | 0% | 100% |
| shared_code_naive / start | gemini-4-hydrogen (external_unsandboxed) | 4 | 0% | 100% |
| wrong_clock / start | claude-haiku-5-5 | 8 | 25% | 50% |
| wrong_clock / start | claude-sonnet-5-5 | 8 | 0% | 100% |
| wrong_clock / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |

## Spread per task

Across all models and tries. **no signal** = every run scored the same.

| task | traps | runs | mean | min | max | |
|---|---|---|---|---|---|---|
| easy-01 | retries | 2 | 1.000 | 1.00 | 1.00 | **no signal** |
| expert-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 3 | 0.667 | 0.00 | 1.00 |  |
| expert-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 3 | 0.867 | 0.60 | 1.00 |  |
| expert-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 3 | 0.600 | 0.00 | 1.00 |  |
| expert-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, shared_code, client_burst, reporter_clock, decoy_host | 3 | 0.867 | 0.60 | 1.00 |  |
| hard-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 3 | 0.733 | 0.40 | 1.00 |  |
| hard-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock | 3 | 0.800 | 0.40 | 1.00 |  |
| hard-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, outage, wrong_clock | 3 | 1.000 | 1.00 | 1.00 | **no signal** |
| hard-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 3 | 0.800 | 0.40 | 1.00 |  |
| medium-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 2 | 1.000 | 1.00 | 1.00 | **no signal** |
| medium-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 2 | 1.000 | 1.00 | 1.00 | **no signal** |

## Cost, tokens, steps, time

| model | runs | mean steps | mean prompt tokens | mean completion tokens | total cost USD | mean seconds |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 11 | 26.4 | 1848797 | 172 | 1.2335 | 292.5 |
| claude-sonnet-5-5 | 11 | 20.5 | 1151014 | 205 | 5.1779 | 202.7 |
| gemini-4-hydrogen (external_unsandboxed) | 8 | 30.9 | n/a | n/a | n/a | 431.0 |

## Error runs (0)

None.
