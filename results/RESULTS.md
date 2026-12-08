# Find the bad deploy: results

Error runs are listed at the end and excluded from every mean. A model name followed by an agent in brackets, e.g. `(external_unsandboxed)`, was not run on the sandboxed claude_cli harness.

## Mean reward per level

Cell: mean reward (runs, share of perfect 1.0 runs).

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| claude-haiku-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.700 (12, 50%) | 0.500 (12, 0%) | 0.733 (36, 50%) |
| claude-sonnet-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.933 (12, 83%) | 0.950 (12, 75%) | 0.961 (36, 86%) |
| gemini-4-hydrogen (external_unsandboxed) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (8, 100%) | 1.000 (8, 100%) | 1.000 (16, 100%) |

## Mean reward per level and mode

| model | level | mode | mean | runs |
|---|---|---|---|---|
| claude-haiku-5-5 | easy | breakage | 1.000 | 3 |
| claude-haiku-5-5 | easy | leak | 1.000 | 3 |
| claude-haiku-5-5 | medium | breakage | 1.000 | 6 |
| claude-haiku-5-5 | hard | breakage | 1.000 | 3 |
| claude-haiku-5-5 | hard | contract_cart | 0.600 | 3 |
| claude-haiku-5-5 | hard | contract_payments | 0.600 | 6 |
| claude-haiku-5-5 | expert | contract_cart | 0.400 | 6 |
| claude-haiku-5-5 | expert | contract_payments | 0.600 | 6 |
| claude-sonnet-5-5 | easy | breakage | 1.000 | 3 |
| claude-sonnet-5-5 | easy | leak | 1.000 | 3 |
| claude-sonnet-5-5 | medium | breakage | 1.000 | 6 |
| claude-sonnet-5-5 | hard | breakage | 1.000 | 3 |
| claude-sonnet-5-5 | hard | contract_cart | 1.000 | 3 |
| claude-sonnet-5-5 | hard | contract_payments | 0.867 | 6 |
| claude-sonnet-5-5 | expert | contract_cart | 0.933 | 6 |
| claude-sonnet-5-5 | expert | contract_payments | 0.967 | 6 |
| gemini-4-hydrogen (external_unsandboxed) | hard | breakage | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_cart | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_payments | 1.000 | 4 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_cart | 1.000 | 4 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_payments | 1.000 | 4 |

## Per field accuracy

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| claude-haiku-5-5 | 78% | 78% | 67% | 67% |
| claude-sonnet-5-5 | 97% | 97% | 94% | 94% |
| gemini-4-hydrogen (external_unsandboxed) | 100% | 100% | 100% | 100% |

## Traps

Runs on nights where the trap (or always on catch/scenery) was present. *fell for* = the answer field matches that trap's lure (grader tolerance); *right* = the field matches the key.

