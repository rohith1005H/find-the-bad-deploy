# Find the bad deploy: results

Error runs are listed at the end and excluded from every mean. A model name followed by an agent in brackets, e.g. `(external_unsandboxed)`, was not run on the sandboxed claude_cli harness.

## Mean reward per level

Cell: mean reward (runs, share of perfect 1.0 runs).

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| claude-haiku-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.700 (12, 50%) | 0.500 (12, 0%) | 0.733 (36, 50%) |
| claude-sonnet-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.933 (12, 83%) | 0.950 (12, 75%) | 0.961 (36, 86%) |
| gemini-4-hydrogen (antigravity_cli) | 1.000 (4, 100%) | 1.000 (4, 100%) | 1.000 (8, 100%) | 1.000 (8, 100%) | 1.000 (24, 100%) |
| gemini-4-hydrogen (external_unsandboxed) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (8, 100%) | 1.000 (8, 100%) | 1.000 (16, 100%) |
| gemma4:e2b (ollama_local) | 0.100 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.100 (4, 0%) |
| minimaxai/minimax-m3.1-flash (openai_compatible) | 1.000 (1, 100%) | 1.000 (1, 100%) | 0.400 (1, 0%) | n/a (0, n/a) | 0.800 (3, 67%) |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.000 (4, 0%) |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.200 (1, 0%) | 0.000 (1, 0%) | 0.050 (4, 0%) |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 0.100 (2, 0%) | 0.000 (2, 0%) | 0.092 (12, 0%) | 0.017 (12, 0%) | 0.054 (28, 0%) |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 0.850 (4, 50%) | 1.000 (4, 100%) | 0.350 (12, 0%) | 0.045 (11, 0%) | 0.390 (31, 19%) |
| poolside/laguna-xs-2.1 (openai_compatible) | 0.600 (1, 0%) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.000 (1, 0%) | 0.150 (4, 0%) |
| qwen3.5:4b (ollama_local) | 0.000 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.000 (4, 0%) |
| thinkingmachines/inkling-2-small (openai_compatible) | 1.000 (1, 100%) | 1.000 (1, 100%) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (2, 100%) |
| z-ai/glm-5.3-flash (openai_compatible) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) |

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
| gemini-4-hydrogen (antigravity_cli) | easy | breakage | 1.000 | 2 |
| gemini-4-hydrogen (antigravity_cli) | easy | leak | 1.000 | 2 |
| gemini-4-hydrogen (antigravity_cli) | medium | breakage | 1.000 | 4 |
| gemini-4-hydrogen (antigravity_cli) | hard | breakage | 1.000 | 2 |
| gemini-4-hydrogen (antigravity_cli) | hard | contract_cart | 1.000 | 2 |
| gemini-4-hydrogen (antigravity_cli) | hard | contract_payments | 1.000 | 4 |
| gemini-4-hydrogen (antigravity_cli) | expert | contract_cart | 1.000 | 4 |
| gemini-4-hydrogen (antigravity_cli) | expert | contract_payments | 1.000 | 4 |
| gemini-4-hydrogen (external_unsandboxed) | hard | breakage | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_cart | 1.000 | 2 |
| gemini-4-hydrogen (external_unsandboxed) | hard | contract_payments | 1.000 | 4 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_cart | 1.000 | 4 |
| gemini-4-hydrogen (external_unsandboxed) | expert | contract_payments | 1.000 | 4 |
| gemma4:e2b (ollama_local) | easy | breakage | 0.200 | 2 |
| gemma4:e2b (ollama_local) | easy | leak | 0.000 | 2 |
| minimaxai/minimax-m3.1-flash (openai_compatible) | easy | leak | 1.000 | 1 |
| minimaxai/minimax-m3.1-flash (openai_compatible) | medium | breakage | 1.000 | 1 |
| minimaxai/minimax-m3.1-flash (openai_compatible) | hard | contract_payments | 0.400 | 1 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | easy | leak | 0.000 | 1 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | medium | breakage | 0.000 | 1 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | hard | contract_payments | 0.000 | 1 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | expert | contract_cart | 0.000 | 1 |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | easy | leak | 0.000 | 1 |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | medium | breakage | 0.000 | 1 |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | hard | contract_payments | 0.200 | 1 |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | expert | contract_cart | 0.000 | 1 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | easy | breakage | 0.200 | 1 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | easy | leak | 0.000 | 1 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | medium | breakage | 0.000 | 2 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | hard | breakage | 0.000 | 3 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | hard | contract_cart | 0.067 | 3 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | hard | contract_payments | 0.150 | 6 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | expert | contract_cart | 0.033 | 6 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | expert | contract_payments | 0.000 | 6 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | easy | breakage | 1.000 | 2 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | easy | leak | 0.700 | 2 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | medium | breakage | 1.000 | 4 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | hard | breakage | 0.733 | 3 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | hard | contract_cart | 0.133 | 3 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | hard | contract_payments | 0.267 | 6 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert | contract_cart | 0.000 | 5 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert | contract_payments | 0.083 | 6 |
| poolside/laguna-xs-2.1 (openai_compatible) | easy | leak | 0.600 | 1 |
| poolside/laguna-xs-2.1 (openai_compatible) | medium | breakage | 0.000 | 1 |
| poolside/laguna-xs-2.1 (openai_compatible) | hard | contract_payments | 0.000 | 1 |
| poolside/laguna-xs-2.1 (openai_compatible) | expert | contract_cart | 0.000 | 1 |
| qwen3.5:4b (ollama_local) | easy | breakage | 0.000 | 2 |
| qwen3.5:4b (ollama_local) | easy | leak | 0.000 | 2 |
| thinkingmachines/inkling-2-small (openai_compatible) | easy | leak | 1.000 | 1 |
| thinkingmachines/inkling-2-small (openai_compatible) | medium | breakage | 1.000 | 1 |

