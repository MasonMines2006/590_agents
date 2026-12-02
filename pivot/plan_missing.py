"""Which tasks of one model x arm cell still need trials, and how many.

    python3 pivot/plan_missing.py <dev|final> <model> <arm> <trials> [--tasks-file F]

Prints one line per short task: "<missing> <task name>". Used by run_plan.sh and
fill_missing.sh, so both agree with the analysis about what counts as a finished
trial: every trial that is not an infrastructure error (analyze_pivot.classify).
A wrong answer, a missing answer and an agent timeout are all finished trials and
are never rerun; only Docker, network and cancelled trials are.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_pivot as ap  # noqa: E402 (the path must be set first)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", choices=["dev", "final"])
    parser.add_argument("model")
    parser.add_argument("arm", help="agent name, e.g. pivot_b")
    parser.add_argument("trials", type=int)
    parser.add_argument("--tasks-file", default="")
    args = parser.parse_args()

    tasks_dir = ap.default_dir("nureth22-gfe-variants") / "exports/harbor"
    variants = ap.default_dir("nureth22-gfe-variants") / "data"
    tasks = ap.load_tasks(tasks_dir, variants)
    if args.tasks_file:
        lines = (ap.REPO / args.tasks_file).read_text().splitlines()
        names = [line.split()[0] for line in lines if line.strip() and not line.startswith("#")]
    else:
        names = sorted(name for name in tasks if name.startswith(f"pivot-{args.set}-"))

    # Job folders use the model spec with / and : as _ (see run_arms.sh); UNC names
    # have neither, so their pattern is unchanged.
    tag = args.model.replace("/", "_").replace(":", "_")
    pattern = str(ap.REPO / "pivot/jobs" / f"{args.set}-{args.arm}-{tag}-*")
    done: Counter[str] = Counter()
    replaced = str(ap.REPO / "pivot/jobs/replaced" / f"{args.set}-{args.arm}-{tag}-*")
    found = ap.load_trials(pattern, tasks) + ap.load_trials(replaced, tasks)
    for trial in ap.first_scored(found, args.trials)[0]:
        if trial.error_code != "infra":
            done[trial.task] += 1
    for name in names:
        missing = args.trials - done[name]
        if missing > 0:
            print(missing, name)


if __name__ == "__main__":
    main()
