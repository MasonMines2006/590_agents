"""Analysis of the close-the-gap runs, written BEFORE any of their results was read.

    uv run python pivot/close_the_gap/analyze.py          # scores only when every trial is graded
    uv run python pivot/close_the_gap/analyze.py --force  # also scores a run that ended short

Follows pivot/CLOSE_THE_GAP_PLAN.md (analyses 1-6 and the win rule). Exploratory, dev set only.
Writes results/summary.json, results/trials.csv and results/tables.md next to this file.

--jobs and --set exist only to test this script on OLD, already-read jobs (for example
--jobs ../pivot-v2/pivot/jobs --set final --arms pivot_bv2 --force).
"""

import argparse
import csv
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import analyze_pivot as ap  # noqa: E402
import classify_misses as cm  # noqa: E402
import run_dev as rd  # noqa: E402

BASELINE = "pivot_bv2"
LADDER = [("pivot_b3p", "pivot_bv2"), ("pivot_b3t", "pivot_b3p"), ("pivot_b3v", "pivot_b3t")]
BOOTSTRAPS = 10_000
SEED = 590
WIN_GAIN = 0.01  # +1.0 point, pooled over both models
WIN_FLOOR = -0.01  # no model below -1.0 point
WIN_TOKENS = 1.5  # tokens per correct at most 50% above Bv2
OUT = HERE / "results"

Rates = dict[str, float]


# --- loading ------------------------------------------------------------------------------


def sleep_intervals() -> list[tuple[str, str]]:
    """The frozen intervals plus the ones saved during these runs."""
    pairs: set[tuple[str, str]] = set()
    for path in (ap.REPO / "pivot/results/sleep_intervals.json", rd.SLEEP_FILE):
        if path.is_file():
            pairs |= {(str(a), str(b)) for a, b in json.loads(path.read_text())}
    return sorted(pairs)


def result_path(trial: ap.Trial, jobs: Path) -> Path | None:
    for path in jobs.glob(f"{trial.job}/{trial.task}__*/result.json"):
        if json.loads(path.read_text()).get("id") == trial.trial_id:
            return path
    return None


def recheck_sleep(trials: list[ap.Trial], tasks: dict[str, ap.Task], jobs: Path) -> None:
    """ap.load_trials only knows the frozen sleep file; redo is_infra with both files.

    Sleep only matters for trials that ended in an exception (see ap.is_infra).
    """
    sleep = sleep_intervals()
    for trial in trials:
        if not trial.exception:
            continue
        path = result_path(trial, jobs)
        if path is None:
            continue
        result = json.loads(path.read_text())
        trial.slept = ap.slept_during(result.get("agent_execution"), sleep)
        trial.error_code, trial.stale_key = "", False
        ap.classify(trial, tasks[trial.task])


def load_cell(
    jobs: Path, set_name: str, arm: str, model: str, tasks: dict[str, ap.Task]
) -> list[ap.Trial]:
    trials = ap.load_trials(str(jobs / f"{set_name}-{arm}-{model}-*"), tasks)
    recheck_sleep(trials, tasks, jobs)
    kept, _surplus = ap.first_scored(trials, rd.TRIALS)
    return kept


def verify_first(trial: ap.Trial, jobs: Path) -> object:
    """B3v: the provisional answer's value (None if there was no provisional answer)."""
    path = result_path(trial, jobs)
    if path is None:
        return None
    diagnostics = path.parent / "agent" / "pivot_diagnostics.json"
    if not diagnostics.is_file():
        return None
    first = json.loads(diagnostics.read_text()).get("verify_first") or {}
    return first.get("value") if isinstance(first, dict) else None


# --- statistics ---------------------------------------------------------------------------


def scored(trials: list[ap.Trial]) -> list[ap.Trial]:
    return [t for t in trials if t.error_code != "infra"]


def bootstrap(per_task: dict[str, float]) -> tuple[float, float, float]:
    """Mean over tasks and its 95% percentile interval, resampling whole tasks."""
    values = list(per_task.values())
    if not values:
        return (0.0, 0.0, 0.0)
    rng = random.Random(SEED)
    means = sorted(ap.mean(rng.choices(values, k=len(values))) for _ in range(BOOTSTRAPS))
    low, high = means[int(0.025 * BOOTSTRAPS)], means[int(0.975 * BOOTSTRAPS) - 1]
    return (ap.mean(values), low, high)


