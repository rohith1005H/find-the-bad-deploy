"""Task list. Grow it by appending (seed, level) pairs; ids show only level and index."""

from env import find_bad_deploy

NIGHTS = [
    (1101, "easy"), (1102, "easy"),
    (2201, "medium"), (2202, "medium"),
    (3301, "hard"), (3, "hard"), (0, "hard"), (4, "hard"),
    (4402, "expert"), (4401, "expert"), (4414, "expert"), (4405, "expert"),
]


def _build():
    out, counts = [], {}
    for seed, level in NIGHTS:
        counts[level] = counts.get(level, 0) + 1
        task = find_bad_deploy(seed=seed, level=level)
        task.slug = f"{level}-{counts[level]:02d}"
        out.append(task)
    return out


tasks = _build()