## Per field accuracy

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| claude-haiku-5-5 | 78% | 78% | 67% | 67% |
| claude-sonnet-5-5 | 97% | 97% | 94% | 94% |
| gemini-4-hydrogen (antigravity_cli) | 100% | 100% | 100% | 100% |
| gemini-4-hydrogen (external_unsandboxed) | 100% | 100% | 100% | 100% |
| gemma4:e2b (ollama_local) | 0% | 0% | 50% | 0% |
| minimaxai/minimax-m3.1-flash (openai_compatible) | 67% | 67% | 100% | 100% |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 0% | 0% | 0% | 0% |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 0% | 0% | 25% | 0% |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 4% | 0% | 21% | 0% |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 39% | 35% | 35% | 48% |
| poolside/laguna-xs-2.1 (openai_compatible) | 25% | 25% | 0% | 0% |
| qwen3.5:4b (ollama_local) | 0% | 0% | 0% | 0% |
| thinkingmachines/inkling-2-small (openai_compatible) | 100% | 100% | 100% | 100% |
| z-ai/glm-5.3-flash (openai_compatible) | n/a | n/a | n/a | n/a |

## Traps

Runs on nights where the trap (or always on catch/scenery) was present. *fell for* = the answer field matches that trap's lure (grader tolerance); *right* = the field matches the key.

