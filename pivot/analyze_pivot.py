"""Turn PIVOT's Harbor job folders into the results tables and a JSON summary.

    python3 pivot/analyze_pivot.py dev      # or: final
    python3 pivot/analyze_pivot.py final --jobs "pivot/jobs/final-*"

Reads, for every trial:
- Harbor's result.json: the reward (1 = correct), tokens, timings, exceptions;
- the agent's pivot_diagnostics.json: arm, submitted answer, tool calls, stop reason;
- the task's task.toml + tests/expected.json: template, parent question, the key;
- the generator's variants file: the parent GFE question's printed key and the
  IF97 (tool) vs IAPWS-95 (grader) answers.

Writes pivot/results/<set>_trials.csv (one row per trial, every run kept) and
pivot/results/<set>_summary.json (everything the site and the deck plot), and
prints Markdown tables. Standard library only, so plain `python3` runs it.
"""

import argparse
import csv
import glob
import json
import math
import re
import tomllib
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ARMS = ["A0", "A1", "A2", "B"]
ARM_OF_AGENT = {"pivot_a0": "A0", "pivot_a1": "A1", "pivot_a2": "A2", "pivot_b": "B"}
# Which pairs of arms to compare item by item (lost/gained), most important first.
ARM_PAIRS = [("A1", "B"), ("A0", "A1"), ("A1", "A2"), ("A2", "B"), ("A0", "B")]
Z_95 = 1.959964  # two-sided 95% normal quantile
# Trials were run 12 at a time until the laptop was throttled to 2 at a time
# (Nov 29, ~11:10 EST = 16:10 UTC). Time per run depends on this; accuracy doesn't.
THROTTLE_UTC = "2026-11-29T16:10:00+00:00"
CONCURRENCY_BEFORE = 12
# Harbor exceptions that come from Docker or the network, never from the model.
# Trials that end with one are counted and reported, but left out of accuracy.
INFRA_EXCEPTIONS = {
    "EnvironmentStartTimeoutError",
    "AgentSetupTimeoutError",
    "NetworkConnectionError",
    "RuntimeError",
    "CancelledError",  # we interrupted the job (e.g. to change concurrency)
}


def default_dir(name: str) -> Path:
    """A sibling repo, whether this checkout is the main one or a worktree under .claude/."""
    for base in (REPO.parent, REPO.parents[3] if len(REPO.parents) > 3 else REPO.parent):
        if (base / name).is_dir():
            return base / name
    return REPO.parent / name


# --- statistics ---------------------------------------------------------------------


