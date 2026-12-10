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

* The strongest model tested (gemini 4 hydrogen, high thinking) scored 1.0 on all 16 of its runs in the sandbox, 2 tries per night.
* Over 3 tries per night, sonnet scored 1.0 on 10 of 12 hard runs and 9 of 12 expert runs.
* Over 3 tries per night, haiku scored 1.0 on 6 of 12 hard runs and 0 of 12 expert runs.

<!-- RESULTS:START -->
From `results/RESULTS.md`. Error rows are excluded. Rows go from strongest to weakest by overall mean. How each model ran:

* sonnet 5.5 (`claude-sonnet-5-5`) and haiku 5.5 (`claude-haiku-5-5`): `claude_cli` (the `claude` CLI in the sandbox), 3 tries per night on all 12 nights.
* gemini 4 hydrogen (`gemini-4-hydrogen`, high thinking, sandboxed): `antigravity_cli` (`agy_agent.py`, the Antigravity CLI in the sandbox), 2 tries per night on all 12 nights. One expert-04 try first hit a usage limit (an error row) and was rerun on a second login.
* nemotron super (`nvidia/nemotron-3.5-super-vl-120b-a12b`) and nemotron lightning (`nvidia/nemotron-3.5-lightning-30b-a3b`): `openai_compatible` (`api_agent.py`, hosted API), all 12 nights. Super: 2 tries per night on easy and medium, 3 on hard and expert (expert-01 has 2 finished). Lightning: 1 try per night on easy and medium, 3 on hard and expert.

Mean score: the average reward of the finished runs, 0 to 1.

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| gemini 4 hydrogen | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| sonnet 5.5 | 1.00 | 1.00 | 0.93 | 0.95 | 0.96 |
| haiku 5.5 | 1.00 | 1.00 | 0.70 | 0.50 | 0.73 |
| nemotron super | 0.85 | 1.00 | 0.35 | 0.05 | 0.39 |
| nemotron lightning | 0.10 | 0.00 | 0.09 | 0.02 | 0.05 |

Perfect runs: how many finished runs scored 1.0, out of all finished runs.

| model | easy | medium | hard | expert | all |
|---|---|---|---|---|---|
| gemini 4 hydrogen | 4 of 4 | 4 of 4 | 8 of 8 | 8 of 8 | 24 of 24 |
| sonnet 5.5 | 6 of 6 | 6 of 6 | 10 of 12 | 9 of 12 | 31 of 36 |
| haiku 5.5 | 6 of 6 | 6 of 6 | 6 of 12 | 0 of 12 | 18 of 36 |
| nemotron super | 2 of 4 | 4 of 4 | 0 of 12 | 0 of 11 | 6 of 31 |
| nemotron lightning | 0 of 2 | 0 of 2 | 0 of 12 | 0 of 12 | 0 of 28 |

Per field: share of finished runs that got each answer field right.

| model | service | version | start | failed_requests |
|---|---|---|---|---|
| gemini 4 hydrogen | 100% | 100% | 100% | 100% |
| sonnet 5.5 | 97% | 97% | 94% | 94% |
| haiku 5.5 | 78% | 78% | 67% | 67% |
| nemotron super | 39% | 35% | 35% | 48% |
| nemotron lightning | 4% | 0% | 21% | 0% |

Consistency, from `results/runs.jsonl`: nights on which every try scored 1.0. A level is filled only where the model had at least 2 tries per night.

| model | easy | medium | hard | expert |
|---|---|---|---|---|
| gemini 4 hydrogen | 2 of 2 | 2 of 2 | 4 of 4 | 4 of 4 |
| sonnet 5.5 | 2 of 2 | 2 of 2 | 2 of 4 | 1 of 4 |
| haiku 5.5 | 2 of 2 | 2 of 2 | 1 of 4 | 0 of 4 |
| nemotron super | 1 of 2 | 2 of 2 | 0 of 4 | 0 of 4 |
| nemotron lightning | 1 try | 1 try | 0 of 4 | 0 of 4 |

**Single try scan (one night per level, 1 try).** Same `openai_compatible` harness. These are a first look, not a ranking. Cell: reward of the one finished run. Full ids, in row order: `minimaxai/minimax-m3.1-flash`, `poolside/laguna-xs-2.1`, `nvidia/nemotron-3.5-bolt-e4b`, `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`, `thinkingmachines/inkling-2-small`, `z-ai/glm-5.3-flash`.

| model | easy-01 | medium-01 | hard-01 | expert-01 |
|---|---|---|---|---|
| minimax flash | 1.0 | 1.0 (c) | 0.4 | error (a) |
| laguna xs | 0.6 | 0.0 | 0.0 | 0.0 |
| nemotron bolt | 0.0 | 0.0 | 0.2 | 0.0 |
| nemotron nano omni | 0.0 | 0.0 | 0.0 | 0.0 |
| inkling small | 1.0 | 1.0 | error (b) | error (a) |
| glm flash | error (a) | error (a) | error (a) | error (a) |

(a) time limit. glm had no finished run; it stopped there after 4 to 6 steps on every night. (b) time limit on hard-01 and on hard-02 (an extra night), and an HTTP 400 on a second hard-01 run. (c) a first run hit a rate limit; the 1.0 is the rerun. laguna's three zeros used all 80 steps without answering.
<!-- RESULTS:END -->

Each level separates some pair of models:

* Easy and medium separate the small models from the rest.
* Hard separates nemotron super (0.350, 0 of 12 perfect) from haiku (0.700, 6 of 12) from sonnet (0.933, 10 of 12).
* Expert separates haiku (0.500, 0 of 12) from sonnet (0.950, 9 of 12, but every try right on only 1 of 4 nights) from gemini (1.0 on all 8 sandboxed runs).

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
* Try counts are low, and 2 to 4 nights per level.
* The start field can be earned without analysis on 2 of the 12 task nights by echoing the rough time in the prompt. This is worth at most 0.2.
* hard-03 (seed 0) has a known soft spot: blaming the earlier outage on "the deploy right before it" gets service and version.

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