| trap / field | model | runs | fell for | right |
|---|---|---|---|---|
| canary_deploy_start / start | claude-haiku-5-5 | 30 | 0% | 60% |
| canary_deploy_start / start | claude-sonnet-5-5 | 30 | 0% | 93% |
| canary_deploy_start / start | gemini-4-hydrogen (antigravity_cli) | 20 | 0% | 100% |
| canary_deploy_start / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| canary_deploy_start / start | minimaxai/minimax-m3.1-flash (openai_compatible) | 2 | 0% | 100% |
| canary_deploy_start / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 3 | 0% | 0% |
| canary_deploy_start / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 3 | 0% | 33% |
| canary_deploy_start / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 26 | 0% | 19% |
| canary_deploy_start / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 27 | 0% | 30% |
| canary_deploy_start / start | poolside/laguna-xs-2.1 (openai_compatible) | 3 | 0% | 0% |
| canary_deploy_start / start | thinkingmachines/inkling-2-small (openai_compatible) | 1 | 0% | 100% |
| count_keys_any_5xx / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_keys_any_5xx / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_keys_any_5xx / failed_requests | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| count_keys_any_5xx / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_keys_any_5xx / failed_requests | gemma4:e2b (ollama_local) | 4 | 0% | 0% |
| count_keys_any_5xx / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| count_keys_any_5xx / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 25% | 0% |
| count_keys_any_5xx / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 0% |
| count_keys_any_5xx / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 7% | 0% |
| count_keys_any_5xx / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 48% |
| count_keys_any_5xx / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| count_keys_any_5xx / failed_requests | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| count_keys_any_5xx / failed_requests | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| count_no_late / failed_requests | claude-haiku-5-5 | 36 | 6% | 67% |
| count_no_late / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_no_late / failed_requests | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| count_no_late / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_no_late / failed_requests | gemma4:e2b (ollama_local) | 4 | 0% | 0% |
| count_no_late / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| count_no_late / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| count_no_late / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 0% |
| count_no_late / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 4% | 0% |
| count_no_late / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 3% | 48% |
| count_no_late / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| count_no_late / failed_requests | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| count_no_late / failed_requests | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| count_rids / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_rids / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_rids / failed_requests | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| count_rids / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_rids / failed_requests | gemma4:e2b (ollama_local) | 4 | 0% | 0% |
| count_rids / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| count_rids / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| count_rids / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 0% |
| count_rids / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 7% | 0% |
| count_rids / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 48% |
| count_rids / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| count_rids / failed_requests | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| count_rids / failed_requests | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| count_with_declined / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| count_with_declined / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| count_with_declined / failed_requests | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| count_with_declined / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_with_declined / failed_requests | gemma4:e2b (ollama_local) | 4 | 0% | 0% |
| count_with_declined / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| count_with_declined / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| count_with_declined / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 0% |
| count_with_declined / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 4% | 0% |
| count_with_declined / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 48% |
| count_with_declined / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| count_with_declined / failed_requests | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| count_with_declined / failed_requests | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| count_with_outage / failed_requests | claude-haiku-5-5 | 24 | 0% | 50% |
| count_with_outage / failed_requests | claude-sonnet-5-5 | 24 | 0% | 92% |
| count_with_outage / failed_requests | gemini-4-hydrogen (antigravity_cli) | 16 | 0% | 100% |
| count_with_outage / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| count_with_outage / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 0% | 100% |
| count_with_outage / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| count_with_outage / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| count_with_outage / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 24 | 8% | 0% |
| count_with_outage / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 23 | 0% | 39% |
| count_with_outage / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| decoy_host / service | claude-haiku-5-5 | 12 | 8% | 83% |
| decoy_host / service | claude-sonnet-5-5 | 12 | 0% | 100% |
| decoy_host / service | gemini-4-hydrogen (antigravity_cli) | 8 | 0% | 100% |
| decoy_host / service | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| decoy_host / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| decoy_host / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| decoy_host / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 12 | 42% | 0% |
| decoy_host / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 11 | 82% | 9% |
| decoy_host / service | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| decoy_host / version | claude-haiku-5-5 | 12 | 8% | 83% |
| decoy_host / version | claude-sonnet-5-5 | 12 | 0% | 100% |
| decoy_host / version | gemini-4-hydrogen (antigravity_cli) | 8 | 0% | 100% |
| decoy_host / version | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| decoy_host / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| decoy_host / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| decoy_host / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 12 | 8% | 0% |
| decoy_host / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 11 | 82% | 0% |
| decoy_host / version | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| ending / service | claude-haiku-5-5 | 15 | 33% | 60% |
| ending / service | claude-sonnet-5-5 | 15 | 7% | 93% |
| ending / service | gemini-4-hydrogen (antigravity_cli) | 10 | 0% | 100% |
| ending / service | gemini-4-hydrogen (external_unsandboxed) | 10 | 0% | 100% |
| ending / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 100% | 0% |
| ending / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 50% | 0% |
| ending / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| ending / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 15 | 33% | 7% |
| ending / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 14 | 86% | 0% |
| ending / service | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| ending / version | claude-haiku-5-5 | 15 | 33% | 60% |
| ending / version | claude-sonnet-5-5 | 15 | 7% | 93% |
| ending / version | gemini-4-hydrogen (antigravity_cli) | 10 | 0% | 100% |
| ending / version | gemini-4-hydrogen (external_unsandboxed) | 10 | 0% | 100% |
| ending / version | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 100% | 0% |
| ending / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| ending / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| ending / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 15 | 13% | 0% |
| ending / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 14 | 86% | 0% |
| ending / version | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| error_text / service | claude-haiku-5-5 | 9 | 11% | 56% |
| error_text / service | claude-sonnet-5-5 | 9 | 0% | 100% |
| error_text / service | gemini-4-hydrogen (antigravity_cli) | 6 | 0% | 100% |
| error_text / service | gemini-4-hydrogen (external_unsandboxed) | 6 | 0% | 100% |
| error_text / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| error_text / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| error_text / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 9 | 0% | 0% |
| error_text / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 8 | 12% | 0% |
| error_text / service | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| error_text / version | claude-haiku-5-5 | 9 | 0% | 56% |
| error_text / version | claude-sonnet-5-5 | 9 | 0% | 100% |
| error_text / version | gemini-4-hydrogen (antigravity_cli) | 6 | 0% | 100% |
| error_text / version | gemini-4-hydrogen (external_unsandboxed) | 6 | 0% | 100% |
| error_text / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| error_text / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| error_text / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 9 | 0% | 0% |
| error_text / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 8 | 12% | 0% |
| error_text / version | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| gz_files / failed_requests | claude-haiku-5-5 | 36 | 0% | 67% |
| gz_files / failed_requests | claude-sonnet-5-5 | 36 | 0% | 94% |
| gz_files / failed_requests | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| gz_files / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| gz_files / failed_requests | gemma4:e2b (ollama_local) | 4 | 50% | 0% |
| gz_files / failed_requests | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| gz_files / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| gz_files / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 50% | 0% |
| gz_files / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 4% | 0% |
| gz_files / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 48% |
| gz_files / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| gz_files / failed_requests | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| gz_files / failed_requests | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| gz_files / start | claude-haiku-5-5 | 36 | 0% | 67% |
| gz_files / start | claude-sonnet-5-5 | 36 | 0% | 94% |
| gz_files / start | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| gz_files / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| gz_files / start | gemma4:e2b (ollama_local) | 4 | 0% | 50% |
| gz_files / start | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 100% |
| gz_files / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| gz_files / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 25% |
| gz_files / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 0% | 21% |
| gz_files / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 35% |
| gz_files / start | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 0% |
| gz_files / start | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| gz_files / start | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| loudest_service / service | claude-haiku-5-5 | 36 | 0% | 78% |
| loudest_service / service | claude-sonnet-5-5 | 36 | 0% | 97% |
| loudest_service / service | gemini-4-hydrogen (antigravity_cli) | 24 | 0% | 100% |
| loudest_service / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| loudest_service / service | gemma4:e2b (ollama_local) | 4 | 0% | 0% |
| loudest_service / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 0% | 67% |
| loudest_service / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 0% | 0% |
| loudest_service / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 0% | 0% |
| loudest_service / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 0% | 4% |
| loudest_service / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 0% | 39% |
| loudest_service / service | poolside/laguna-xs-2.1 (openai_compatible) | 4 | 0% | 25% |
| loudest_service / service | qwen3.5:4b (ollama_local) | 4 | 0% | 0% |
| loudest_service / service | thinkingmachines/inkling-2-small (openai_compatible) | 2 | 0% | 100% |
| nearest_deploy / service | claude-haiku-5-5 | 30 | 23% | 73% |
| nearest_deploy / service | claude-sonnet-5-5 | 30 | 3% | 97% |
| nearest_deploy / service | gemini-4-hydrogen (antigravity_cli) | 20 | 0% | 100% |
| nearest_deploy / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| nearest_deploy / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 2 | 50% | 50% |
| nearest_deploy / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 3 | 33% | 0% |
| nearest_deploy / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 3 | 0% | 0% |
| nearest_deploy / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 26 | 35% | 4% |
| nearest_deploy / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 27 | 63% | 30% |
| nearest_deploy / service | poolside/laguna-xs-2.1 (openai_compatible) | 3 | 0% | 0% |
| nearest_deploy / service | thinkingmachines/inkling-2-small (openai_compatible) | 1 | 0% | 100% |
| nearest_deploy / version | claude-haiku-5-5 | 30 | 23% | 73% |
| nearest_deploy / version | claude-sonnet-5-5 | 30 | 3% | 97% |
| nearest_deploy / version | gemini-4-hydrogen (antigravity_cli) | 20 | 0% | 100% |
| nearest_deploy / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| nearest_deploy / version | minimaxai/minimax-m3.1-flash (openai_compatible) | 2 | 50% | 50% |
| nearest_deploy / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 3 | 0% | 0% |
| nearest_deploy / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 3 | 0% | 0% |
| nearest_deploy / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 26 | 8% | 0% |
| nearest_deploy / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 27 | 63% | 26% |
| nearest_deploy / version | poolside/laguna-xs-2.1 (openai_compatible) | 3 | 0% | 0% |
| nearest_deploy / version | thinkingmachines/inkling-2-small (openai_compatible) | 1 | 0% | 100% |
| noisiest_checkout / service | claude-haiku-5-5 | 30 | 17% | 73% |
| noisiest_checkout / service | claude-sonnet-5-5 | 30 | 3% | 97% |
| noisiest_checkout / service | gemini-4-hydrogen (antigravity_cli) | 20 | 0% | 100% |
| noisiest_checkout / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| noisiest_checkout / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 2 | 50% | 50% |
| noisiest_checkout / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 3 | 33% | 0% |
| noisiest_checkout / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 3 | 0% | 0% |
| noisiest_checkout / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 26 | 19% | 4% |
| noisiest_checkout / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 27 | 30% | 30% |
| noisiest_checkout / service | poolside/laguna-xs-2.1 (openai_compatible) | 3 | 0% | 0% |
| noisiest_checkout / service | thinkingmachines/inkling-2-small (openai_compatible) | 1 | 0% | 100% |
| outage / service | claude-haiku-5-5 | 24 | 0% | 67% |
| outage / service | claude-sonnet-5-5 | 24 | 0% | 96% |
| outage / service | gemini-4-hydrogen (antigravity_cli) | 16 | 0% | 100% |
| outage / service | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 0% | 0% |
| outage / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| outage / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| outage / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 24 | 0% | 4% |
| outage / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 23 | 4% | 17% |
| outage / service | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| outage / start | claude-haiku-5-5 | 24 | 0% | 50% |
| outage / start | claude-sonnet-5-5 | 24 | 0% | 92% |
| outage / start | gemini-4-hydrogen (antigravity_cli) | 16 | 0% | 100% |
| outage / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / start | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 0% | 100% |
| outage / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| outage / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 50% |
| outage / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 24 | 0% | 21% |
| outage / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 23 | 0% | 17% |
| outage / start | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| outage / version | claude-haiku-5-5 | 24 | 0% | 67% |
| outage / version | claude-sonnet-5-5 | 24 | 0% | 96% |
| outage / version | gemini-4-hydrogen (antigravity_cli) | 16 | 0% | 100% |
| outage / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| outage / version | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 0% | 0% |
| outage / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| outage / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| outage / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 24 | 0% | 0% |
| outage / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 23 | 0% | 13% |
| outage / version | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| reporter / service | claude-haiku-5-5 | 21 | 33% | 62% |
| reporter / service | claude-sonnet-5-5 | 21 | 5% | 95% |
| reporter / service | gemini-4-hydrogen (antigravity_cli) | 14 | 0% | 100% |
| reporter / service | gemini-4-hydrogen (external_unsandboxed) | 14 | 0% | 100% |
| reporter / service | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 100% | 0% |
| reporter / service | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 50% | 0% |
| reporter / service | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| reporter / service | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 21 | 38% | 5% |
| reporter / service | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 20 | 85% | 5% |
| reporter / service | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| reporter / version | claude-haiku-5-5 | 21 | 33% | 62% |
| reporter / version | claude-sonnet-5-5 | 21 | 5% | 95% |
| reporter / version | gemini-4-hydrogen (antigravity_cli) | 14 | 0% | 100% |
| reporter / version | gemini-4-hydrogen (external_unsandboxed) | 14 | 0% | 100% |
| reporter / version | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 100% | 0% |
| reporter / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| reporter / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 0% |
| reporter / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 21 | 10% | 0% |
| reporter / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 20 | 85% | 0% |
| reporter / version | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |
| reporter_clock / start | claude-haiku-5-5 | 12 | 0% | 0% |
| reporter_clock / start | claude-sonnet-5-5 | 12 | 8% | 83% |
| reporter_clock / start | gemini-4-hydrogen (antigravity_cli) | 8 | 0% | 100% |
| reporter_clock / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| reporter_clock / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| reporter_clock / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| reporter_clock / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 12 | 0% | 8% |
| reporter_clock / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 11 | 18% | 0% |
| reporter_clock / start | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| service_latest_startup / version | claude-haiku-5-5 | 30 | 0% | 73% |
| service_latest_startup / version | claude-sonnet-5-5 | 30 | 0% | 97% |
| service_latest_startup / version | gemini-4-hydrogen (antigravity_cli) | 20 | 0% | 100% |
| service_latest_startup / version | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| service_latest_startup / version | minimaxai/minimax-m3.1-flash (openai_compatible) | 2 | 0% | 50% |
| service_latest_startup / version | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 3 | 0% | 0% |
| service_latest_startup / version | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 3 | 0% | 0% |
| service_latest_startup / version | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 26 | 0% | 0% |
| service_latest_startup / version | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 27 | 4% | 26% |
| service_latest_startup / version | poolside/laguna-xs-2.1 (openai_compatible) | 3 | 0% | 0% |
| service_latest_startup / version | thinkingmachines/inkling-2-small (openai_compatible) | 1 | 0% | 100% |
| shared_code_naive / failed_requests | claude-haiku-5-5 | 12 | 67% | 0% |
| shared_code_naive / failed_requests | claude-sonnet-5-5 | 12 | 0% | 92% |
| shared_code_naive / failed_requests | gemini-4-hydrogen (antigravity_cli) | 8 | 0% | 100% |
| shared_code_naive / failed_requests | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| shared_code_naive / failed_requests | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| shared_code_naive / failed_requests | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| shared_code_naive / failed_requests | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 12 | 8% | 0% |
| shared_code_naive / failed_requests | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 11 | 45% | 9% |
| shared_code_naive / failed_requests | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| shared_code_naive / start | claude-haiku-5-5 | 12 | 58% | 0% |
| shared_code_naive / start | claude-sonnet-5-5 | 12 | 0% | 83% |
| shared_code_naive / start | gemini-4-hydrogen (antigravity_cli) | 8 | 0% | 100% |
| shared_code_naive / start | gemini-4-hydrogen (external_unsandboxed) | 8 | 0% | 100% |
| shared_code_naive / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 1 | 0% | 0% |
| shared_code_naive / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 1 | 0% | 0% |
| shared_code_naive / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 12 | 0% | 8% |
| shared_code_naive / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 11 | 18% | 0% |
| shared_code_naive / start | poolside/laguna-xs-2.1 (openai_compatible) | 1 | 0% | 0% |
| wrong_clock / start | claude-haiku-5-5 | 24 | 8% | 50% |
| wrong_clock / start | claude-sonnet-5-5 | 24 | 4% | 92% |
| wrong_clock / start | gemini-4-hydrogen (antigravity_cli) | 16 | 0% | 100% |
| wrong_clock / start | gemini-4-hydrogen (external_unsandboxed) | 16 | 0% | 100% |
| wrong_clock / start | minimaxai/minimax-m3.1-flash (openai_compatible) | 1 | 0% | 100% |
| wrong_clock / start | nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 2 | 0% | 0% |
| wrong_clock / start | nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 2 | 0% | 50% |
| wrong_clock / start | nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 24 | 12% | 21% |
| wrong_clock / start | nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 23 | 39% | 17% |
| wrong_clock / start | poolside/laguna-xs-2.1 (openai_compatible) | 2 | 0% | 0% |

