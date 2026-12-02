"""Overnight follow-up runs (Dec 2): frozen agent, a chosen task list, full speed all night.

    python3 pivot/run_overnight.py --tasks-file pivot/ext_subset.txt --trials 3 \
        "gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_b" ...

Reuses run_final.py's Runner unchanged (balanced rounds, 429 cooldown, stop on quota or an
idle hour). Two differences, both about speed, neither about scoring:
  1. every round runs 6 trials at once (run_final.py started round 1 at 2 for a historical reason);
  2. concurrency never steps down after 429s: a 429 still pauses us (2, 4, 8, 15 min), but we
     come back at 6. The shared key's limits are far above our use (RUNBOOK, Dec 1 headers).
Like run_final.py it never reads a score, only which trials are still missing.
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_final as rf  # noqa: E402

FULL_SPEED = 6


def make_plan(tasks_file: str) -> Callable[[str, int], list[str]]:
    """Like run_final.real_plan, but for any task list."""

    def plan(cell: str, want: int) -> list[str]:
        model, arm = cell.split()
        command = [sys.executable, str(rf.REPO / "pivot/plan_missing.py"), "final", model, arm]
        command += [str(want), "--tasks-file", tasks_file]
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise rf.Stop(f"planner failed: {done.stderr[-300:]}")
        return [line.split()[1] for line in done.stdout.splitlines()]

    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tasks-file", required=True)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("cells", nargs="+")
    args = parser.parse_args()

    # Full speed: start every round at 6 and never step down (see the docstring).
    rf.ROUND_ONE_LEVEL = FULL_SPEED
    rf.LEVELS = [FULL_SPEED]

    # -d display, -i idle, -m disk, -s system (on AC), -u user active: keep the Mac fully awake.
    caffeinate = subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
    watchdog = subprocess.Popen([str(rf.REPO / "pivot/watchdog.sh"), "final"])
    plan = make_plan(args.tasks_file)
    try:
        rf.Runner(plan, rf.real_job, rf.real_ready).run(args.cells, args.trials)
        left = sum(len(plan(cell, args.trials)) for cell in args.cells)
        rf.say("ALL DONE" if left == 0 else f"ENDED with {left} task(s) short")
    except rf.Stop as reason:
        stop_file = rf.JOBS / f"STOPPED-overnight-{Path(args.tasks_file).stem}.txt"
        stop_file.write_text(f"{datetime.now()}: {reason}\n")
        rf.say(f"FULL STOP: {reason}")
        sys.exit(3)
    finally:
        watchdog.terminate()
        caffeinate.terminate()


if __name__ == "__main__":
    main()
