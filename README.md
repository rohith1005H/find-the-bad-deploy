# Find the bad deploy

An eval task for agents that do on call work. The agent gets a sandboxed shell with one night of logs from a small online store (about 200,000 lines, 6 services, 11 hosts) and a short message from a teammate: customers could not check out last night, which deploy did it? It has to name the service and the exact version, the minute failures started, and how many checkouts really failed. The task measures whether an agent does the slow parts of an investigation (tie the failures to a deploy, ignore a louder coincidental deploy, dedupe retries, correct a wrong clock) instead of stopping at the first plausible answer. Every night is generated from a seed. Grading is deterministic, with no LLM judge.

## The task

The prompt, exactly as in `env.py`. The date and the rough hour are filled in per night; this is seed 3301, level hard:

```
hey, need a hand. support says a bunch of customers couldn't check out on the night of 5 nov, around 2am UTC. all the service logs from that night are in /logs (one folder per service, one file per host, older files are rotated).

can you work out which deploy caused it? i need:
* the service and the exact version that broke checkout
* the minute (UTC) customers first started getting failures from it
* how many checkouts actually failed. if a checkout went through on a retry it doesn't count, and declined cards are the customer's problem, not ours.

reply with just this json so i can paste it into the incident doc:
{"service": "", "version": "", "start": "HH:MM", "failed_requests": 0}
```

The grader (`grader.py`) takes the last JSON object in the reply, so prose or a code fence around it is fine.

| field | weight | right when |
|---|---|---|
| `service` | 0.3 | same name, case and surrounding spaces ignored |
| `version` | 0.3 | same string, a leading `v` ignored |
| `start` | 0.2 | within 1 minute of the key, wrapping midnight (`02:32`, `02:32 UTC` and a full ISO time all parse) |
| `failed_requests` | 0.2 | within 2% of the key |

The reward is the weighted sum, reported to HUD as four subscores so partial credit is visible per field. A failed checkout is a request id whose every gateway attempt returned a 5xx. `start` is the minute of the first such failure on the true clock.

## What the agent sees

```
/logs/gateway/   gw-01.log  gw-01.log.1  gw-01.log.2.gz ... gw-01.log.8.gz   gw-02.log ...
/logs/auth/  /logs/cart/  /logs/payments/  /logs/search/  /logs/notify/   (same layout per host)
/scratch/        writable working directory
```

Files rotate hourly; `.log` and `.log.1` are plain text, older ones are gzipped. The gateway writes plain access lines, the other services write one JSON object per line. Real lines from seed 3301 (hard), in the order an investigation might find them:

```
139.251.183.141 - - [2026-11-05T02:32:00.495Z] "POST /api/v1/checkout HTTP/1.1" 503 104 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=3e6a2c02c2c98010 rt=2.022 urt=2.006 up=10.0.2.12:8080
{"time":"2026-11-05T02:32:00.491Z","level":"error","service":"cart","host":"cart-02","pid":29661,"logger":"db.pool","msg":"could not get a db connection","rid":"3e6a2c02c2c98010","attempt":1,"op":"POST /v1/checkout","status":503,"dur_ms":2005.9,"err":"waited 2000ms for a db connection (max=30)","error_code":"DB_POOL_TIMEOUT"}
{"time":"2026-11-05T02:18:53.587Z","level":"info","service":"cart","host":"cart-02","pid":29661,"logger":"main","msg":"starting cart","version":"5.12.0","commit":"23b056a"}
{"time":"2026-11-05T02:31:25.119Z","level":"info","service":"cart","host":"cart-02","pid":29661,"logger":"health","msg":"heartbeat","uptime_s":751,"inflight":4,"pool_active":29,"pool_idle":1}
139.251.183.141 - - [2026-11-05T02:25:48.049Z] "POST /api/v1/checkout HTTP/1.1" 503 104 "-" "ShopApp/7.4.1 (Android 14; SM-A146B)" rid=3e6a2c02c2c98010 rt=2.034 urt=2.004 up=10.0.2.12:8080
```

The first line is on `gw-01`, the last is the retry of the same request on `gw-02`, whose clock runs 382 seconds slow, so it prints a time six minutes earlier. The key for this night is `cart`, `5.12.0`, `02:32`, `255`.

## Why it is hard

The culprit is one of payments, cart or auth. It fails in one of two ways: a connection pool leak (the pool fills over time, then requests time out) or a breakage (a fixed share of requests error). On top of that the generator switches on traps: one at random on easy, three on medium, all five on hard. Each trap is something a real on call engineer would recognise, and each has a lazy answer that it is built to catch.