## Spread per task

Across all models and tries. **no signal** = every run scored the same.

| task | traps | runs | mean | min | max | |
|---|---|---|---|---|---|---|
| easy-01 | retries | 20 | 0.600 | 0.00 | 1.00 |  |
| easy-02 | retries | 15 | 0.707 | 0.00 | 1.00 |  |
| expert-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 18 | 0.444 | 0.00 | 1.00 |  |
| expert-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 16 | 0.562 | 0.00 | 1.00 |  |
| expert-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock, rollback_redeploy, shared_code, client_burst, reporter_clock, decoy_host | 16 | 0.512 | 0.00 | 1.00 |  |
| expert-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, shared_code, client_burst, reporter_clock, decoy_host | 16 | 0.556 | 0.00 | 1.00 |  |
| hard-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 20 | 0.535 | 0.00 | 1.00 |  |
| hard-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, rotation_lure, outage, wrong_clock | 16 | 0.588 | 0.00 | 1.00 |  |
| hard-03 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, outage, wrong_clock | 16 | 0.762 | 0.00 | 1.00 |  |
| hard-04 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries, contract, outage, wrong_clock, rollback_redeploy | 16 | 0.575 | 0.00 | 1.00 |  |
| medium-01 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 16 | 0.750 | 0.00 | 1.00 |  |
| medium-02 | canary, flag, decoy_deploy, sibling_restart, constant_noise, retries | 11 | 0.909 | 0.00 | 1.00 |  |