| trap / field | model | runs | fell for | right |
|---|---|---|---|---|
| canary_deploy_start / start | claude-haiku-5-5 | 30 | 0% | 60% |
| canary_deploy_start / start | claude-sonnet-5-5 | 30 | 0% | 93% |
| canary_deploy_start / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_keys_any_5xx / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_keys_any_5xx / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_keys_any_5xx / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_no_late / failed_requests | claude-haiku-5-5 | 36 | 6% | 67% |
| count_no_late / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_no_late / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_rids / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_rids / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_rids / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_with_declined / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_with_declined / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_with_declined / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_with_outage / failed_requests | claude-haiku-5-5 | 24 | 0% | 50% |
| count_with_outage / failed_requests | claude-sonnet-5-5 | 24 | 0% | 92% |
| count_with_outage / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| decoy_host / service | claude-haiku-5-5 | 12 | 8% | 83% |
| decoy_host / service | claude-sonnet-5-5 | 12 | 0% | 100% |
| decoy_host / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| decoy_host / version | claude-haiku-5-5 | 12 | 8% | 83% |
| decoy_host / version | claude-sonnet-5-5 | 12 | 0% | 100% |
| decoy_host / version | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| ending / service | claude-haiku-5-5 | 15 | 33% | 60% |
| ending / service | claude-sonnet-5-5 | 15 | 7% | 93% |
| ending / service | gemini-4-hydrogen (external_unsandboxed) | 10 | 0% | 100% |
| ending / version | claude-haiku-5-5 | 15 | 33% | 60% |
| ending / version | claude-sonnet-5-5 | 15 | 7% | 93% |
| ending / version | gemini-4-hydrogen (external_unsandboxed) | 10 | 0% | 100% |
| error_text / service | claude-haiku-5-5 | 9 | 11% | 56% |
| error_text / service | claude-sonnet-5-5 | 9 | 0% | 100% |
| error_text / service | gemini-4-hydrogen (external_unsandboxed) | 6 | 0% | 100% |
| error_text / version | claude-haiku-5-5 | 9 | 0% | 56% |
| error_text / version | claude-sonnet-5-5 | 9 | 0% | 100% |
| error_text / version | gemini-4-hydrogen (external_unsandboxed) | 6 | 0% | 100% |
| gz_files / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| gz_files / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| gz_files / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| gz_files / start | claude-haiku-5-5 | 36 | 0% | 67% |
| gz_files / start | claude-sonnet-5-5 | 36 | 0% | 94% |
| gz_files / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| loudest_service / service | claude-haiku-5-5 | 36 | 0% | 78% |
| loudest_service / service | claude-sonnet-5-5 | 36 | 0% | 97% |
| loudest_service / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| nearest_deploy / service | claude-haiku-5-5 | 30 | 23% | 73% |
| nearest_deploy / service | claude-sonnet-5-5 | 30 | 3% | 97% |
| nearest_deploy / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| nearest_deploy / version | claude-haiku-5-5 | 30 | 23% | 73% |
| nearest_deploy / version | claude-sonnet-5-5 | 30 | 3% | 97% |
| nearest_deploy / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| noisiest_checkout / service | claude-haiku-5-5 | 30 | 17% | 73% |
| noisiest_checkout / service | claude-sonnet-5-5 | 30 | 3% | 97% |
| noisiest_checkout / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / service | claude-haiku-5-5 | 24 | 0% | 67% |
| outage / service | claude-sonnet-5-5 | 24 | 0% | 96% |
| outage / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / start | claude-haiku-5-5 | 24 | 0% | 50% |
| outage / start | claude-sonnet-5-5 | 24 | 0% | 92% |
| outage / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / version | claude-haiku-5-5 | 24 | 0% | 67% |
| outage / version | claude-sonnet-5-5 | 24 | 0% | 96% |
| outage / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| reporter / service | claude-haiku-5-5 | 21 | 33% | 62% |
| reporter / service | claude-sonnet-5-5 | 21 | 5% | 95% |
| reporter / service | gemini-4-hydrogen (external_unsandboxed) | 14 | 0% | 100% |
| reporter / version | claude-haiku-5-5 | 21 | 33% | 62% |
| reporter / version | claude-sonnet-5-5 | 21 | 5% | 95% |
| reporter / version | gemini-4-hydrogen (external_unsandboxed) | 14 | 0% | 100% |
| reporter_clock / start | claude-haiku-5-5 | 12 | 0% | 0% |
| reporter_clock / start | claude-sonnet-5-5 | 12 | 8% | 83% |
| reporter_clock / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| service_latest_startup / version | claude-haiku-5-5 | 30 | 0% | 73% |
| service_latest_startup / version | claude-sonnet-5-5 | 30 | 0% | 97% |
| service_latest_startup / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| shared_code_naive / failed_requests | claude-haiku-5-5 | 12 | 67% | 0% |
| shared_code_naive / failed_requests | claude-sonnet-5-5 | 12 | 0% | 92% |
| shared_code_naive / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| shared_code_naive / start | claude-haiku-5-5 | 12 | 58% | 0% |
| shared_code_naive / start | claude-sonnet-5-5 | 12 | 0% | 83% |
| shared_code_naive / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| wrong_clock / start | claude-haiku-5-5 | 24 | 8% | 50% |
| wrong_clock / start | claude-sonnet-5-5 | 24 | 4% | 92% |
| wrong_clock / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |

## Spread per task

Across all models and tries. **no signal** = every run scored the same.

| task | traps | runs | mean | min | max | |
|---|---|---|---|---|---|---|
| easy-01 | retries | 6 | 1.000 | 1.00 | 1.00 | **no signal** |
| easy-02 | retries | 6 | 1.000 | 1.00 | 1.00 | **no signal** |
| expert-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 8 | 0.750 | 0.00 | 1.00 |  |
| expert-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 8 | 0.850 | 0.60 | 1.00 |  |
| expert-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 8 | 0.750 | 0.00 | 1.00 |  |
| expert-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, shared_code, client_burst, reporter_clock, decoy_host | 8 | 0.825 | 0.60 | 1.00 |  |
| hard-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 8 | 0.825 | 0.40 | 1.00 |  |
| hard-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock | 8 | 0.850 | 0.40 | 1.00 |  |
| hard-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, outage, wrong_clock | 8 | 1.000 | 1.00 | 1.00 | **no signal** |
| hard-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 8 | 0.775 | 0.40 | 1.00 |  |
| medium-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 6 | 1.000 | 1.00 | 1.00 | **no signal** |
| medium-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 6 | 1.000 | 1.00 | 1.00 | **no signal** |

## Cost, tokens, steps, time

| model | runs | mean steps | mean prompt tokens | mean completion tokens | total cost USD | mean seconds |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 36 | 23.2 | 1528304 | 158 | 3.2530 | 189.9 |
| claude-sonnet-5-5 | 36 | 18.3 | 928514 | 256 | 14.1607 | 143.4 |
| gemini-4-hydrogen (external_unsandboxed) | 16 | 31.2 | n/a | n/a | n/a | 398.6 |

## Error runs (0)

None.