def task_gains(
    cells: dict[tuple[str, str], list[ap.Trial]], arm: str, base: str, model: str
) -> Rates:
    new = ap.per_task_rate(scored(cells[(arm, model)]))
    old = ap.per_task_rate(scored(cells[(base, model)]))
    return {task: new[task] - old[task] for task in sorted(set(new) & set(old))}


def pooled_gains(
    cells: dict[tuple[str, str], list[ap.Trial]], arm: str, base: str, models: list[str]
) -> Rates:
    """Per task, the gain averaged over models (tasks every model ran in both arms)."""
    per_model = [task_gains(cells, arm, base, model) for model in models]
    shared = set.intersection(*(set(g) for g in per_model)) if per_model else set()
    return {task: ap.mean([g[task] for g in per_model]) for task in sorted(shared)}


def tokens_per_correct(trials: list[ap.Trial]) -> float | None:
    trials = scored(trials)
    correct = sum(1 for t in trials if t.reward >= 1.0)
    tokens = sum(t.input_tokens + t.output_tokens for t in trials)
    return tokens / correct if correct else None


def vote_of_three(trials: list[ap.Trial], tasks: dict[str, ap.Task]) -> tuple[int, int]:
    """(tasks right, tasks) when each task's answer is the median of its trials' numbers."""
    by_task: dict[str, list[float]] = defaultdict(list)
    seen: set[str] = set()
    for trial in scored(trials):
        seen.add(trial.task)
        value = trial.submitted_value
        if isinstance(value, int | float) and not isinstance(value, bool):
            by_task[trial.task].append(float(value))
    right = sum(
        1
        for task in seen
        if by_task[task]
        and ap.close(statistics.median(by_task[task]), tasks[task].answer, tasks[task])
    )
    return right, len(seen)


def grader_agreement(trials: list[ap.Trial], tasks: dict[str, ap.Task]) -> int:
    """Trials where ap.close on the submitted value disagrees with Harbor's reward (expect 0)."""
    disagree = 0
    for trial in scored(trials):
        value = trial.submitted_value
        is_number = isinstance(value, int | float) and not isinstance(value, bool)
        mine = is_number and ap.close(float(value), tasks[trial.task].answer, tasks[trial.task])  # type: ignore[arg-type]
        disagree += int(bool(mine) != (trial.reward >= 1.0))
    return disagree


# --- the report ---------------------------------------------------------------------------


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def points(x: float) -> str:
    return f"{100 * x:+.1f}"


