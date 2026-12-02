"""Run the held-out set in balanced rounds, backing off when the API rate-limits us.

    python3 pivot/run_final.py --trials 3 "gpt-5.6-luna pivot_a1" ...

Every cell gets one more trial per task before the next round starts. One concurrency is
used for a whole round: round 1 stays at 2 (it began there), later rounds start at 6.
Each job has at most `concurrency` trials, so after a 429 nothing new starts: the trials
already running finish, then we cool down (2, 4, 8, then 15 min) and top up what is missing.
Two or more cooldowns in a round lower the NEXT round's concurrency one step (6, 4, 2, 1).
Stops entirely on exhausted quota, 401/403, or one awake hour with no graded trial.
It never reads a score: only whether a trial still needs running (plan_missing.py).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
JOBS = REPO / "pivot" / "jobs"
LEVELS = [6, 4, 2, 1]
ROUND_ONE_LEVEL = 2
COOLDOWN_MINUTES = [2, 4, 8, 15]
MAX_IDLE_SECONDS = 3600
FATAL = re.compile(r"insufficient_quota|exceeded your current quota|Error code: 40[13]\b")
RATE_LIMIT = re.compile(r"ApiRateLimitError|RateLimitError|Error code: 429")


class Stop(Exception):
    """A reason to end the whole run and leave it to a person."""


def say(text: str) -> None:
    print(f"== {datetime.now():%a %H:%M} {text}", flush=True)


def outcome(error_texts: list[str]) -> str:
    """'fatal', 'rate_limit' or 'ok' for one job's exception texts."""
    if any(FATAL.search(text) for text in error_texts):
        return "fatal"
    return "rate_limit" if any(RATE_LIMIT.search(text) for text in error_texts) else "ok"


def next_level(level: int, cooldowns: int) -> int:
    if cooldowns < 2:
        return level
    return LEVELS[min(LEVELS.index(level) + 1, len(LEVELS) - 1)]


class Runner:
    """The loop, with its side effects passed in so tests can simulate them."""

    def __init__(
        self,
        plan: Callable[[str, int], list[str]],
        job: Callable[[str, list[str], int], list[str]],
        ready: Callable[[], None],
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,  # on macOS this does not tick in sleep
    ) -> None:
        self.plan, self.job, self.ready, self.sleep, self.clock = plan, job, ready, sleep, clock

    def wait_until_ready(self) -> float:
        """Wait for power, network and no PAUSE; that time is not 'idle'."""
        start = self.clock()
        self.ready()
        return self.clock() - start

    def run(self, cells: list[str], trials: int) -> None:
        level = LEVELS[0]
        streak = 0  # cooldowns in a row, without a clean job in between
        last_graded = self.clock()
        for round_number in range(1, trials + 1):
            concurrency = ROUND_ONE_LEVEL if round_number == 1 else level
            cooldowns = 0
            for cell in cells:
                missing = self.plan(cell, round_number)
                while missing:
                    last_graded += self.wait_until_ready()
                    chunk = missing[:concurrency]
                    say(
                        f"round {round_number} {cell}: {len(chunk)}/{len(missing)} at {concurrency}"
                    )
                    result = outcome(self.job(cell, chunk, concurrency))
                    if result == "fatal":
                        raise Stop("exhausted quota or 401/403")
                    still = self.plan(cell, round_number)
                    if len(still) < len(missing):
                        last_graded = self.clock()
                    elif self.clock() - last_graded > MAX_IDLE_SECONDS:
                        raise Stop("no graded trial for one awake hour")
                    if result == "rate_limit":
                        minutes = COOLDOWN_MINUTES[min(streak, len(COOLDOWN_MINUTES) - 1)]
                        streak, cooldowns = streak + 1, cooldowns + 1
                        say(f"429: cooling down {minutes} min")
                        self.sleep(minutes * 60)
                    else:
                        streak = 0
                    missing = still
            say(f"round {round_number} of {trials} done at {concurrency}, {cooldowns} cooldown(s)")
            if round_number > 1:
                level = next_level(level, cooldowns)


# --- the real side effects ----------------------------------------------------------


def real_plan(cell: str, want: int) -> list[str]:
    model, arm = cell.split()
    command = [sys.executable, str(REPO / "pivot/plan_missing.py"), "final", model, arm, str(want)]
    command += ["--tasks-file", "pivot/final_subset.txt"]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise Stop(f"planner failed: {done.stderr[-300:]}")
    return [line.split()[1] for line in done.stdout.splitlines()]


def real_job(cell: str, tasks: list[str], concurrency: int) -> list[str]:
    model, arm = cell.split()
    tag = model.replace("/", "_").replace(":", "_")  # the job-folder name run_arms.sh uses
    before = set(JOBS.glob(f"final-{arm}-{tag}-*"))
    env = {**os.environ, "TASKS": " ".join(tasks), "TRIALS": "1", "CONCURRENCY": str(concurrency)}
    # Harbor prints running mean scores, so its output goes to a file nobody needs to open.
    with (JOBS / "harbor-final-output.log").open("a") as log:
        command = [str(REPO / "pivot/run_arms.sh"), "final", model, arm]
        done = subprocess.run(command, env=env, stdout=log, stderr=log, check=False)
    new = set(JOBS.glob(f"final-{arm}-{tag}-*")) - before
    if not new:
        raise Stop(f"run_arms.sh started no job (exit {done.returncode})")
    subprocess.run(
        [sys.executable, str(REPO / "pivot/sleep_log.py")], capture_output=True, check=False
    )
    texts: list[str] = []
    for path in new.pop().glob("*/result.json"):
        error = json.loads(path.read_text()).get("exception_info") or {}
        texts.append(f"{error.get('exception_type')} {error.get('exception_message')}")
    return texts


PROBE = (
    "import time,urllib.request as u;"
    "u.urlopen('https://pypi.org/simple/pip/',timeout=20);print(int(time.time()))"
)


def problem() -> str | None:
    if (JOBS / "PAUSE").exists():
        return "paused (remove pivot/jobs/PAUSE to continue)"
    power = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, check=False)
    if "AC Power" not in power.stdout:
        return "waiting: not on wall power"
    command = ["docker", "run", "--rm", "python:3.12-slim-bookworm", "python", "-c", PROBE]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        skew = abs(time.time() - int(done.stdout))
    except (subprocess.TimeoutExpired, ValueError):
        return "waiting: Docker or network not ready"
    return f"waiting: Docker clock off by {skew:.0f} s" if skew > 60 else None


def real_ready() -> None:
    last = ""
    while (why := problem()) is not None:
        if why != last:
            say(why)
        last = why
        time.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("cells", nargs="+")
    args = parser.parse_args()
    caffeinate = subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())])
    watchdog = subprocess.Popen([str(REPO / "pivot/watchdog.sh"), "final"])
    try:
        Runner(real_plan, real_job, real_ready).run(args.cells, args.trials)
        left = sum(len(real_plan(cell, args.trials)) for cell in args.cells)
        say("ALL DONE" if left == 0 else f"ENDED with {left} task(s) short")
    except Stop as reason:
        (JOBS / "STOPPED-final.txt").write_text(f"{datetime.now()}: {reason}\n")
        say(f"FULL STOP: {reason}")
        sys.exit(3)
    finally:
        watchdog.terminate()
        caffeinate.terminate()


if __name__ == "__main__":
    main()
