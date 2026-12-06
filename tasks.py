"""Task list. Grow it by appending (seed, level) pairs; ids show only level and index."""

from env import find_bad_deploy

NIGHTS = [
    (1101, "easy"), (1102, "easy"), (1103, "easy"), (1104, "easy"),
    (2201, "medium"), (2202, "medium"), (2203, "medium"), (2204, "medium"),
    (3301, "hard"), (3302, "hard"), (3303, "hard"), (3304, "hard"),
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