def wrong_runs(
    trials: list[ap.Trial], tasks: dict[str, ap.Task], tasks_dir: Path, jobs: Path
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for trial in scored(trials):
        if trial.reward >= 1.0:
            continue
        task = tasks[trial.task]
        # trajectory_text takes a job glob and searches its parent folder, so pass jobs/<any>.
        observed = cm.trajectory_text(trial, jobs / "*")
        bucket, detail = cm.root_cause(trial, task, tasks_dir, observed)
        rows.append(
            {
                "model": trial.model,
                "arm": trial.arm,
                "task": trial.task,
                "template": task.template,
                "key": round(task.answer, 4),
                "submitted": trial.submitted_value,
                "stop": trial.stop_reason,
                "tools": dict(sorted(trial.tool_calls.items())),
                "bucket": bucket,
                "detail": detail,
            }
        )
    return rows


def complete(cells: dict[tuple[str, str], list[ap.Trial]], n_tasks: int) -> bool:
    for trials in cells.values():
        counts = Counter(t.task for t in scored(trials))
        if len(counts) < n_tasks or min(counts.values()) < rd.TRIALS:
            return False
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--jobs", type=Path, default=rd.rf.JOBS)
    parser.add_argument("--set", dest="set_name", default="dev")
    parser.add_argument("--arms", nargs="+", default=[BASELINE] + [a for a, _ in LADDER])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    gfe = ap.default_dir("nureth22-gfe-variants")
    tasks = ap.load_tasks(gfe / "exports/harbor", gfe / "data")
    names = sorted(name for name in tasks if name.startswith(f"pivot-{args.set_name}-"))
    models = rd.MODELS
    cells = {
        (arm, model): load_cell(args.jobs, args.set_name, arm, model, tasks)
        for arm in args.arms
        for model in models
    }
    if not complete(cells, len(names)) and not args.force:
        graded = sum(len(scored(t)) for t in cells.values())
        print(f"not scored: {graded} of {len(cells) * len(names) * rd.TRIALS} trials graded")
        return

    summary: dict[str, object] = {"generated": datetime.now().isoformat(timespec="seconds")}
    lines = ["# Close the gap: dev-set results (EXPLORATORY)", ""]

    # 1. accuracy per cell, 3. tokens per correct
    lines += [
        "## 1. Accuracy per arm and model (54 dev tasks x 3 trials; Wilson 95% CI)",
        "",
        "| Arm | Model | Correct / n | Accuracy (95% CI) | pass^3 | Tokens / correct "
        "| Model calls / run | Excluded (infra) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    cell_stats: dict[str, object] = {}
    for (arm, model), trials in cells.items():
        stats = ap.cell_summary(trials)
        cell_stats[f"{arm} {model}"] = stats
        low, high = stats["ci95"]  # type: ignore[misc]
        tpc = stats["tokens_per_correct"]
        lines.append(
            f"| {ap.ARM_OF_AGENT.get(arm, arm)} | {model} | {stats['correct']}/{stats['n']} "
            f"| {pct(stats['accuracy'])} ({pct(low)}-{pct(high)}) | {pct(stats['pass_hat_k'])} "  # type: ignore[arg-type]
            f"| {tpc:,.0f} | {stats['mean_model_calls']:.1f} | {stats['infra_errors']} |"
            if tpc is not None
            else f"| {arm} | {model} | {stats['correct']}/{stats['n']} | - | - | - | - | - |"
        )
    summary["cells"] = cell_stats

    # 2. paired gains vs Bv2 and ladder steps, with the win rule
    lines += [
        "",
        "## 2. Paired gain (points; mean over tasks of the per-task accuracy difference; "
        "bootstrap 95% CI over tasks)",
        "",
        "| Comparison | luna | terra | pooled | Tokens / correct vs base (pooled) | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    comparisons = [(arm, BASELINE) for arm in args.arms if arm != BASELINE]
    comparisons += [step for step in LADDER if step[1] != BASELINE and step[0] in args.arms]
    gains: dict[str, object] = {}
    for arm, base in comparisons:
        per_model = {m: bootstrap(task_gains(cells, arm, base, m)) for m in models}
        pooled = bootstrap(pooled_gains(cells, arm, base, models))
        arm_all = [t for m in models for t in cells[(arm, m)]]
        base_all = [t for m in models for t in cells[(base, m)]]
        new_tpc, old_tpc = tokens_per_correct(arm_all), tokens_per_correct(base_all)
        ratio = new_tpc / old_tpc if new_tpc and old_tpc else None
        qualifies = (
            base == BASELINE
            and pooled[0] >= WIN_GAIN
            and all(g[0] >= WIN_FLOOR for g in per_model.values())
            and ratio is not None
            and ratio <= WIN_TOKENS
        )
        verdict = "-"
        if base == BASELINE:
            verdict = ("clear win" if pooled[1] > 0 else "worth carrying") if qualifies else "no"
        cell = " | ".join(
            f"{points(g[0])} ({points(g[1])} to {points(g[2])})"
            for g in [*per_model.values(), pooled]
        )
        ratio_text = f"x{ratio:.2f}" if ratio is not None else "-"
        name = f"{ap.ARM_OF_AGENT.get(arm, arm)} - {ap.ARM_OF_AGENT.get(base, base)}"
        lines.append(f"| {name} | {cell} | {ratio_text} | {verdict} |")
        gains[name] = {"per_model": per_model, "pooled": pooled, "tokens_ratio": ratio}
        gains[name]["verdict"] = verdict  # type: ignore[index]
    summary["gains"] = gains

    # 4. vote of 3
    lines += ["", "## 4. Vote of 3 (median of each task's 3 answers; ceiling check)", ""]
    lines += ["| Arm | luna | terra |", "|---|---|---|"]
    votes: dict[str, object] = {}
    for arm in args.arms:
        row = []
        for model in models:
            right, n = vote_of_three(cells[(arm, model)], tasks)
            votes[f"{arm} {model}"] = [right, n]
            row.append(f"{right}/{n} = {pct(right / n) if n else '-'}")
        lines.append(f"| {ap.ARM_OF_AGENT.get(arm, arm)} | {' | '.join(row)} |")
    summary["vote_of_3"] = votes

    # 5. root causes of every wrong run, and the tasks that still fail
    wrong = [
        row
        for trials in cells.values()
        for row in wrong_runs(trials, tasks, rd.FIXED_TASKS, args.jobs)
    ]
    lines += ["", "## 5. Root causes of the wrong runs", ""]
    lines += ["| Arm | Model | Bucket | Detail | Runs |", "|---|---|---|---|---|"]
    for (arm, model, bucket, detail), n in sorted(
        Counter((r["arm"], r["model"], r["bucket"], r["detail"]) for r in wrong).items()
    ):
        lines.append(f"| {arm} | {model} | {bucket} | {detail} | {n} |")
    lines += [
        "",
        "Every wrong run:",
        "",
        "| Arm | Model | Task | Key | Submitted | Stop | Bucket |",
    ]
    lines += ["|---|---|---|---|---|---|---|"]
    for r in sorted(wrong, key=lambda r: (str(r["arm"]), str(r["task"]), str(r["model"]))):
        lines.append(
            f"| {r['arm']} | {r['model']} | {r['task']} | {r['key']} | {r['submitted']} "
            f"| {r['stop']} | {r['bucket']}: {r['detail']} |"
        )
    summary["wrong_runs"] = wrong

    # B3v only: what the check changed (descriptive)
    if "pivot_b3v" in args.arms:
        changes: Counter[str] = Counter()
        for model in models:
            for trial in scored(cells[("pivot_b3v", model)]):
                first = verify_first(trial, args.jobs)
                if first is None:
                    changes["no provisional answer"] += 1
                    continue
                task = tasks[trial.task]
                was = isinstance(first, int | float) and ap.close(float(first), task.answer, task)
                now = trial.reward >= 1.0
                same = first == trial.submitted_value
                after = "right" if now else "wrong"
                before = "right" if was else "wrong"
                changes[
                    f"kept the same value ({after})" if same else f"changed: {before} -> {after}"
                ] += 1
        lines += ["", "## B3v: what the check did (per run, both models)", ""]
        lines += [f"- {what}: {n}" for what, n in changes.most_common()]
        summary["verify_changes"] = dict(changes)

    # 6. the wording check
    lines += ["", "## 6. Benchmark wording fix: Bv2 on the two generator_output dev tasks", ""]
    lines += ["| Model | Original wording | Fixed wording |", "|---|---|---|"]
    wording: dict[str, object] = {}
    for model in models:
        original = load_cell(rd.WORDING_DIR, args.set_name, BASELINE, model, tasks)
        fixed = [t for t in cells.get((BASELINE, model), []) if t.task in rd.WORDING_TASKS]
        row = []
        for trials in (scored(original), scored(fixed)):
            right = sum(1 for t in trials if t.reward >= 1.0)
            row.append(f"{right}/{len(trials)}")
        wording[model] = row
        lines.append(f"| {model} | {row[0]} | {row[1]} |")
    summary["wording_check"] = wording

    disagreements = sum(grader_agreement(trials, tasks) for trials in cells.values())
    lines += [
        "",
        f"Grader check: {disagreements} runs where the tolerance rule and Harbor's reward differ.",
    ]
    summary["grader_disagreements"] = disagreements

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    (out / "tables.md").write_text("\n".join(lines) + "\n")
    with (out / "trials.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "arm",
                "model",
                "task",
                "template",
                "reward",
                "submitted",
                "stop",
                "error_code",
                "input_tokens",
                "output_tokens",
                "model_calls",
                "tool_calls",
                "trial_id",
            ]
        )
        for trials in cells.values():
            for t in trials:
                writer.writerow(
                    [
                        t.arm,
                        t.model,
                        t.task,
                        t.template,
                        t.reward,
                        t.submitted_value,
                        t.stop_reason,
                        t.error_code,
                        t.input_tokens,
                        t.output_tokens,
                        t.model_calls,
                        json.dumps(t.tool_calls, sort_keys=True),
                        t.trial_id,
                    ]
                )
    print("\n".join(lines))


if __name__ == "__main__":
    main()
