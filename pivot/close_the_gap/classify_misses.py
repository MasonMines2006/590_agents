"""Give every wrong B-family run (B and Bv2) one root cause. Exploratory, Dec 2 2026.

    uv run python pivot/close_the_gap/classify_misses.py      # writes misses.csv next to this file

Reads (never writes) the job folders of earlier runs in the sibling worktrees:
  dev      pivot-final-a9cf11  dev-pivot_b-*     54 dev tasks, B
  primary  pivot-final-a9cf11  final-pivot_b-*   20 held-out tasks, B
  overnight pivot-overnight    final-pivot_b-*   34 extension + 20 replicate held-out tasks, B
  v2       pivot-v2            final-pivot_bv2-* 20 held-out tasks, Bv2
Each cell keeps its first 3 scored trials per task, as every earlier analysis did.

Four buckets, one per miss, checked in this order:
  harness  the answer was lost by the loop, not the model: no submit_answer call, time limit
  eval     the question or key is at fault: the ambiguous "efficiency by N percent" wording
  tool gap the steam tool cannot take the unit the question uses (inches Hg vacuum), the
           model converted by hand and the conversion was wrong
  model    everything else: rounding away from the computed number, arithmetic slips
The rules are below, one function per template family; anything they do not recognise is
labelled "unclassified" so it is visible rather than guessed.
"""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import analyze_pivot as ap  # noqa: E402

WORKTREES = HERE.parents[2]  # .../590_agents/.claude/worktrees
SOURCES = [
    ("dev", WORKTREES / "pivot-final-a9cf11/pivot/jobs/dev-pivot_b-*"),
    ("primary", WORKTREES / "pivot-final-a9cf11/pivot/jobs/final-pivot_b-*"),
    ("overnight", WORKTREES / "pivot-overnight/pivot/jobs/final-pivot_b-*"),
    ("v2", WORKTREES / "pivot-v2/pivot/jobs/final-pivot_bv2-*"),
]
TRIALS_PER_TASK = 3
PSI_PER_INHG = 0.4911541  # mercury at 32 F, the factor the key uses (pint's inch_Hg)
NUMBER = r"[-+]?\d[\d,]*(?:\.\d+)?"


def trajectory_text(trial: ap.Trial, job_glob: Path) -> str:
    """Every tool observation of one trial, joined (empty if the trial has no trajectory)."""
    for path in job_glob.parent.glob(f"{trial.job}/{trial.task}__*/result.json"):
        if json.loads(path.read_text()).get("id") != trial.trial_id:
            continue
        trajectory = path.parent / "agent" / "trajectory.json"
        if not trajectory.is_file():
            return ""
        steps = json.loads(trajectory.read_text())["steps"]
        observations = [
            str(result.get("content"))
            for step in steps
            for result in (step.get("observation") or {}).get("results", [])
        ]
        return "\n".join(observations)
    return ""


def numbers_in(text: str) -> list[float]:
    return [float(match.replace(",", "")) for match in re.findall(NUMBER, text)]


def instruction(task: ap.Task, tasks_dir: Path) -> str:
    return (tasks_dir / task.name / "instruction.md").read_text()


def used_tools(trial: ap.Trial) -> bool:
    return bool(trial.tool_calls.get("steam_properties") or trial.tool_calls.get("shell"))


def generator_cause(value: float, stem: str) -> tuple[str, str] | None:
    """The relative reading: new output = old output x (1 + N/100)."""
    old = re.search(r"generator produces (" + NUMBER + r") MW", stem)
    gain = re.search(r"efficiency\s+by\s+(" + NUMBER + r")\s+percent", stem)
    if old is None or gain is None:
        return None
    relative = float(old.group(1).replace(",", "")) * (1 + float(gain.group(1)) / 100)
    if abs(value - relative) <= 0.01 * relative:
        return ("eval", "read 'efficiency by N percent' as N% relative (key: N points)")
    return None


def vacuum_cause(value: float, stem: str, trial: ap.Trial) -> tuple[str, str] | None:
    vacuum = re.search(r"(" + NUMBER + r") inches Hg vacuum", stem)
    atm = re.search(r"atmospheric pressure of (" + NUMBER + r") psia", stem)
    if vacuum is None:
        return None
    hg = float(vacuum.group(1))
    atm_psia = float(atm.group(1)) if atm else 14.696
    shortcuts = [atm_psia - hg * 0.5, (29.92 - hg) * atm_psia / 29.92, (29.92 - hg) * 0.5]
    if not used_tools(trial) and any(abs(value - s) <= 0.06 for s in shortcuts):
        return ("tool gap", "inHg vacuum -> psia by hand with a rounded factor (tool takes psia)")
    return None