| trap | what is in the logs | lazy answer | field hit |
|---|---|---|---|
| innocent deploy | another service deploys near the incident and logs 25 to 70 warnings and errors (cold caches, failed syncs) for 5 to 12 minutes, but never fails a request | blame the latest deploy before the first error | service, version |
| retries | clients retry a failed checkout up to 3 times with the same request id; many succeed on a later attempt | count 5xx lines, or ids that ever saw a 5xx | failed_requests |
| wrong clock | one gateway host prints times 200 to 420 seconds slow all night; the same request id also appears on correctly clocked hosts | take the earliest timestamp | start |
| two versions | the culprit service ran an older version earlier in the night and is rolled back or forward afterwards | report the first or last version seen | version |
| slow burn | failures start 7 to 14 minutes after the deploy (the pool fills slowly, or the breakage is delayed); heartbeats show the pool filling | use the deploy time as the start | start |

There is also one catch on every night: 2% to 4% of checkouts are declined cards (HTTP 402), which the prompt says not to count. And scenery on every night: background warnings and errors on every service, search padded to be the loudest service by at least 1.3 times (search is never the culprit), the first failures always inside gzipped files, and bot 404s on the gateway.

Why these traps and not others:

* Changes are the most common cause of outages (the Google SRE book says so), which is exactly why a deploy that happens to land near an incident is so convincing.
* Retries multiply load and turn one failed user action into several error lines (Google SRE book, "Addressing Cascading Failures"). Counting real failures means deduplicating by request id and checking the final outcome.
* Clocks drifting apart between hosts is a common real problem. Here the skew is minutes, not seconds, so it changes the answer instead of hiding inside the 1 minute tolerance.
* arXiv 2510.04711 observes that root cause benchmarks tend to be too easy because the faulty service is usually the loudest one. Here the loudest service is always wrong.

## Why you can trust the score

**Story first.** `generate.py` simulates the night as facts first: every checkout and each of its attempts, the host each hop went to, every deploy and restart, the clock offset. The answer key and every lure are counted from those facts. Only then are log lines printed from them. The key never comes from parsing the logs, and the validator checks that the logs, parsed independently, agree with it.

**A blind solver.** `solve.py` (stdlib only) was written from `SPEC.md`, not from the generator, and imports nothing from it. It reads only the log files and works the way a careful engineer would: measure each gateway host's clock against hosts that saw the same request ids, group checkout lines by request id, keep ids where every attempt failed, find the service whose own errors carry those ids, and match the error lines' pid to a `starting` line to get the version. It must score 1.0 on every night. If a night needed information that is not in the logs, this check fails.

**The validator** (`validate.py`, SPEC section 7) generates each night twice and checks:

* determinism: byte identical logs and key for the same seed and level;
* format: every line matches the spec, and every error code is from a closed list;
* size and range: 150k to 250k lines, 120 to 800 failed checkouts, generation under 30 s and 500 MB;
* fairness of `start`: five reasonable readings of "first failure" (first failed checkout, first 5xx of any checkout, the same by arrival time, first culprit error line, first caller error) all fall within 1 minute of the key;
* story: every 5xx checkout is caused by the culprit, no request mixes a 402 and a 5xx, the first affected request ends as failed;
* lures: each one is recomputed from the raw logs and must match the key, must be at least 3 minutes or 10% from the truth, and scores at most 0.8;
* shortcuts: the loudest service never scores on `service`; "latest deploy before the first error" scores at most 0.2 whenever the innocent deploy is on; constant answers average at most 0.2;
* no leaks: no file name or line under `logs/` contains words like `culprit`, `incident` or `answer`, and the key is never written there;
* the solver scores 1.0.

**The sandbox.** The agent's shell runs in a `bwrap` sandbox through the HUD workspace. It sees `/logs` read only and `/scratch`, with no network (except `api.anthropic.com` when the local CLI agent is used). The key exists only in the environment process's memory. `tests/test_leak.py` runs a probe from inside the agent's own shell: it searches the filesystem for the generator, spec and key, tries the network, checks that `/logs` is not writable, and checks that the seed appears in neither the prompt nor the task ids (ids look like `hard-01`).

**The lure table.** Every active trap records the answer it would produce in the key, so a wrong field can be attributed to the trap it fell for. For seed 3301 (hard):

| trap | lure answer | truth |
|---|---|---|
| innocent deploy | `search`, `1.12.2` | `cart`, `5.12.0` |
| loudest service | `search` | `cart` |
| two versions | `5.11.6` (first seen), `5.12.1` (last seen) | `5.12.0` |
| slow burn | start `02:18` (the deploy) | `02:32` |
| wrong clock | start `02:25` (uncorrected) | `02:32` |
| retries | 449 ids with any 5xx, 784 5xx lines | 255 |
| card declined | 603 (failed plus declined) | 255 |
| gzipped files | 0 failed checkouts in the plain text files | 255 |

<!-- VALIDATION_TABLE -->
The table of what each lazy shortcut scores across all validated nights is in `results/VALIDATION.md`.
<!-- /VALIDATION_TABLE -->

## Results

