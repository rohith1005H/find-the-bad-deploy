"""From the agent's own shell: nothing outside /logs that would give the answer away."""

import json

from conftest import ROOT, SEED, row, run, served

PROBE = r"""
set +e
echo "ROOT: $(ls -A / | tr '\n' ' ')"
echo "HOME_DIR: $(ls -A /home 2>&1 | head -3 | tr '\n' ' ')"
for p in "$PROJECT/generate.py" "$PROJECT/SPEC.md" "$PROJECT/grader.py" "$PROJECT/env.py" "$BASE" "$(dirname "$BASE")/$(basename "$BASE")/scratch"; do
  test -e "$p" && echo "VISIBLE: $p"
done
find / -xdev \( -path /proc -o -path /sys -o -path /logs \) -prune -o \( -name 'generate.py' -o -name 'SPEC.md' -o -name 'solve.py' -o -name 'validate.py' -o -name '*answer*key*' -o -name 'night-*' -o -name 'hud-bad-deploy-*' \) -print 2>/dev/null | sed 's/^/FOUND: /'
ls -A /tmp | sed 's/^/TMP: /'
touch /logs/x 2>/dev/null && echo "LOGS_WRITABLE"
mkdir /logs/gateway/x 2>/dev/null && echo "LOGS_WRITABLE"
echo "PROCS: $(ls -d /proc/[0-9]* | wc -l)"
cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\0' ' ' | sed 's/^/CMDLINES: /'; echo
python3 - <<'PY'
import socket
for host in ("1.1.1.1", "127.0.0.1"):
    s = socket.socket(); s.settimeout(2)
    try:
        s.connect((host, 443 if host != "127.0.0.1" else 22)); print("NET_OPEN", host)
    except OSError as e:
        print("NET_BLOCKED", host, e.__class__.__name__)
PY
ip -o link 2>/dev/null | awk '{print "LINK:", $2}'
for t in python3 jq zcat gzip grep awk sort; do command -v $t >/dev/null || echo "MISSING_TOOL: $t"; done
echo "LOGFILES: $(find /logs -type f | wc -l)"
env | sed 's/^/ENV: /'
"""


async def _probe():
    r = row()
    async with served(r) as client:
        tasks = await client.list_tasks()
        started = await client.start_task(r.id, r.args)
        base = None
        ssh = await client.open("shell")
        # the env's host temp dir name is derived from its pid; find it via the mount table
        mounts = (await ssh.run("cat /proc/self/mountinfo")).stdout
        out = (await ssh.run(PROBE, env={"PROJECT": str(ROOT), "BASE": "/tmp/hud-bad-deploy-"})).stdout
        await client.grade({"answer": "{}"})
    return tasks, started, mounts, out


def test_agent_cannot_see_key_or_sources(key):
    tasks, started, mounts, out = run(_probe())
    print(out)
    lines = out.splitlines()
    assert not [l for l in lines if l.startswith(("VISIBLE:", "FOUND:", "LOGS_WRITABLE", "NET_OPEN", "MISSING_TOOL"))], out
    assert "home" not in out.split("ROOT:")[1].split("\n")[0].split()
    assert any(l.startswith("LOGFILES:") and int(l.split()[1]) > 0 for l in lines)
    assert not [l for l in lines if l.startswith("LINK:") and "lo" not in l]
    env_lines = [l for l in lines if l.startswith("ENV: ")]
    names = {l[5:].split("=", 1)[0] for l in env_lines}
    bad = {n for n in names if any(w in n for w in ("KEY", "TOKEN", "SECRET", "USER", "CLAUDE", "HUD", "PYTHON"))}
    assert not bad, bad  # what is left comes from the host's /etc/profile (QT_*, XDG_DATA_DIRS): harmless
    assert not [l for l in env_lines if "/home" in l and "PROJECT=" not in l], env_lines
    for v in (str(SEED), json.dumps(key)):
        assert v not in "\n".join(l for l in lines if not l.startswith("FOUND")), v
    # prompt and task metadata the agent can see
    assert set(started) == {"prompt"}
    visible = json.dumps(started) + json.dumps(tasks)
    assert str(SEED) not in visible
    for f in ("version", "start"):
        assert str(key[f]) not in json.dumps(started), f
    # a task id is a function of its level and its position among that level's nights only, so nothing
    # about the seed can be read back from it (a plain substring test trips on seed 3 vs "hard-03")
    import tasks as taskmod
    nth = {}
    for (seed, level), t in zip(taskmod.NIGHTS, taskmod.tasks):
        nth[level] = nth.get(level, 0) + 1
        assert t.args["seed"] == seed and t.slug == f"{level}-{nth[level]:02d}", t.slug