def wilson_interval(successes: int, n: int) -> tuple[float, float]:
    """Wilson score 95% interval for a proportion. Better than p +/- 1.96 SE near 0 or 1."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denominator = 1 + Z_95**2 / n
    centre = (p + Z_95**2 / (2 * n)) / denominator
    half = Z_95 * math.sqrt(p * (1 - p) / n + Z_95**2 / (4 * n * n)) / denominator
    return (max(0.0, centre - half), min(1.0, centre + half))


# --- loading ------------------------------------------------------------------------


@dataclass
class Task:
    name: str
    variant_id: str
    template: str
    parent_qid: str
    answer: float
    unit: str
    rel_tol: float
    abs_floor: float
    parent_key: float | None = None
    answer_if97: float | None = None
    answer_iapws95: float | None = None
    kind: str = ""


@dataclass
class Trial:
    job: str
    model: str
    arm: str
    task: str
    template: str
    reward: float
    submitted_value: object = None
    submitted_unit: str = ""
    flagged: bool = False
    stop_reason: str = ""
    exception: str = ""
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    agent_seconds: float = 0.0
    trial_seconds: float = 0.0
    model_calls: int = 0
    tool_calls: dict[str, int] = field(default_factory=lambda: {})
    tool_errors: int = 0
    nudges: int = 0
    leak: str = ""
    error_code: str = ""
    stale_key: bool = False
    concurrency: int = 0


def concurrency_at(started_at: str, job_concurrency: int) -> int:
    """How many trials ran at once when a trial started.

    Before THROTTLE_UTC two jobs (one per model) ran side by side, 12 trials in total.
    After it jobs ran one at a time, so the job's own n_concurrent_trials is the total
    (2 by day, 6 overnight; see pivot/concurrency_now.sh).
    """
    from datetime import datetime

    start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
    switch = datetime.fromisoformat(THROTTLE_UTC)
    return CONCURRENCY_BEFORE if start < switch else job_concurrency


def first_number(text: str) -> float | None:
    """The first number in a printed answer option, e.g. '1,589 MW' -> 1589.0."""
    match = re.search(r"-?\d[\d,]*\.?\d*", text)
    if match is None:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def load_tasks(tasks_dir: Path, variants_dir: Path) -> dict[str, Task]:
    """Every exported task, joined with its variant record and parent question."""
    parents: dict[str, dict[str, object]] = {}
    for line in (variants_dir / "items.jsonl").read_text().splitlines():
        if line.strip():
            item = json.loads(line)
            parents[item["qid"]] = item
    variants: dict[str, dict[str, object]] = {}
    for name in ("variants.jsonl", "variants_s590.jsonl"):
        path = variants_dir / name
        if path.is_file():
            for line in path.read_text().splitlines():
                if line.strip():
                    record = json.loads(line)
                    variants[record["variant_id"]] = record

    tasks: dict[str, Task] = {}
    for folder in sorted(tasks_dir.glob("pivot-*")):
        meta = tomllib.loads((folder / "task.toml").read_text())["metadata"]
        expected = json.loads((folder / "tests" / "expected.json").read_text())
        task = Task(
            name=folder.name,
            variant_id=meta["variant_id"],
            template=meta["template_id"],
            parent_qid=meta["parent_qid"],
            answer=float(expected["answer"]),
            unit=expected["unit"],
            rel_tol=float(expected["rel_tol"]),
            abs_floor=float(expected["abs_tol_floor"]),
        )
        variant = variants.get(task.variant_id, {})
        task.kind = str(variant.get("kind", ""))
        if isinstance(variant.get("answer_tool"), int | float):
            task.answer_if97 = float(variant["answer_tool"])  # type: ignore[arg-type]
        if isinstance(variant.get("answer_ref"), int | float):
            task.answer_iapws95 = float(variant["answer_ref"])  # type: ignore[arg-type]
        parent = parents.get(task.parent_qid)
        if parent is not None:
            options = parent.get("options")
            letter = parent.get("answer")
            if isinstance(options, dict) and isinstance(letter, str) and letter in options:
                task.parent_key = first_number(str(options[letter]))
        tasks[task.name] = task
    return tasks


def seconds_between(block: object) -> float:
    """Length of a Harbor {started_at, finished_at} block, in seconds."""
    from datetime import datetime

    if not isinstance(block, dict):
        return 0.0
    try:
        start = datetime.fromisoformat(str(block["started_at"]).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(block["finished_at"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return 0.0
    return (end - start).total_seconds()


def job_concurrency(job_dir: str) -> int:
    """The n_concurrent_trials a Harbor job was started with."""
    try:
        config = json.loads((Path(job_dir) / "config.json").read_text())
    except (OSError, ValueError):
        return 0
    return int(config.get("n_concurrent_trials") or 0)


def load_trials(job_glob: str, tasks: dict[str, Task]) -> list[Trial]:
    trials: list[Trial] = []
    for job_dir in sorted(glob.glob(job_glob)):
        for result_path in sorted(Path(job_dir).glob("*/result.json")):
            result = json.loads(result_path.read_text())
            kwargs = result["config"]["agent"]["kwargs"]
            arm = ARM_OF_AGENT.get(kwargs.get("agent", ""), "?")
            model = str(result["config"]["agent"]["model_name"]).removeprefix("openai/")
            task = tasks.get(result["task_name"])
            rewards = (result.get("verifier_result") or {}).get("rewards") or {}
            trial = Trial(
                job=Path(job_dir).name,
                model=model,
                arm=arm,
                task=result["task_name"],
                template=task.template if task else "",
                reward=float(rewards.get("reward", 0.0)),
                exception=str((result.get("exception_info") or {}).get("exception_type", "")),
                agent_seconds=seconds_between(result.get("agent_execution")),
                concurrency=concurrency_at(
                    str(result.get("started_at") or THROTTLE_UTC), job_concurrency(job_dir)
                ),
                trial_seconds=seconds_between(result),
            )
            agent_result = result.get("agent_result") or {}
            trial.input_tokens = int(agent_result.get("n_input_tokens") or 0)
            trial.cached_tokens = int(agent_result.get("n_cache_tokens") or 0)
            trial.output_tokens = int(agent_result.get("n_output_tokens") or 0)
            read_diagnostics(trial, result_path.parent / "agent" / "pivot_diagnostics.json")
            if task is not None:
                classify(trial, task)
            trials.append(trial)
    return trials


def read_diagnostics(trial: Trial, path: Path) -> None:
    try:
        diagnostics = json.loads(path.read_text())
    except (OSError, ValueError):
        trial.stop_reason = trial.stop_reason or "no_diagnostics"
        return
    submitted = diagnostics.get("submitted") or {}
    trial.submitted_value = submitted.get("value")
    trial.submitted_unit = str(submitted.get("unit", ""))
    trial.flagged = bool(submitted.get("flagged", False))
    trial.stop_reason = str(diagnostics.get("stop_reason", ""))
    trial.model_calls = int(diagnostics.get("model_calls", 0))
    trial.tool_calls = dict(diagnostics.get("tool_calls", {}))
    trial.tool_errors = sum(dict(diagnostics.get("tool_errors", {})).values())
    trial.nudges = int(diagnostics.get("nudges", 0))
    trial.leak = ",".join(diagnostics.get("steam_libraries_reachable", []))


# --- error codes ------------------------------------------------------------------


# Spellings of the same unit, folded to one word so "ft" matches "feet".
UNIT_SYNONYMS = {
    "f": "degf",
    "fahrenheit": "degf",
    "ft": "feet",
    "foot": "feet",
    "psia": "psi",
    "psig": "psi",
    "psid": "psi",
    "lbm": "lbm",
    "lb": "lbm",
    "btu": "btu",
    "pct": "percent",
}


def unit_words(unit: str) -> set[str]:
    """Lower-case unit words, with spelling variants folded together."""
    text = unit.lower().replace("°", "deg").replace("%", " percent ")
    words = set(re.findall(r"[a-z]+", text))
    return {UNIT_SYNONYMS.get(word, word) for word in words}


def close(value: float, target: float, task: Task) -> bool:
    return abs(value - target) <= max(task.rel_tol * abs(target), task.abs_floor)


def classify(trial: Trial, task: Task) -> None:
    """Give every wrong trial ONE error code, and mark stale-key answers.

    Codes (checked in this order): infra (Docker or network failed, not scored),
    timeout_or_crash, no_answer, flagged_wrongly, wrong_unit (the unit named does
    not match the asked unit), wrong_value.
    """
    value = trial.submitted_value
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    # Stale key: the answer matches the PARENT question's printed key instead of
    # this variant's key, i.e. the model answered from memory of the original.
    if is_number and task.parent_key is not None and not close(task.parent_key, task.answer, task):
        trial.stale_key = close(float(value), task.parent_key, task)  # type: ignore[arg-type]
    if trial.exception in INFRA_EXCEPTIONS or (
        # The agent process crashed before the model returned anything: setup (uv, apt)
        # failed or the API connection dropped. Never true of a model that answered.
        trial.exception == "NonZeroAgentExitCodeError" and trial.model_calls == 0
    ):
        trial.error_code = "infra"
        return
    if trial.reward >= 1.0:
        return
    if trial.exception:
        trial.error_code = "timeout_or_crash"
    elif not is_number and not trial.flagged:
        trial.error_code = "no_answer"
    elif trial.flagged:
        trial.error_code = "flagged_wrongly"
    elif unit_words(trial.submitted_unit) and not (
        unit_words(trial.submitted_unit) & unit_words(task.unit)
    ):
        trial.error_code = "wrong_unit"
    else:
        trial.error_code = "wrong_value"


# --- summaries ----------------------------------------------------------------------


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def cell_summary(trials: list[Trial]) -> dict[str, object]:
    """Accuracy, CI, pass^k, cost and errors for one model x arm cell."""
    infra_errors = sum(1 for t in trials if t.error_code == "infra")
    trials = [t for t in trials if t.error_code != "infra"]  # scored trials only
    n = len(trials)
    correct = sum(1 for t in trials if t.reward >= 1.0)
    low, high = wilson_interval(correct, n)
    by_task: dict[str, list[Trial]] = defaultdict(list)
    for t in trials:
        by_task[t.task].append(t)
    k = min((len(v) for v in by_task.values()), default=0)
    pass_all = sum(1 for v in by_task.values() if all(t.reward >= 1.0 for t in v))
    pass_any = sum(1 for v in by_task.values() if any(t.reward >= 1.0 for t in v))
    total_tokens = sum(t.input_tokens + t.output_tokens for t in trials)
    errors: dict[str, int] = defaultdict(int)
    stops: dict[str, int] = defaultdict(int)
    tools: dict[str, int] = defaultdict(int)
    for t in trials:
        if t.error_code:
            errors[t.error_code] += 1
        stops[t.stop_reason] += 1
        for name, count in t.tool_calls.items():
            tools[name] += count
    return {
        "n": n,
        "correct": correct,
        "accuracy": correct / n if n else 0.0,
        "ci95": [low, high],
        "tasks": len(by_task),
        "k": k,
        "pass_hat_k": pass_all / len(by_task) if by_task else 0.0,
        "pass_at_k": pass_any / len(by_task) if by_task else 0.0,
        "mean_input_tokens": mean([t.input_tokens for t in trials]),
        "mean_cached_tokens": mean([t.cached_tokens for t in trials]),
        "mean_output_tokens": mean([t.output_tokens for t in trials]),
        "mean_total_tokens": total_tokens / n if n else 0.0,
        "tokens_per_correct": total_tokens / correct if correct else None,
        "mean_agent_seconds": mean([t.agent_seconds for t in trials]),
        # Wall time is only comparable within one concurrency setting.
        "agent_seconds_by_concurrency": {
            str(level): mean([t.agent_seconds for t in trials if t.concurrency == level])
            for level in sorted({t.concurrency for t in trials})
        },
        "mean_trial_seconds": mean([t.trial_seconds for t in trials]),
        "total_tokens": total_tokens,
        "mean_model_calls": mean([t.model_calls for t in trials]),
        "tool_calls_per_run": {name: count / n for name, count in tools.items()} if n else {},
        "tool_error_rate": (
            sum(t.tool_errors for t in trials)
            / max(1, sum(sum(t.tool_calls.values()) for t in trials))
        ),
        "errors": dict(errors),
        "stop_reasons": dict(stops),
        "stale_key": sum(1 for t in trials if t.stale_key),
        "stale_key_rate": sum(1 for t in trials if t.stale_key) / n if n else 0.0,
        "nudged_runs": sum(1 for t in trials if t.nudges),
        "leaky_runs": sum(1 for t in trials if t.leak),
        "exceptions": sum(1 for t in trials if t.exception),
        "infra_errors": infra_errors,
    }


def majority_correct(trials: list[Trial]) -> dict[str, bool]:
    """Per task: correct in more than half of its trials."""
    by_task: dict[str, list[float]] = defaultdict(list)
    for t in trials:
        by_task[t.task].append(t.reward)
    return {task: sum(r) > len(r) / 2 for task, r in by_task.items()}


def per_task_rate(trials: list[Trial]) -> dict[str, float]:
    by_task: dict[str, list[float]] = defaultdict(list)
    for t in trials:
        by_task[t.task].append(t.reward)
    return {task: sum(r) / len(r) for task, r in by_task.items()}


def lost_and_gained(trials: list[Trial], model: str) -> list[dict[str, object]]:
    """Items each arm pair flips, by per-task majority (> half the trials correct)."""
    rows: list[dict[str, object]] = []
    for before, after in ARM_PAIRS:
        a = majority_correct([t for t in trials if t.model == model and t.arm == before])
        b = majority_correct([t for t in trials if t.model == model and t.arm == after])
        shared = sorted(set(a) & set(b))
        if not shared:
            continue
        rows.append(
            {
                "from": before,
                "to": after,
                "tasks": len(shared),
                "gained": [task for task in shared if b[task] and not a[task]],
                "lost": [task for task in shared if a[task] and not b[task]],
                "both_right": sum(1 for task in shared if a[task] and b[task]),
                "both_wrong": sum(1 for task in shared if not a[task] and not b[task]),
            }
        )
    return rows


def template_accuracy(trials: list[Trial]) -> dict[str, dict[str, float]]:
    table: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for t in trials:
        table[t.template][f"{t.model}|{t.arm}"].append(t.reward)
    return {
        template: {cell: sum(r) / len(r) for cell, r in cells.items()}
        for template, cells in sorted(table.items())
    }


# --- output -------------------------------------------------------------------------


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def markdown(summary: dict[str, object]) -> str:
    cells = summary["cells"]  # type: ignore[index]
    lines = [
        f"## PIVOT results: {summary['set']} set ({summary['n_trials']} trials)",
        "",
        "| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct "
        "| Agent s/run | Tool calls/run | Stale key |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, cell in cells.items():  # type: ignore[union-attr]
        model, arm = key.split("|")
        low, high = cell["ci95"]
        tpc = cell["tokens_per_correct"]
        tool_calls = sum(cell["tool_calls_per_run"].values())
        lines.append(
            f"| {model} | {arm} | {cell['n']} | {pct(cell['accuracy'])} | "
            f"{pct(low)}–{pct(high)} | {pct(cell['pass_hat_k'])} (k={cell['k']}) | "
            f"{cell['mean_total_tokens']:,.0f} | {'-' if tpc is None else f'{tpc:,.0f}'} | "
            f"{cell['mean_agent_seconds']:.1f} | {tool_calls:.1f} | {cell['stale_key']} |"
        )
    lines += ["", "### Error codes (wrong trials only)", ""]
    for key, cell in cells.items():  # type: ignore[union-attr]
        lines.append(
            f"- {key}: {dict(sorted(cell['errors'].items()))} · stops {cell['stop_reasons']}"
        )
    lines += ["", "### Items lost and gained (per-task majority)", ""]
    for model, rows in summary["lost_gained"].items():  # type: ignore[union-attr]
        for row in rows:
            lines.append(
                f"- {model} {row['from']}→{row['to']}: +{len(row['gained'])} gained, "
                f"−{len(row['lost'])} lost, {row['both_right']} both right, "
                f"{row['both_wrong']} both wrong (of {row['tasks']})"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", choices=["dev", "final"])
    parser.add_argument("--jobs", help="glob of job folders (default pivot/jobs/<set>-*)")
    parser.add_argument(
        "--tasks-dir", type=Path, default=default_dir("nureth22-gfe-variants") / "exports/harbor"
    )
    parser.add_argument(
        "--variants-dir", type=Path, default=default_dir("nureth22-gfe-variants") / "data"
    )
    parser.add_argument("--out", type=Path, default=REPO / "pivot" / "results")
    args = parser.parse_args()

    tasks = load_tasks(args.tasks_dir, args.variants_dir)
    job_glob = args.jobs or str(REPO / "pivot" / "jobs" / f"{args.set}-*")
    trials = [t for t in load_trials(job_glob, tasks) if t.task.startswith(f"pivot-{args.set}-")]
    # Per-task views (lost/gained, templates) use scored trials only, never infra failures.
    scored = [t for t in trials if t.error_code != "infra"]
    models = sorted({t.model for t in trials})
    cells: dict[str, object] = {}
    for model in models:
        for arm in ARMS:
            group = [t for t in trials if t.model == model and t.arm == arm]
            if group:
                cells[f"{model}|{arm}"] = cell_summary(group)
    set_tasks = [task for task in tasks.values() if task.name.startswith(f"pivot-{args.set}-")]
    gaps = [
        abs(t.answer_if97 - t.answer_iapws95) / abs(t.answer_iapws95)
        for t in set_tasks
        if t.answer_if97 is not None and t.answer_iapws95 not in (None, 0.0)
    ]
    summary: dict[str, object] = {
        "set": args.set,
        "n_trials": len(trials),
        "models": models,
        "cells": cells,
        "lost_gained": {model: lost_and_gained(scored, model) for model in models},
        "per_task": {
            f"{model}|{arm}": per_task_rate(
                [t for t in scored if t.model == model and t.arm == arm]
            )
            for model in models
            for arm in ARMS
        },
        "templates": template_accuracy(scored),
        "tool_vs_grader_gap": {
            "tasks": len(gaps),
            "max_relative": max(gaps, default=0.0),
            "mean_relative": mean(gaps),
        },
        "task_info": {
            t.name: {"template": t.template, "kind": t.kind, "unit": t.unit} for t in set_tasks
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / f"{args.set}_trials.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(asdict(trials[0]).keys()) if trials else ["job"]
        )
        writer.writeheader()
        for t in trials:
            row = asdict(t)
            row["tool_calls"] = json.dumps(row["tool_calls"])
            writer.writerow(row)
    (args.out / f"{args.set}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    text = markdown(summary)
    (args.out / f"{args.set}_tables.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
