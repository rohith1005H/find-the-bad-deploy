# Calibration: find the bad deploy (6 Dec 2026)

9 runs: 3 models x easy-01, medium-01, hard-01, 1 try each, agent `claude_cli` on the local Claude login.
Wall time 09:44:45 to 09:54:53 local (about 10 min, 2 runs in parallel). 0 error runs.

## Reward and subscores

| model | task | reward | service | version | start | failed_requests | wrong field matched lure | min | turns | cost USD (CLI) |
|---|---|---|---|---|---|---|---|---|---|---|
| haiku-5-5 | easy-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.3 | 14 | 0.023 |
| haiku-5-5 | medium-01 | 0.8 | 1 | 1 | 0 | 1 | start 04:56 = wrong_clock (key 05:02) | 2.0 | 18 | 0.076 |
| haiku-5-5 | hard-01 | 0.8 | 1 | 1 | 0 | 1 | start 02:25 = wrong_clock (key 02:32) | 1.5 | 21 | 0.030 |
| sonnet-5-5 | easy-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.1 | 12 | 0.238 |
| sonnet-5-5 | medium-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.6 | 16 | 0.273 |
| sonnet-5-5 | hard-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.3 | 15 | 0.230 |
| opus-5-5 | easy-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.0 | 10 | 0.451 |
| opus-5-5 | medium-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.4 | 12 | 0.374 |
| opus-5-5 | hard-01 | 1.0 | 1 | 1 | 1 | 1 | none | 1.6 | 15 | 0.554 |

Mean reward per level:

| model | easy | medium | hard |
|---|---|---|---|
| haiku-5-5 | 1.0 | 0.8 | 0.8 |
| sonnet-5-5 | 1.0 | 1.0 | 1.0 |
| opus-5-5 | 1.0 | 1.0 | 1.0 |

Minutes are trace wall time (task start to grade, including about 3 s night generation). Turns = CLI `num_turns`.
Cost = the CLI's own `total_cost_usd` (API list price estimate; the runs are on a subscription login, so not money spent).

## Reading

* Too easy. Sonnet and opus are perfect on all three levels; haiku loses only the start minute to the wrong clock trap
  and gets service, version and the retry corrected count exactly right even on hard.
* Not the "all 1.0 / all 0" stop case (haiku 0.8 twice), so per the plan the single try 36 run pass goes ahead as the
  baseline for this version; no 2nd or 3rd try.
* Every run took 1 to 2 minutes and 10 to 21 turns on a 200k line night. Why it is fast is in the final report
  (structured fields carry most of the answer: `rid` shared across hops, an `attempt` field, `logger:main` deploy lines
  with version and commit, a distinct error code on the culprit).

## Harness checks

* Peak memory: one run about 1.1 GB RSS (env + bwrap + claude); two in parallel peaked at 1.9 GB, at least 2.4 GB
  still free. Concurrency 2 used.
* Sandbox: agents touched only `/logs` and `/scratch` (plus `/tmp` inside the sandbox for scripts).
* Leak: the login's org managed settings put a `<managed-settings>` block (the org engineering baseline
  CLAUDE.md, about 5 KB, unrelated to this task) into every agent's context. No agent acted on it in the traces read.
  Same for all models, so comparisons hold, but the context is not clean. See final report.