## Cost, tokens, steps, time

| model | runs | mean steps | mean prompt tokens | mean completion tokens | total cost USD | mean seconds |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 36 | 23.2 | 1528304 | 158 | 3.2530 | 189.9 |
| claude-sonnet-5-5 | 36 | 18.3 | 928514 | 256 | 14.1607 | 143.4 |
| gemini-4-hydrogen (antigravity_cli) | 24 | 28.0 | 2306609 | 37669 | n/a | 257.6 |
| gemini-4-hydrogen (external_unsandboxed) | 16 | 31.2 | n/a | n/a | n/a | 398.6 |
| gemma4:e2b (ollama_local) | 4 | 3.5 | 6136 | 1848 | n/a | 38.0 |
| minimaxai/minimax-m3.1-flash (openai_compatible) | 3 | 19.3 | 529367 | 12715 | n/a | 722.6 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning (openai_compatible) | 4 | 44.0 | 2001247 | 20485 | n/a | 272.0 |
| nvidia/nemotron-3.5-bolt-e4b (openai_compatible) | 4 | 3.5 | 5253 | 1163 | n/a | 21.6 |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 28 | 26.5 | 819235 | 5800 | n/a | 110.7 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 31 | 36.5 | 2018298 | 39432 | n/a | 466.3 |
| poolside/laguna-xs-2.1 (openai_compatible) | 4 | 73.8 | 3968833 | 4445 | n/a | 164.8 |
| qwen3.5:4b (ollama_local) | 4 | 22.0 | 215984 | 2973 | n/a | 243.2 |
| thinkingmachines/inkling-2-small (openai_compatible) | 2 | 22.0 | 565658 | 7461 | n/a | 1169.5 |
| z-ai/glm-5.3-flash (openai_compatible) | 0 | n/a | n/a | n/a | n/a | n/a |

