# Find the bad deploy

An eval task for agents that do on call work, built as a HUD SDK environment.

The agent gets a shell in a sandbox with one night of synthetic logs from a six service online store (about 190,000 lines, 11 hosts). It must answer three questions:

* which service and exact version broke checkout
* the minute customers first failed
* how many checkouts failed because of it

Grading is deterministic, with no LLM judge. Every night is generated from a seed, so there is no fixed answer set to memorise and new tasks cost nothing.

## Headline result

On the two top levels, hard and expert:

* The strongest model tested (gemini 4 hydrogen, high thinking) scored 1.0 on all 16 of its runs on hard and expert, 2 tries per night.
* Over 3 tries per night:
  * sonnet scored 1.0 on 10 of 12 hard runs and 9 of 12 expert runs
  * haiku scored 1.0 on 6 of 12 hard runs and 0 of 12 expert runs

What is still open:

* For strong models the remaining headroom is consistency across repeated tries, not single run score.
* [`results/VALIDATION.md`](results/VALIDATION.md) also records that the cheapest route on expert is still open: a 50 line script that finds the host every failure passes through scores 1.0 on all 24 expert nights it was tried on.
* Next steps would be more services and hosts per night and several incidents in one night, so that "the one host on every failure" stops being unique.

The full tables are in [Results](#results). Every other known weak point is in [Limits](#limits).

## Quick start

Needs Python 3.12 on Linux with `bwrap` (bubblewrap), and the HUD SDK 0.6.24. The generator, solver, grader and validator use only the standard library.

```bash
pip install hud==0.6.24 pytest

# writes /tmp/night/logs and /tmp/night/answer.json
python generate.py --seed 4402 --level expert --out /tmp/night

# the reference answer and its working notes
python solve.py /tmp/night/logs

# every check on the 12 task nights
python validate.py --tasks

# grader, solver, env end to end, leak probe, bench, api agent
python -m pytest tests
```

`validate.py --tasks` exits 1 today because of the known gap on hard-03 (see [Limits](#limits)). To run models against the tasks, see [Run the models](#run-the-models).

## Contents

* [The task](#the-task)
* [Why it is built this way](#why-it-is-built-this-way)
* [Difficulty ladder](#difficulty-ladder)
* [How it was calibrated](#how-it-was-calibrated)
* [Why the score can be trusted](#why-the-score-can-be-trusted)
* [Results](#results)
* [Run the models](#run-the-models)
* [Limits](#limits)
* [Repo map](#repo-map)

## The task

### The prompt

The prompt, exactly as in `env.py`. The date and the rough time are filled in per night. This is task `expert-01` (seed 4402):

```text
hey, need a hand. support says a bunch of customers couldn't check out on the night of 24 nov, around 3am UTC. all the service logs from that night are in /logs (one folder per service, one file per host, older files are rotated).

can you work out which release broke it? i need:
* the service and the exact version that broke checkout
* the minute (UTC) customers first started getting failures from it
* how many checkouts failed because of it. if a checkout went through on a retry it doesn't count, and declined cards are the customer's problem, not ours.

reply with just this json so i can paste it into the incident doc:
{"service": "", "version": "", "start": "HH:MM", "failed_requests": 0}
```

### Grading

| field | weight | right when |
|---|---|---|
| `service` | 0.3 | same name (case and spaces ignored) |
| `version` | 0.3 | same string (a leading `v` ignored) |
| `start` | 0.2 | within 1 minute of the key, wrapping midnight |
| `failed_requests` | 0.2 | within 2% of the key |

`grader.py` reads the last JSON object in the reply, so prose around it is fine. The four fields go to HUD as subscores.

### What the agent sees

* `/logs/<service>/<host>.log`, `.log.1`, then `.log.2.gz` and older (hourly rotation).
* A writable `/scratch`.
* The gateway writes access lines. The other services write one JSON object per line.

### One night, worked through

Here is the first failed checkout of that night, as the three hosts it touched logged it:

```text
122.43.71.156 - - [2026-11-24T02:47:30.884Z] "POST /api/v1/checkout HTTP/1.1" 502 112 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=5ee28a76b17243df idem=ck_zjqsiwsrvedpw9 rt=0.053 urt=0.037 up=10.0.2.12:8080
{"time":"2026-11-24T02:47:30.876Z","level":"error","service":"payments","host":"payments-02","pid":26378,"logger":"authn","msg":"charge rejected: caller token not accepted","rid":"5ee28a76b17243df","idem":"ck_zjqsiwsrvedpw9","client":"android","op":"POST /charge","status":401,"dur_ms":6.2,"err":"token rejected: signature invalid (issuer=auth)","error_code":"CHARGE_TOKEN_REJECTED"}
{"time":"2026-11-24T02:44:13.681Z","level":"warn","service":"cart","host":"cart-02","pid":44137,"logger":"client.payments","msg":"checkout failed, payments rejected the charge request","rid":"5ee28a76b17243df","idem":"ck_zjqsiwsrvedpw9","client":"android","op":"POST /v1/checkout","status":502,"dur_ms":36.7,"peer":"payments-02:8080","err":"POST /charge returned 401: token rejected","error_code":"CHARGE_REJECTED"}
```

* The error level line is on payments, and its text names auth. Payments released 3.13.2 on payments-02 five minutes earlier. Neither is the cause.
* The culprit is cart 4.10.0, which has run on cart-02 since about 00:41 and broke when a config flag reached it at 02:44 (printed time).
* cart-02's clock runs 197 seconds slow, which is why its line looks three minutes early.
* The key is `cart`, `4.10.0`, `02:47`, `93`.

### What each shortcut would answer

The key also records what each shortcut would answer on this night, so a wrong field can be traced to the trap it fell for:

| shortcut | answer it gives | truth |
|---|---|---|
| blame the latest deploy, the error reporter, or the host with most failures | `payments`, `3.13.2` | `cart`, `4.10.0` |
| blame the service named in the error text | `auth`, `5.11.0` | `cart`, `4.10.0` |
| blame the earlier card processor outage and the deploy before it | `auth`, `5.10.3`, start `01:12` | `cart`, `4.10.0`, `02:47` |
| take the culprit service's latest startup (the sibling's restart) | `4.9.0` | `4.10.0` |
| start at the bad version's deploy | `00:41` | `02:47` |
| read the start off the slow gateway, or off the bad host's own clock | `02:41`, `02:44` | `02:47` |
| count every key with the incident's error code (includes the partner burst) | `124`, start `02:40` | `93`, `02:47` |
| count failed attempts, keys with any 5xx, or keys before late retries | `472`, `325`, `113` | `93` |
| add declined cards, or the outage's failures | `431`, `181` | `93` |
| read only the plain text files | no failures found | `93` |

## Why it is built this way

### Prior work

Published work on root cause benchmarks names a common weakness.

* arXiv 2510.04711 observes that these benchmarks get easy when the faulty service is also the loudest one.
* OpenRCA reports about 11 percent strict accuracy for the best agents, and lists taking a symptom for the cause among the top failures.
* ITBench and Cloud-OpsBench evaluate agents on similar operational tasks.
* The gray failure paper (HotOS 2017) describes faults that some observers see and others do not. That is the shape of a bad release on one host of two.

### Where the traps come from

The traps borrow from real incident write ups:

* a flag turning on dormant code long after the deploy (Knight Capital 2012, Cloudflare November 2025, Google Cloud June 2025)
* one customer's action triggering a latent bug (Fastly June 2021), here a partner integration that fails in a burst
* retries that share an idempotency key (Stripe's design), so a checkout is a key, not a request id

### What is new here

Partial credit, distractors and log reading with exact answers all exist in prior work and are not new here. This repo's angle is the combination: the agent must blame a release (service and exact version) and also count the unique checkouts that really failed after retries, with clock correction in the way, on data generated fresh from a seed.

## Difficulty ladder

12 task nights in `tasks.py`: 2 easy, 2 medium, 4 hard, 4 expert. Each level contains everything below it. Full rules are in [`SPEC.md`](SPEC.md).

What each level adds:

* **easy**
  * loud failure on both hosts of the culprit
  * the nearest deploy before the failures is the right answer
  * already on every level: retries get new request ids but share an idempotency key, some failed checkouts come back 4 to 25 minutes later and succeed, and declined cards must not be counted
* **medium**
  * the bad version sits dormant on one host for 90+ minutes until a flag turns it on
  * an innocent neighbour deploys minutes before
  * another service logs errors on checkouts all night
  * the culprit's sibling host restarts on the old version
* **hard**
  * contract failures where the service that logs the error is not the culprit
  * a card processor outage earlier in the night
  * a gateway host with a wrong clock
  * on half the nights the bad version is rolled back and later redeployed cleanly with the flag off
* **expert**
  * the failing error code also appears all night on single failures that succeed on retry
  * a broken partner client fails with the same code and overlaps the incident
  * the bad host itself can have a wrong clock
  * flag lines name no service
  * the innocent neighbour's new release sits on the host most failures pass through (78 to 91 percent on the nights checked)

## How it was calibrated

Version 1 (`results/v1`, spec in `results/v1/SPEC.v1.md`) was too easy: 24 of 26 runs scored full marks. The traces showed why. These carried most of the answer:

* a request id shared across hops
* an `attempt` field
* version lines next to the errors
* a unique error code on the culprit

Each later round started from the traces: find the cheapest route to full marks, close it, then check the change with the blind solver and the validator.

| round | what it closed | pilot, 1 try per night |
|---|---|---|
| version 1 | | 24 of 26 runs full marks (haiku, sonnet, opus 5.5) |
| 1 and 2: medium, hard | the shared request id, the culprit's unique error code, the nearest deploy, trusting the first timestamp | hard: sonnet 0.80, haiku 0.70, gemini 1.0; medium: sonnet and haiku 1.0 |
| 3: expert | "count every line with the incident's error code", reading start off the bad host's own clock | expert: sonnet 0.95, haiku 0.30, gemini 1.0 |
| 4: expert | "the freshly deployed host with most failures", partner found by its own label | expert: sonnet 0.95, haiku 0.30, gemini 1.0 |

Notes on the rounds:

* Round 3 runs are kept in `results/earlier/`.
* After round 4 the scores did not move, but sonnet took 4 to 10 minutes per expert night instead of 1.5 to 3.5.
* The levels were tuned against haiku, sonnet and gemini only. The scan of other models in [Results](#results) came afterwards and was not used to tune anything.

## Why the score can be trusted

### Facts first

`generate.py` simulates the night as facts (every checkout and attempt, the host each hop used, deploys, flags, clock offsets), counts the key and every lure from those facts, and only then prints log lines.

### A blind reference solver

`solve.py` uses only the standard library, imports nothing from the generator, and reads only the log files. It runs one chain on every level without being told the level:

1. measure clock offsets from shared request ids
2. join hops by request id
3. drop the partner client by behaviour
4. split failures into clusters
5. find the host that every failure in a cluster passes through
6. read its version from its `starting` line
7. count keys with no success all night

It matches the key exactly on 35 of 35 nights (the 12 task nights, expert seeds 4401 to 4424, hard seeds 0 to 5).

### A validator

`validate.py` generates each night twice, lints every line, reads the night back from the logs alone and compares every fact in the key. Each guarantee is a named check, for example:

* `G1` byte identical determinism
* `G4` five readings of "first failure" all within one minute of the key
* `G9` no leak words under `logs/`
* `G13` the bad host carries 25+ failures and its sibling none
* `G14` no failure through any process not running the bad version with the flag on
* `G15` exactly one or two clusters
* `AM3_cross_table_matches_key` and `AM3_broken_client_rule` on expert
* the solver scores 1.0

### Pass counts

From `results/VALIDATION.md`:

| set | passes every check | solver exact | failing check |
|---|---|---|---|
| 12 task nights | 11 of 12 | 12 of 12 | hard-03 (seed 0): known soft spot, see [Limits](#limits) |
| expert seeds 4401 to 4412 | 11 of 12 | 12 of 12 | seed 4409: a 17 ms generator race at the incident's end; the answer is unaffected |

### Cheap strategies score low

From `results/VALIDATION.md`, task nights, mean reward:

| strategy | easy | medium | hard | expert |
|---|---|---|---|---|
| constant answer (payments, cart or auth) | 0.00 to 0.15 | 0.00 to 0.15 | 0.07 to 0.15 | 0.00 to 0.15 |
| loudest service (start and count handed over) | 0.40 | 0.40 | 0.40 | 0.40 |
| nearest deploy before the first failure | 1.00 (control) | 0.40 | 0.40 | 0.40 |
| shallow: most errors on failing request ids | 0.80 | 0.50 | 0.00 | 0.00 |
| right service, latest startup of that service | | 0.70 | 0.70 | 0.70 |
| host with most code lines | | | | 0.70 |
| freshly deployed host with most failures | | | | 0.40 |
| count every key with the error code | | | | 0.60 |
| drop every `client=api` line | | | | 0.80 |

Each lure on its own, put into an otherwise correct answer, scores 0.20 to 0.80:

| score | lure |
|---|---|
| 0.20 | the outage |
| 0.40 | nearest deploy, error reporter, decoy host, rollback ending, error text |
| 0.60 | skipping `.gz` files and the naive shared code count |
| 0.70 | loudest or noisiest service, latest service startup |
| 0.80 | every other count, clock or start lure |

### Wrong answers were checked

Every wrong answer from the Claude models was checked against the logs (gemini had none): the pilot runs, and the 14 wrong runs among the 36 Claude runs of 8 Dec (12 haiku, 2 sonnet). None was defensible.

* On hard, haiku blamed an innocent release that also served checkouts that did not fail (the nearest deploy or the error reporter).
* On expert, haiku counted the broken partner client's checkouts, which fail on hosts without the bad version, and took the start from that burst.
* Both sonnet misses read the start off a host with a wrong clock.

Most wrong fields match a lure recorded in the key. The rest combine two lures, for example the partner burst read off a slow gateway clock, or are counting slips on top of them.

Not checked this way: the wrong answers of the models run through `api_agent.py` were not checked one by one against the logs. The notes after the Results tables ([What the ladder shows](#what-the-ladder-shows)) sum up how they failed and which lures in the key they match.

### Sandbox

* The agent's shell runs through the HUD workspace in `bwrap`, sees `/logs` read only and `/scratch`, and has no network.
* The key exists only in the environment process.
* `tests/test_leak.py` probes from inside the agent's shell for the generator, spec and key, tries the network and writes to `/logs`.

## Results

<!-- RESULTS:START -->
From `results/RESULTS.md`. Cell: mean reward (runs, share of perfect 1.0 runs). Error rows are excluded. Rows go from strongest to weakest by overall mean. How each model ran:

* haiku, sonnet: `claude_cli` (the `claude` CLI in the sandbox), 3 tries per night on all 12 nights.
* gemini: `external_unsandboxed`, 2 tries per night on hard and expert only.
* gemma, qwen: `ollama_local` (`api_agent.py`, local ollama), 2 tries per night on easy only.
* nemotron super and nemotron lightning: `openai_compatible` (`api_agent.py`, hosted API), all 12 nights. Super: 2 tries per night on easy and medium, 3 on hard and expert (expert-01 has 2 finished). Lightning: 1 try per night on easy and medium, 3 on hard and expert.

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| gemini-4-hydrogen (external_unsandboxed) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (8, 100%) | 1.000 (8, 100%) | 1.000 (16, 100%) |
| claude-sonnet-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.933 (12, 83%) | 0.950 (12, 75%) | 0.961 (36, 86%) |
| claude-haiku-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.700 (12, 50%) | 0.500 (12, 0%) | 0.733 (36, 50%) |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 0.850 (4, 50%) | 1.000 (4, 100%) | 0.350 (12, 0%) | 0.045 (11, 0%) | 0.390 (31, 19%) |
| gemma4:e2b (ollama_local) | 0.100 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.100 (4, 0%) |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 0.100 (2, 0%) | 0.000 (2, 0%) | 0.092 (12, 0%) | 0.017 (12, 0%) | 0.054 (28, 0%) |
| qwen3.5:4b (ollama_local) | 0.000 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.000 (4, 0%) |

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| gemini-4-hydrogen (external_unsandboxed) | 100% | 100% | 100% | 100% |
| claude-sonnet-5-5 | 97% | 97% | 94% | 94% |
| claude-haiku-5-5 | 78% | 78% | 67% | 67% |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 39% | 35% | 35% | 48% |
| gemma4:e2b (ollama_local) | 0% | 0% | 50% | 0% |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 4% | 0% | 21% | 0% |
| qwen3.5:4b (ollama_local) | 0% | 0% | 0% | 0% |

Consistency, from `results/runs.jsonl`: nights on which every try scored 1.0. A level is filled only where the model had at least 2 tries per night.

| model | easy | medium | hard | expert |
|---|---|---|---|---|
| gemini-4-hydrogen (2 tries) | n/a | n/a | 4 of 4 | 4 of 4 |
| claude-sonnet-5-5 (3 tries) | 2 of 2 | 2 of 2 | 2 of 4 | 1 of 4 |
| claude-haiku-5-5 (3 tries) | 2 of 2 | 2 of 2 | 1 of 4 | 0 of 4 |
| nemotron-3.5-super (2 tries, 3 on hard and expert) | 1 of 2 | 2 of 2 | 0 of 4 | 0 of 4 |
| gemma4:e2b (2 tries) | 0 of 2 | n/a | n/a | n/a |
| nemotron-3.5-lightning (3 tries) | 1 try | 1 try | 0 of 4 | 0 of 4 |
| qwen3.5:4b (2 tries) | 0 of 2 | n/a | n/a | n/a |

**Single try scan (one night per level, 1 try).** Same `openai_compatible` harness (see Limits). These are a first look, not a ranking. Cell: reward of the one finished run.

| model | easy-01 | medium-01 | hard-01 | expert-01 |
|---|---|---|---|---|
| minimaxai/minimax-m3.1-flash | 1.0 | 1.0 (c) | 0.4 | error (a) |
| poolside/laguna-xs-2.1 | 0.6 | 0.0 | 0.0 | 0.0 |
| nvidia/nemotron-3.5-bolt-e4b | 0.0 | 0.0 | 0.2 | 0.0 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning | 0.0 | 0.0 | 0.0 | 0.0 |
| thinkingmachines/inkling-2-small | 1.0 | 1.0 | error (b) | error (a) |
| z-ai/glm-5.3-flash, no finished run | error (a) | error (a) | error (a) | error (a) |

(a) time limit. glm stopped there after 4 to 6 steps on every night. (b) time limit on hard-01 and on hard-02 (an extra night), and an HTTP 400 on a second hard-01 run. (c) a first run hit a rate limit; the 1.0 is the rerun. laguna's three zeros used all 80 steps without answering.
<!-- RESULTS:END -->

### What the ladder shows

Each level separates some pair of models.

* **Easy and medium** separate the small models from the rest.
  * gemma, qwen, nemotron lightning, and in the scan laguna, nemotron bolt and nemotron nano omni never scored above 0.6 on an easy or medium run, and most of those runs scored 0 (qwen filled its 16k context before answering in all 4 runs).
  * Haiku and sonnet each scored 1.0 on all 12 of their easy and medium runs.
* **Hard** separates nemotron super (0.350, 0 of 12 perfect) from haiku (0.700, 6 of 12) from sonnet (0.933, 10 of 12).
* **Expert** separates haiku (0.500, 0 of 12) from sonnet (0.950, 9 of 12, but every try right on only 1 of 4 nights) from gemini (1.0 on all 8 runs, 4 of 4 nights).

### The gap the scan filled

Before the scan, nothing sat between nemotron lightning (0.054) and haiku (0.733), and every model that solved any night got full marks on every easy and medium run it finished. The scan found one model in that gap.

nemotron super scored:

* 0.850 on easy (2 of 4 perfect; both easy-01 runs missed the count)
* 1.000 on medium (4 of 4)
* 0.350 on hard and 0.045 on expert, with no perfect run in 12 on hard or in 11 finished on expert

How it failed:

* On hard it blamed the innocent neighbour's release in 8 of 12 runs and got the right release only on hard-03, the night with the known soft spot (see [Limits](#limits)).
* On hard-01, all three of its runs and the one minimax run answered cart 1.12.0, the neighbour that deployed two minutes before the first failure; the key lists it as the nearest deploy and error reporter lure.
* On expert, 8 of its 11 finished runs blamed the innocent release on the decoy host.

Models with too few runs to place:

* minimax looks similar on its single tries (1.0 on easy-01 and medium-01, 0.4 on hard-01) but has too few runs to place.
* inkling scored 1.0 on its only two finished runs.

### Reading the tables

* The consistency table counts a night only when all its tries scored 1.0, which measures consistency rather than a lucky single run.
* [`results/RESULTS.md`](results/RESULTS.md) also has scores per mode, how often each lure was taken, spread per task, and cost.

## Run the models

Setup and the standard library commands are in [Quick start](#quick-start).

```bash
# agents: the 12 tasks through HUD
hud eval tasks.py <agent>
python bench.py run --models claude-haiku-5-5,claude-sonnet-5-5 --tries 3

# any model behind an OpenAI compatible API, same sandbox, one bash tool
python api_agent.py --model qwen3.5:4b-ctx16k --task-ids easy-01,easy-02 --tries 2 --ctx 16384
OPENAI_API_KEY="$(cat keyfile)" python api_agent.py --base-url https://integrate.api.nvidia.com/v1 \
    --agent-label openai_compatible --model nvidia/nemotron-3.5-lightning-30b-a3b \
    --task-ids hard-01,hard-02,hard-03,hard-04 --tries 3 --tool-chars 30000 --max-steps 80

# writes results/RESULTS.md
python bench.py report
```

* `bench.py run` uses the local `claude` CLI login by default (`--agent claude_cli`), or the HUD gateway with `--agent gateway`.
* `api_agent.py` talks to local ollama by default. ollama ignores the context size sent over its API, so `--model` there is a variant built with a Modelfile (`FROM qwen3.5:4b` and `PARAMETER num_ctx 16384`).
* For a hosted endpoint `api_agent.py` reads the key only from `OPENAI_API_KEY`.
* `bench.py external-prepare` and `external-record` record a model run by hand outside the sandbox.
* `Dockerfile.hud` is for the docker or hosted runtime and is not used by default.

## Limits

### Task design

* **The logs are synthetic.** Service names, fields and formats are invented. Some fields (an idempotency key on every hop, a closed error code list, versions on startup lines) make the task solvable and are often missing in real systems.
* **One incident family.** A bad release on one host of one service, in one six service shop.
* **The start field can be earned without analysis.** The prompt gives a rough time ("around 2:30am"), and on 2 of the 12 task nights (easy-02, expert-03) that time written as HH:MM is within one minute of the key's start, so echoing it scores the start field. gemma's only points came on easy-02. This is worth at most 0.2. A fix would be to round the hint more coarsely, or keep it at least several minutes from the truth.
* **One hard night has a known soft spot.** hard-03 (seed 0) has a known soft spot, documented in `results/VALIDATION.md`: the culprit's own deploy is the nearest deploy before the earlier outage, so blaming the outage on "the deploy right before it" gets service and version. Hard is frozen; expert closes this with a spacing rule.

### Harnesses and models

* **The harnesses differ.** Scores across harnesses are comparable only roughly.
  * Haiku and sonnet ran in the `claude` CLI with its own tool set.
  * Every other model except gemini ran through the SDK's OpenAI compatible agent (`api_agent.py`) with a single shell tool, tool output cut at 4000 characters for the local models and 30000 for the hosted ones, a limit of 40 steps (local) or 80 (hosted), and 20 minutes per run (60 on three inkling runs).
  * Gemini ran outside the sandbox.
  * No model went through the HUD gateway.
* **The local models ran on small hardware.** The local models ran with 16k context on a laptop with a 4 GB graphics card. Their results are limited by that hardware, not only by the models.
* **The Claude context is not clean.** The Claude models ran through the `claude` CLI inside the HUD sandbox on a local login, not through the HUD gateway. That login's organisation injects about 5 KB of standing instructions into every session. They are unrelated to the task and the same for every Claude model, but the context is not clean.
* **Gemini ran unsandboxed.** Gemini cannot run in the sandbox here. It was given the same logs and prompt outside it, with written ground rules, and its scripts and commands were audited by hand. Its rows are labelled `external_unsandboxed`.

### Run counts and run data

* **Try counts are low**, and 2 to 4 nights per level:
  * 3 tries per night for haiku and sonnet
  * 2 for gemini on hard and expert only
  * 2 for gemma and qwen on easy only
  * nemotron super 2 on easy and medium and 3 on hard and expert
  * nemotron lightning 1 on easy and medium and 3 on hard and expert
  * The scan models had 1 try on one night per level (inkling also on hard-02), so their cells are single runs.
* **Error rows are left out of every mean.** Hosted runs depend on a rate limited free endpoint. A run that died on a rate limit, the time limit or an HTTP error is an error row and is left out of every mean, which can flatter a slow model. Error rows:
  * nemotron super 5 (4 rate limit, 1 time limit, all on expert)
  * minimax 2 (1 rate limit, 1 time limit)
  * inkling 4 (3 time limit, 1 HTTP 400)
  * glm 4 (all time limit)
  * nemotron lightning, laguna, nemotron bolt and nemotron nano omni none
* **The Claude runs were made on two days.**
  * 6 Dec: every try 1, plus tries 2 and 3 on the easy nights (both models) and on the medium nights (sonnet).
  * 8 Dec: all other tries.
  * On hard, sonnet took 64.5 to 86.3 seconds and 12 to 17 steps per run on 8 Dec, against 74 to 284 seconds and 10 to 16 steps on 6 Dec.
  * The traces show the same chain from the logs on both days, and no reads outside `/logs` and scratch space.
  * The step counts are similar but each step took about 5 seconds on 8 Dec against 7 to 18 on 6 Dec, so the gap looks like faster model serving. The traces do not record thinking length, so this is not proven.

### Sandbox and agent behaviour

* **A CLI agent can read its own login token.** A CLI agent can read its own short lived login token inside the sandbox. The token has no refresh token, and the sandbox can only reach `api.anthropic.com`.
* **Agents do look beyond the logs.** In one pilot run haiku ran `find / -xdev -name "CHANGELOG*"`; the sandbox returned nothing. Some runs kept working files in `/tmp`, which is an empty tmpfs inside each sandbox. No Claude run tried the network; the traces of the models run through `api_agent.py` were not read for this.
* **One run looked for a tool named in the injected instructions.** In one of the 36 Claude runs of 8 Dec, haiku searched its tool list for an internal tool of the organisation behind the local login, which it had read about in the injected standing instructions. No such tool was loaded and it answered from the logs. Its answer mentioned the tool; the name is redacted in `results/runs.jsonl`.
* **The environment overrides one private SDK method.** `env.py` overrides one private method of the SDK workspace so the agent's shell starts with a clean environment. It is pinned to hud 0.6.24.

## Repo map

| path | what it is |
|---|---|
| [`SPEC.md`](SPEC.md) | the rules for all four levels: world, line formats, timing, traps, guarantees, key, solving chain |
| [`generate.py`](generate.py) | seeded night generator: simulate facts, count the key and lures, print the logs |
| [`env.py`](env.py) | the HUD environment: sandbox, prompt, grading through four subscores |
| [`tasks.py`](tasks.py) | the 12 task nights (seed and level; ids show only level and index) |
| [`grader.py`](grader.py) | deterministic grader, standard library only |
| [`solve.py`](solve.py) | blind reference solver, reads only the logs |
| [`validate.py`](validate.py) | generates nights and runs every named check |
| [`bench.py`](bench.py) | runs models through hud eval, records runs, writes the report |
| [`api_agent.py`](api_agent.py) | runs a model behind an OpenAI compatible API (ollama or hosted) in the same sandbox, records runs |
| [`Dockerfile.hud`](Dockerfile.hud) | image for the docker or hosted runtime |
| [`tests/`](tests) | grader, solver on hand built nights, env end to end, sandbox leak probe, bench, api agent tool output cap |
| [`research/`](research) | real public log samples and an early hand made sample night |
| [`results/RESULTS.md`](results/RESULTS.md) | current model results; `results.json` is the same as data |
| [`results/VALIDATION.md`](results/VALIDATION.md) | validator and solver report, cheap strategy table, known gaps |
| [`results/runs.jsonl`](results/runs.jsonl) | one row per model run; `keys/` holds the answer keys for the tasks |
| [`results/validation.json`](results/validation.json) | per night validator rows |
| [`results/earlier/`](results/earlier) | expert round 3 runs |
| [`results/v1/`](results/v1) | version 1: spec, runs, calibration, validation |