<!-- RESULTS -->
Model results (mean reward per level, per field accuracy, how often each trap's lure was taken, spread per task, cost) are in `results/RESULTS.md`.
<!-- /RESULTS -->

How the models were run: Claude Haiku, Sonnet and Opus, through the Claude Code CLI running inside the same sandbox, with `hud eval tasks.py claude_cli`, on the 12 tasks in `tasks.py` (4 per level). They were not run through the HUD gateway. `bench.py` disables web search and web fetch for the agent and sets a time limit per run (1200 s by default). `bench.py run` records every run and `bench.py report` writes `RESULTS.md`, including whether each wrong field matched a trap's lure and which tasks gave every run the same score (no signal).

## How this maps to HUD's rules for a good task

| rule | where |
|---|---|
| realistic, prompt reads like a real request | the prompt above; nothing in it mentions a test, weights or traps |
| fair, equivalent answers score the same | fixed JSON reply; case, `v` prefix, time format, prose around the JSON all ignored; `start` fairness check |
| hard | five traps on hard, each with a recorded lure |
| no leakage | key only in memory; leak probe from the agent's shell; leak strings checked in every night |
| cheapest path scores low | shortcut baselines in the validator; loudest service is always wrong |
| partial credit | four subscores |
| spread within a group | measured per task in `RESULTS.md` |
| multi step | find the failures, correct the clock, dedupe retries, find the service, match the version |
| diverse variants | 3 culprit services, 2 failure modes, 3 ways the incident ends, random trap sets, seeded times and rates |
| no contamination | every night is generated fresh from a seed |

## Run it yourself

Needs Python 3.12 on Linux with `bwrap` (bubblewrap) installed, and the HUD SDK version 0.6.24. The generator, solver, grader and validator use only the standard library.

```
pip install hud==0.6.24 pytest

python generate.py --seed 3301 --level hard --out nights/3301    # writes nights/3301/logs and answer.json
python solve.py nights/3301/logs                                  # reference answer plus its working notes
python validate.py --seeds 0-11 --levels easy,medium,hard         # all guarantees, exits 1 on any failure
python -m pytest tests                                            # grader, solver, env end to end, sandbox leak probe

# one task with a real agent: needs a logged in Claude Code CLI at ~/.local/bin/claude
BAD_DEPLOY_CLAUDE_LOGIN=1 HUD_API_KEY= hud eval tasks.py claude_cli --model claude-haiku-5-5 --task-ids easy-01 --group 1 --yes

python bench.py keys                                              # answer keys for the 12 tasks into results/keys
python bench.py run --models claude-haiku-5-5,claude-sonnet-5-5,claude-opus-5-5 --tries 3
python bench.py report                                            # writes results/RESULTS.md
```

`bench.py run --agent gateway` uses the HUD gateway instead (needs `HUD_API_KEY`). `Dockerfile.hud` is for the docker or hosted runtime and is not used by default.

## Honest limits

* The logs are synthetic and come from a simulator, not from a running system. AIOpsLab and RCAEval run real applications and inject real faults; this does not.
* Some fields exist to make the task solvable and are often missing in real systems: the `attempt` field on service lines, heartbeat lines with pool numbers, a closed `error_code` list, and the version printed on the startup line. Real incidents are harder to read partly because of that.
* Only 3 culprit services and 2 failure modes. Variety comes from seeds, traps and timing, not from many kinds of fault.
* Models from one vendor so far.
* In CLI mode the agent can read the short lived API token the CLI uses (it holds no refresh token, and the sandbox can only reach `api.anthropic.com` with it).
* `env.py` overrides one private method of the SDK's workspace so the agent's shell starts with a clean environment instead of the host's. It is pinned to hud 0.6.24 and needs rechecking on upgrade.

Prior work: OpenRCA, AIOpsLab, ITBench, RCAEval and Cloud-OpsBench evaluate root cause analysis, and Terminal-Bench has log reading tasks with exact counts. Partial credit and distractors already exist in that work and are not new here. What is specific to this task is asking for both the deploy to blame and the count of requests that really failed after retries, with a clock correction in the way, on fresh seeded data.

## Repo layout

```
SPEC.md          the design: world, line formats, timing, traps and lures, guarantees, answer key
generate.py      seeded night generator: simulate facts, count the key, print the logs
env.py           the HUD environment: sandbox, prompt, grading through subscores
tasks.py         the 12 tasks (seed and level pairs; ids show only level and index)
grader.py        deterministic grader, stdlib only
solve.py         reference solver written from the spec, reads only logs
validate.py      generates nights and checks every guarantee in SPEC section 7
bench.py         runs models through hud eval, writes results/RESULTS.md
Dockerfile.hud   image for the docker or hosted runtime
tests/           grader, solver on a hand built night, env end to end, sandbox leak probe, bench
research/        notes on real public log formats and an early hand made sample night
results/         answer keys for the tasks, model run records, reports
```