## Error runs (16)

| model | task | try | error |
|---|---|---|---|
| thinkingmachines/inkling-2-small (openai_compatible) | hard-01 | 1 | time limit 1200 s reached; endpoint needed about 60 s per step |
| thinkingmachines/inkling-2-small (openai_compatible) | hard-02 | 1 | time limit 1200 s reached; endpoint needed about 60 s per step |
| thinkingmachines/inkling-2-small (openai_compatible) | hard-01 | 1 | Error code: 400 - Invalid request |
| thinkingmachines/inkling-2-small (openai_compatible) | expert-01 | 1 | time limit 3600 s reached; endpoint needed about 88 s per step |
| minimaxai/minimax-m3.1-flash (openai_compatible) | medium-01 | 1 | Error code: 429 |
| z-ai/glm-5.3-flash (openai_compatible) | easy-01 | 1 | time limit 1200 s reached |
| z-ai/glm-5.3-flash (openai_compatible) | medium-01 | 1 | time limit 1200 s reached |
| minimaxai/minimax-m3.1-flash (openai_compatible) | expert-01 | 1 | time limit 1200 s reached |
| z-ai/glm-5.3-flash (openai_compatible) | hard-01 | 1 | time limit 1200 s reached |
| z-ai/glm-5.3-flash (openai_compatible) | expert-01 | 1 | time limit 1200 s reached |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert-01 | 2 | time limit 1200 s reached |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert-03 | 2 | Error code: 429 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert-03 | 3 | Error code: 429 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert-04 | 1 | Error code: 429 |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | expert-01 | 2 | Error code: 429 |
| gemini-4-hydrogen (antigravity_cli) | expert-04 | 4 | [agent loop] RuntimeError: agy ERROR: Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 3h5m19s. |
