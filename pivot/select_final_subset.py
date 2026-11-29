"""Choose the 20 held-out tasks PIVOT's final run uses, before any final result exists.

    python3 pivot/select_final_subset.py > pivot/final_subset.txt

Why a subset: the plan's budget is about 800 final runs (20 tasks x 4 arms x 2 models
x 5 trials). Running all 54 held-out tasks would be about 2,160 runs on a shared course key.

How (stratified, deterministic, blind to results):
1. Group the 54 held-out tasks by template (27 templates, 2 tasks each).
2. Pick 20 templates with a fixed seed (590), so 20 of the 27 templates are covered.
3. From each picked template take the task with the lowest variant id.
Only task metadata (task.toml) is read; no run results are.
"""

import random
import tomllib
from collections import defaultdict
from pathlib import Path

SEED = 590
SUBSET_SIZE = 20
REPO = Path(__file__).resolve().parents[1]


def tasks_dir() -> Path:
    for base in (REPO.parent, REPO.parents[3] if len(REPO.parents) > 3 else REPO.parent):
        candidate = base / "nureth22-gfe-variants" / "exports" / "harbor"
        if candidate.is_dir():
            return candidate
    raise SystemExit("could not find nureth22-gfe-variants/exports/harbor")


def main() -> None:
    by_template: dict[str, list[str]] = defaultdict(list)
    for folder in sorted(tasks_dir().glob("pivot-final-*")):
        meta = tomllib.loads((folder / "task.toml").read_text())["metadata"]
        by_template[meta["template_id"]].append(folder.name)
    templates = sorted(by_template)
    chosen = sorted(random.Random(SEED).sample(templates, SUBSET_SIZE))
    print(
        f"# {SUBSET_SIZE} of {len(templates)} templates, seed {SEED}, lowest variant per template"
    )
    for template in chosen:
        print(f"{sorted(by_template[template])[0]}  # {template}")


if __name__ == "__main__":
    main()
