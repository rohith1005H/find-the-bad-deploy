# Find the bad deploy

An eval task for agents that do on call work, built as a HUD SDK environment.

The agent gets a shell in a sandbox with one night of synthetic logs from a six service online store (about 190,000 lines, 11 hosts). It must answer three questions:

* which service and exact version broke checkout
* the minute customers first failed
* how many checkouts failed because of it

Grading is deterministic, with no LLM judge. Every night is generated from a seed, so there is no fixed answer set to memorise and new tasks cost nothing. There are 12 task nights: 2 easy, 2 medium, 4 hard, 4 expert.

This page is the short version. The detail behind every section is in [`DETAILS.md`](DETAILS.md).

## Results

On the two top levels, hard and expert:

* The strongest model tested (gemini 4 hydrogen, high thinking) scored 1.0 on all 15 of its finished runs in the sandbox, 2 tries per night. A 16th run hit the login's usage limit. It also scored 1.0 on all 16 earlier runs made outside the sandbox.
* Over 3 tries per night, sonnet scored 1.0 on 10 of 12 hard runs and 9 of 12 expert runs.
* Over 3 tries per night, haiku scored 1.0 on 6 of 12 hard runs and 0 of 12 expert runs.

<!-- RESULTS:START -->
From `results/RESULTS.md`. Cell: mean reward (runs, share of perfect 1.0 runs). Error rows are excluded. Rows go from strongest to weakest by overall mean. How each model ran:

* haiku, sonnet: `claude_cli` (the `claude` CLI in the sandbox), 3 tries per night on all 12 nights.
* gemini, sandboxed: `antigravity_cli` (`agy_agent.py`, the Antigravity CLI in the sandbox), 2 tries per night on all 12 nights. One expert-04 try hit a usage limit and is an error row.
* gemini, not sandboxed: `external_unsandboxed`, 2 older tries per night on hard and expert only, made outside the sandbox.
* gemma, qwen: `ollama_local` (`api_agent.py`, local ollama), 2 tries per night on easy only.
* nemotron super and nemotron lightning: `openai_compatible` (`api_agent.py`, hosted API), all 12 nights. Super: 2 tries per night on easy and medium, 3 on hard and expert (expert-01 has 2 finished). Lightning: 1 try per night on easy and medium, 3 on hard and expert.

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| gemini-4-hydrogen (antigravity_cli) | 1.000 (4, 100%) | 1.000 (4, 100%) | 1.000 (8, 100%) | 1.000 (7, 100%) | 1.000 (23, 100%) |
| gemini-4-hydrogen (external_unsandboxed) | n/a (0, n/a) | n/a (0, n/a) | 1.000 (8, 100%) | 1.000 (8, 100%) | 1.000 (16, 100%) |
| claude-sonnet-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.933 (12, 83%) | 0.950 (12, 75%) | 0.961 (36, 86%) |
| claude-haiku-5-5 | 1.000 (6, 100%) | 1.000 (6, 100%) | 0.700 (12, 50%) | 0.500 (12, 0%) | 0.733 (36, 50%) |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 0.850 (4, 50%) | 1.000 (4, 100%) | 0.350 (12, 0%) | 0.045 (11, 0%) | 0.390 (31, 19%) |
| gemma4:e2b (ollama_local) | 0.100 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.100 (4, 0%) |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 0.100 (2, 0%) | 0.000 (2, 0%) | 0.092 (12, 0%) | 0.017 (12, 0%) | 0.054 (28, 0%) |
| qwen3.5:4b (ollama_local) | 0.000 (4, 0%) | n/a (0, n/a) | n/a (0, n/a) | n/a (0, n/a) | 0.000 (4, 0%) |

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| gemini-4-hydrogen (antigravity_cli) | 100% | 100% | 100% | 100% |
| gemini-4-hydrogen (external_unsandboxed) | 100% | 100% | 100% | 100% |
| claude-sonnet-5-5 | 97% | 97% | 94% | 94% |
| claude-haiku-5-5 | 78% | 78% | 67% | 67% |
| nvidia/nemotron-3.5-super-vl-120b-a12b (openai_compatible) | 39% | 35% | 35% | 48% |
| gemma4:e2b (ollama_local) | 0% | 0% | 50% | 0% |
| nvidia/nemotron-3.5-lightning-30b-a3b (openai_compatible) | 4% | 0% | 21% | 0% |
| qwen3.5:4b (ollama_local) | 0% | 0% | 0% | 0% |

Consistency, from `results/runs.jsonl`: nights on which every try scored 1.0. A level is filled only where the model had at least 2 tries per night. Sandboxed gemini has one finished try on expert-04, so that night is not counted.

| model | easy | medium | hard | expert |
|---|---|---|---|---|
| gemini-4-hydrogen, sandboxed (2 tries) | 2 of 2 | 2 of 2 | 4 of 4 | 3 of 3 |
| gemini-4-hydrogen, not sandboxed (2 tries) | n/a | n/a | 4 of 4 | 4 of 4 |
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

Each level separates some pair of models:

* Easy and medium separate the small models from the rest.
* Hard separates nemotron super (0.350, 0 of 12 perfect) from haiku (0.700, 6 of 12) from sonnet (0.933, 10 of 12).
* Expert separates haiku (0.500, 0 of 12) from sonnet (0.950, 9 of 12, but every try right on only 1 of 4 nights) from gemini (1.0 on all 7 finished sandboxed runs and on all 8 runs outside the sandbox).

For strong models the remaining headroom is consistency across repeated tries, not single run score. How each model failed is in [`DETAILS.md`](DETAILS.md#notes-on-the-results).

## The task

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

| field | weight | right when |
|---|---|---|
| `service` | 0.3 | same name (case and spaces ignored) |
| `version` | 0.3 | same string (a leading `v` ignored) |
| `start` | 0.2 | within 1 minute of the key, wrapping midnight |
| `failed_requests` | 0.2 | within 2% of the key |

On this night the error level line is on payments and its text names auth. Neither is the cause. The key is `cart`, `4.10.0`, `02:47`, `93`.

## Difficulty ladder

Each level contains everything below it. Full rules are in [`SPEC.md`](SPEC.md).

| level | what it adds |
|---|---|
| easy | loud failure on both hosts of the culprit; the nearest deploy before the failures is the right answer |
| medium | the bad version sits dormant on one host until a flag turns it on; an innocent neighbour deploys minutes before |
| hard | the service that logs the error is not the culprit; a card processor outage earlier in the night; a gateway host with a wrong clock |
| expert | a broken partner client fails with the same error code and overlaps the incident; the bad host itself can have a wrong clock |

## Why the score can be trusted

* `generate.py` simulates the night as facts, counts the key from those facts, and only then prints log lines.
* `solve.py`, a blind reference solver, reads only the log files and matches the key exactly on 35 of 35 nights.
* `validate.py` runs named checks on every night. 11 of 12 task nights pass every check; the one that fails is the known soft spot on hard-03 (see Limits).
* Cheap strategies score low. A constant answer scores at most 0.15 and the loudest service 0.40 on every level.
* Every wrong answer from the Claude models was checked against the logs (gemini had none). None was defensible.
* The agent's shell sees `/logs` read only and has no network. The key exists only in the environment process.

## Run it

Needs Python 3.12 on Linux with `bwrap` (bubblewrap), and the HUD SDK 0.6.24.

```bash
pip install hud==0.6.24 pytest

# one night: writes /tmp/night/logs and /tmp/night/answer.json
python generate.py --seed 4402 --level expert --out /tmp/night
python solve.py /tmp/night/logs

# every check on the 12 task nights, then the tests
python validate.py --tasks
python -m pytest tests

# models
python bench.py run --models claude-haiku-5-5,claude-sonnet-5-5 --tries 3
python bench.py report
```

`validate.py --tasks` exits 1 today because of the known gap on hard-03. Running other models through `api_agent.py`, or gemini through `agy_agent.py`, is in [`DETAILS.md`](DETAILS.md#run-the-models).

## Limits

* The logs are synthetic, and there is one incident family: a bad release on one host of one service.
* The cheapest route on expert is still open: a 50 line script that finds the host every failure passes through scores 1.0 on all 24 expert nights it was tried on.
* The harnesses differ: each CLI brings its own tools and system prompt. Scores across harnesses are comparable only roughly.
* Gemini has two sets of rows. The `antigravity_cli` rows ran in the sandbox; the older `external_unsandboxed` rows did not.
* Try counts are low, and 2 to 4 nights per level.
* A hosted run that died on a rate limit, the time limit or an HTTP error is left out of every mean, which can flatter a slow model.
* The start field can be earned without analysis on 2 of the 12 task nights by echoing the rough time in the prompt. This is worth at most 0.2.
* hard-03 (seed 0) has a known soft spot: blaming the earlier outage on "the deploy right before it" gets service and version.
* The Claude models ran on a local login whose organisation injects about 5 KB of standing instructions into every session, so the context is not clean.
* The local models ran with 16k context on a laptop with a 4 GB graphics card. Their results are limited by that hardware, not only by the models.

The full list is in [`DETAILS.md`](DETAILS.md#limits).

## Repo map

| path | what it is |
|---|---|
| [`DETAILS.md`](DETAILS.md) | the long version of this page |
| [`SPEC.md`](SPEC.md) | the rules for all four levels |
| [`generate.py`](generate.py) | seeded night generator |
| [`env.py`](env.py) | the HUD environment: sandbox, prompt, grading |
| [`tasks.py`](tasks.py) | the 12 task nights |
| [`grader.py`](grader.py) | deterministic grader |
| [`solve.py`](solve.py) | blind reference solver |
| [`validate.py`](validate.py) | generates nights and runs every named check |
| [`bench.py`](bench.py), [`api_agent.py`](api_agent.py), [`agy_agent.py`](agy_agent.py) | run models, record runs, write the report |
| [`tests/`](tests) | the test suite |
| [`results/`](results) | model results, validation report, one row per model run |
