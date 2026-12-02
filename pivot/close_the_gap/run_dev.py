"""Run the close-the-gap experiment on the 54 DEV tasks (never the held-out set).

    uv run python pivot/close_the_gap/run_dev.py            # everything in CLOSE_THE_GAP_PLAN.md
    uv run python pivot/close_the_gap/run_dev.py --dry-run  # print the plan, run nothing

Two parts, in this order:
  1. wording check: Bv2 on the two generator_output dev tasks with the ORIGINAL wording,
     3 trials x 2 models = 12 runs. Their job folders are then moved to
     pivot/jobs/orig_wording/, so the main Bv2 cell never counts them.
  2. main: Bv2, B3p, B3t, B3v x luna, terra on all 54 dev tasks with the FIXED wording
     (benchmark branch fix/ambiguous-efficiency), 3 trials = 1,296 runs.

Reuses run_final.Runner unchanged (balanced rounds: one more trial per task in every cell
before the next round, 429 cooldowns of 2/4/8/15 min, stop on exhausted quota, 401/403 or
an awake hour with no graded trial). What is different from run_overnight.py:
  * the dev set, and the fixed task folder (TASKS_DIR);
  * concurrency 6, stepping down after repeated 429s (run_final's default);
  * it stops for good after 8 cooldowns in total, or 3 jobs in a row where at least half
    the trials ended in an exception (an endpoint that keeps failing);
  * it never writes to pivot/results/ (sleep intervals go to close_the_gap/);
  * it refuses to start a job if the agent code changed since it began (src/, pyproject,
    uv.lock, the adapter), because every container installs the working tree.
Like the other runners it never reads a score, only which trials are still missing.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_final as rf  # noqa: E402
import sleep_log  # noqa: E402

# This worktree is .../VSCode Projects/590_agents/.claude/worktrees/<name>; the task repos
# are siblings of 590_agents.
PROJECTS = rf.REPO.parents[3]
ORIGINAL_TASKS = PROJECTS / "nureth22-gfe-variants/exports/harbor"  # branch feat/steam-bank
FIXED_TASKS = PROJECTS / "nureth22-gfe-variants-fix-efficiency/exports/harbor"
WORDING_TASKS = ["pivot-dev-b7240-s22-v0", "pivot-dev-b7700-s22-v0"]
MODELS = ["gpt-5.6-luna", "gpt-5.6-terra"]
ARMS = ["pivot_bv2", "pivot_b3p", "pivot_b3t", "pivot_b3v"]
CELLS = [f"{model} {arm}" for arm in ARMS for model in MODELS]
TRIALS = 3
CONCURRENCY = 6
MAX_COOLDOWNS = 8
MAX_BAD_JOBS_IN_A_ROW = 3
WORDING_DIR = rf.JOBS / "orig_wording"
SLEEP_FILE = HERE / "sleep_intervals.json"
CODE_PATHS = ["src", "pyproject.toml", "uv.lock", "pivot/harbor"]
# The agent code every trial of this experiment must use (commit f3f3ab0, the arms). Round 1
# ran on it; a resumed run refuses to start if src/, pyproject, uv.lock or the adapter differ.
AGENT_COMMIT = "f3f3ab0"


def code_matches_agent_commit() -> bool:
    command = ["git", "-C", str(rf.REPO), "diff", "--quiet", AGENT_COMMIT, "--", *CODE_PATHS]
    return subprocess.run(command, check=False).returncode == 0


def code_fingerprint() -> str:
    """The committed agent code plus any uncommitted change to it."""
    tree = subprocess.run(
        ["git", "-C", str(rf.REPO), "rev-parse", *(f"HEAD:{p}" for p in CODE_PATHS)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    dirty = subprocess.run(
        ["git", "-C", str(rf.REPO), "status", "--porcelain", "--", *CODE_PATHS],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return tree + dirty


def save_sleep_intervals() -> None:
    """Like sleep_log.main, but into close_the_gap/ (pivot/results/ is frozen)."""
    log = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, check=False)
    saved = json.loads(SLEEP_FILE.read_text()) if SLEEP_FILE.is_file() else []
    merged = sorted({tuple(pair) for pair in saved} | set(sleep_log.parse(log.stdout)))
    SLEEP_FILE.write_text(json.dumps(merged, indent=0) + "\n")


class Guard:
    """Stops the run when the code changes or the endpoint keeps failing."""

    def __init__(self) -> None:
        self.fingerprint = code_fingerprint()
        self.cooldowns = 0
        self.bad_jobs_in_a_row = 0

    def before_job(self) -> None:
        if code_fingerprint() != self.fingerprint:
            raise rf.Stop("agent code changed since the run began")

    def after_job(self, texts: list[str]) -> None:
        crashed = sum(1 for text in texts if not text.startswith("None "))
        bad = bool(texts) and crashed * 2 >= len(texts)
        self.bad_jobs_in_a_row = self.bad_jobs_in_a_row + 1 if bad else 0
        if self.bad_jobs_in_a_row >= MAX_BAD_JOBS_IN_A_ROW:
            raise rf.Stop(f"{MAX_BAD_JOBS_IN_A_ROW} jobs in a row with mostly exceptions: {texts}")

    def sleep(self, seconds: float) -> None:
        self.cooldowns += 1
        if self.cooldowns > MAX_COOLDOWNS:
            raise rf.Stop(f"more than {MAX_COOLDOWNS} rate-limit cooldowns: persistent 429s")
        time.sleep(seconds)


def plan(cell: str, want: int) -> list[str]:
    """Dev tasks of one cell that still need trials (plan_missing.py, set dev, all 54)."""
    model, arm = cell.split()
    command = [sys.executable, str(rf.REPO / "pivot/plan_missing.py"), "dev", model, arm]
    done = subprocess.run([*command, str(want)], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise rf.Stop(f"planner failed: {done.stderr[-300:]}")
    return [line.split()[1] for line in done.stdout.splitlines()]


def harbor_job(
    model: str, arm: str, tasks: list[str], trials: int, concurrency: int, tasks_dir: Path
) -> Path:
    """One run_arms.sh job; returns its new job folder."""
    before = set(rf.JOBS.glob(f"dev-{arm}-{model}-*"))
    env = {
        **os.environ,
        "TASKS": " ".join(tasks),
        "TRIALS": str(trials),
        "CONCURRENCY": str(concurrency),
        "TASKS_DIR": str(tasks_dir),
    }
    with (rf.JOBS / "harbor-close-gap-output.log").open("a") as log:
        command = [str(rf.REPO / "pivot/run_arms.sh"), "dev", model, arm]
        done = subprocess.run(command, env=env, stdout=log, stderr=log, check=False)
    new = set(rf.JOBS.glob(f"dev-{arm}-{model}-*")) - before
    if not new:
        raise rf.Stop(f"run_arms.sh started no job (exit {done.returncode})")
    save_sleep_intervals()
    return new.pop()


def error_texts(job: Path) -> list[str]:
    texts: list[str] = []
    for path in job.glob("*/result.json"):
        error = json.loads(path.read_text()).get("exception_info") or {}
        texts.append(f"{error.get('exception_type')} {error.get('exception_message')}")
    return texts


def make_job(guard: Guard) -> Callable[[str, list[str], int], list[str]]:
    def job(cell: str, tasks: list[str], concurrency: int) -> list[str]:
        guard.before_job()
        model, arm = cell.split()
        texts = error_texts(harbor_job(model, arm, tasks, 1, concurrency, FIXED_TASKS))
        guard.after_job(texts)
        return texts

    return job


def wording_check(guard: Guard) -> None:
    """Part 1: Bv2 on the original generator_output wording, moved aside afterwards."""
    WORDING_DIR.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        if list(WORDING_DIR.glob(f"dev-pivot_bv2-{model}-*")):
            rf.say(f"wording check for {model} already done")
            continue
        rf.real_ready()
        guard.before_job()
        rf.say(f"wording check: {model} pivot_bv2, original wording, {TRIALS} trials")
        job = harbor_job(model, "pivot_bv2", WORDING_TASKS, TRIALS, CONCURRENCY, ORIGINAL_TASKS)
        shutil.move(str(job), str(WORDING_DIR / job.name))


def watchdog(stop: threading.Event) -> None:
    """Every minute: kill stuck docker compose steps; every 10 minutes: prune images."""
    minutes = 0
    while not stop.wait(60):
        minutes += 1
        subprocess.run(
            [sys.executable, str(rf.REPO / "pivot/kill_stalled.py"), "dev", "--minutes", "20"],
            check=False,
        )
        if minutes % 10 == 0:
            subprocess.run([str(rf.REPO / "pivot/prune_images.sh")], check=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    for folder in (ORIGINAL_TASKS, FIXED_TASKS):
        if not (folder / WORDING_TASKS[0]).is_dir():
            sys.exit(f"missing task folder {folder / WORDING_TASKS[0]}")
    if not code_matches_agent_commit():
        sys.exit(f"agent code differs from {AGENT_COMMIT}; resuming would mix two agents")
    if args.dry_run:
        print(f"fixed tasks: {FIXED_TASKS}\noriginal tasks: {ORIGINAL_TASKS}")
        print(f"wording check: {WORDING_TASKS} x {MODELS} x {TRIALS} = 12 runs")
        for cell in CELLS:
            print(f"{cell}: {len(plan(cell, TRIALS))} tasks short of {TRIALS} trials")
        return

    rf.ROUND_ONE_LEVEL = CONCURRENCY  # every round starts at 6 (run_final began round 1 at 2)
    rf.JOBS.mkdir(parents=True, exist_ok=True)
    caffeinate = subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])
    stop = threading.Event()
    threading.Thread(target=watchdog, args=(stop,), daemon=True).start()
    guard = Guard()
    try:
        wording_check(guard)
        rf.Runner(plan, make_job(guard), rf.real_ready, sleep=guard.sleep).run(CELLS, TRIALS)
        left = sum(len(plan(cell, TRIALS)) for cell in CELLS)
        rf.say("ALL DONE" if left == 0 else f"ENDED with {left} task(s) short")
    except rf.Stop as reason:
        (rf.JOBS / "STOPPED-close-gap.txt").write_text(f"{datetime.now()}: {reason}\n")
        rf.say(f"FULL STOP: {reason}")
        sys.exit(3)
    finally:
        stop.set()
        caffeinate.terminate()


if __name__ == "__main__":
    main()