def subcooling_cause(value: float, key: float, observed: str) -> tuple[str, str] | None:
    if value > key + 10:
        # Typical: 29.92 - 28 = 1.92 inches Hg absolute, then given to the tool as 1.92 psia.
        if '"pressure_psia": 1.92' in observed:
            return ("tool gap", "1.92 inches Hg absolute passed to the tool as 1.92 psia")
        return ("tool gap", "inHg vacuum converted by hand, wrong pressure")
    if abs(value - key) <= 4:
        seen = "the tool's Tsat gave the key" if "99.7" in observed else "no exact Tsat seen"
        return ("model", f"rounded away from the computed value ({seen})")
    return None


def root_cause(trial: ap.Trial, task: ap.Task, tasks_dir: Path, observed: str) -> tuple[str, str]:
    if trial.stop_reason == "no_submission":
        return ("harness", "answered in text, never called submit_answer")
    if trial.stop_reason in ("time_limit", "turn_limit", "incomplete_reply") or trial.exception:
        return ("harness", f"run ended early ({trial.stop_reason or trial.exception})")
    value = trial.submitted_value
    if not isinstance(value, int | float) or isinstance(value, bool):
        return ("unclassified", f"no numeric answer (stop {trial.stop_reason})")
    value = float(value)
    stem = instruction(task, tasks_dir)
    found: tuple[str, str] | None = None
    if task.template == "generator_output":
        found = generator_cause(value, stem)
    elif task.template == "vacuum":
        found = vacuum_cause(value, stem, trial)
    elif task.template == "subcooling":
        found = subcooling_cause(value, task.answer, observed)
    elif abs(value - 10 * task.answer) <= 0.01 * 10 * task.answer:
        found = ("model", "arithmetic slip: 10x the key")
    elif abs(value - task.answer) <= 0.05 * abs(task.answer):
        tools = "after a tool call" if used_tools(trial) else "no tool call"
        found = ("model", f"rounded / approximated within 5% of the key ({tools})")
    return found or ("unclassified", "no rule matched")


def main() -> None:
    gfe = ap.default_dir("nureth22-gfe-variants")
    tasks_dir = gfe / "exports/harbor"  # the original wording, which these runs saw
    tasks = ap.load_tasks(tasks_dir, gfe / "data")
    rows: list[dict[str, object]] = []
    scored_per_cell: Counter[tuple[str, str]] = Counter()
    for label, job_glob in SOURCES:
        trials, _ = ap.first_scored(ap.load_trials(str(job_glob), tasks), TRIALS_PER_TASK)
        for trial in trials:
            if trial.error_code == "infra":
                continue
            scored_per_cell[(label, trial.model)] += 1
            if trial.reward >= 1.0:
                continue
            task = tasks[trial.task]
            observed = trajectory_text(trial, job_glob)
            bucket, detail = root_cause(trial, task, tasks_dir, observed)
            rows.append(
                {
                    "set": label,
                    "model": trial.model,
                    "arm": trial.arm,
                    "task": trial.task,
                    "template": task.template,
                    "key": round(task.answer, 4),
                    "submitted": trial.submitted_value,
                    "unit": trial.submitted_unit,
                    "stop": trial.stop_reason,
                    "tools": json.dumps(trial.tool_calls, sort_keys=True),
                    "bucket": bucket,
                    "detail": detail,
                    "trial_id": trial.trial_id,
                }
            )
    out = HERE / "misses.csv"
    with out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"{len(rows)} wrong runs; scored runs per set and model:")
    for (label, model), n in sorted(scored_per_cell.items()):
        print(f"  {label:9} {model:14} {n}")
    print("\nby bucket and detail:")
    for (bucket, detail), n in Counter((r["bucket"], r["detail"]) for r in rows).most_common():
        print(f"  {n:3}  {bucket:12} {detail}")
    print("\nby bucket, set and model:")
    for key, n in sorted(Counter((r["bucket"], r["set"], r["model"]) for r in rows).items()):
        print(f"  {n:3}  {key}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
