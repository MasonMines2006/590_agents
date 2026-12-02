"""Analysis of the Dec 2 overnight follow-ups, written BEFORE their results existed.

    python3 pivot/analyze_overnight.py            # prints every experiment that is complete
    python3 pivot/analyze_overnight.py --force    # also scores experiments that ended short

Follows pivot/OVERNIGHT_PLAN.md. An experiment is scored only once all of its trials are
graded (same blind rule as the primary run); until then it prints its progress only.
Everything here is exploratory and reported separately from the frozen primary result.

Sources:
  primary   pivot-final-a9cf11/pivot/results/final_trials.csv   (frozen, already classified)
  1 ext     pivot-overnight/pivot/jobs/final-*  tasks in ext_subset.txt
  2 v2      pivot-v2/pivot/jobs/final-pivot_{a1v2,bv2}-*
  3 Bp      pivot-v2/pivot/jobs/final-pivot_bp-*
  4 rep     pivot-overnight/pivot/jobs/final-*  tasks in final_subset.txt
"""

import csv
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_pivot as ap  # noqa: E402

WORKTREES = HERE.parents[1]  # .../590_agents/.claude/worktrees
PRIMARY_CSV = WORKTREES / "pivot-final-a9cf11/pivot/results/final_trials.csv"
OVERNIGHT_JOBS = WORKTREES / "pivot-overnight/pivot/jobs"
V2_JOBS = WORKTREES / "pivot-v2/pivot/jobs"
Row = dict[str, Any]
Gain = tuple[float, float, float, int] | None
MODELS = ["gpt-5.6-luna", "gpt-5.6-terra"]
TRIALS = 3
AMBIGUOUS_TEMPLATE = "generator_output"  # the "2 percent" wording (b7240 and its sibling)
TOLERANCES = [0.001, 0.005, 0.01, 0.02, 0.05]
BOOTSTRAPS = 10_000


# --- loading -------------------------------------------------------------------------


def names(tasks_file: Path) -> list[str]:
    lines = tasks_file.read_text().splitlines()
    return [line.split()[0] for line in lines if line.strip() and not line.startswith("#")]


EXT_TASKS = names(WORKTREES / "pivot-overnight/pivot/ext_subset.txt")
PRIMARY_TASKS = names(WORKTREES / "pivot-overnight/pivot/final_subset.txt")


def row(
    model: str,
    arm: str,
    task: str,
    template: str,
    reward: float,
    error: str,
    value: object,
    tokens: float,
) -> dict[str, object]:
    return {
        "model": model,
        "arm": arm,
        "task": task,
        "template": template,
        "reward": reward,
        "error": error,
        "value": value,
        "tokens": tokens,
    }


def load_primary() -> list[dict[str, object]]:
    out = []
    for r in csv.DictReader(PRIMARY_CSV.open()):
        if r["error_code"] == "infra":
            continue
        tokens = float(r["input_tokens"] or 0) + float(r["output_tokens"] or 0)
        out.append(
            row(
                r["model"],
                r["arm"],
                r["task"],
                r["template"],
                float(r["reward"]),
                r["error_code"],
                r["submitted_value"],
                tokens,
            )
        )
    return out


TASKS = ap.load_tasks(
    ap.default_dir("nureth22-gfe-variants") / "exports/harbor",
    ap.default_dir("nureth22-gfe-variants") / "data",
)


def load_new(job_glob: str, task_names: list[str]) -> list[dict[str, object]]:
    trials = [t for t in ap.load_trials(job_glob, TASKS) if t.task in task_names]
    trials, _ = ap.first_scored(trials, TRIALS)
    return [
        row(
            t.model,
            t.arm,
            t.task,
            t.template,
            t.reward,
            t.error_code or "",
            t.submitted_value,
            float(t.input_tokens or 0) + float(t.output_tokens or 0),
        )
        for t in trials
        if t.error_code != "infra"
    ]


# --- statistics ------------------------------------------------------------------------


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else float("nan")


def wilson(k: int, n: int) -> tuple[float, float]:
    return ap.wilson_interval(k, n)


def by_unit(
    rows: list[dict[str, object]], model: str, arm: str, unit: str = "task"
) -> dict[str, list[float]]:
    out: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r["model"] == model and r["arm"] == arm:
            out[str(r[unit])].append(float(r["reward"]))  # type: ignore[arg-type]
    return out


def paired_gain(
    rows_a: list[Row],
    arm_a: str,
    rows_b: list[Row],
    arm_b: str,
    models: list[str],
    unit: str = "task",
) -> Gain:
    """Mean of per-unit (B - A) differences, bootstrap 95% CI over units.

    One unit per model x task (or x template).
    """
    diffs = []
    for m in models:
        a, b = by_unit(rows_a, m, arm_a, unit), by_unit(rows_b, m, arm_b, unit)
        diffs += [mean(b[u]) - mean(a[u]) for u in sorted(set(a) & set(b))]
    if not diffs:
        return None
    rng = random.Random(590)
    boots = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(BOOTSTRAPS))
    return (
        mean(diffs),
        boots[int(0.025 * BOOTSTRAPS)],
        boots[int(0.975 * BOOTSTRAPS) - 1],
        len(diffs),
    )


def fmt_gain(g: Gain) -> str:
    if g is None:
        return "n/a"
    d, lo, hi, n = g
    return f"{d * 100:+.1f} pts (95% CI {lo * 100:+.1f} to {hi * 100:+.1f}; {n} units)"


def cell_line(rows: list[Row], model: str, arm: str) -> str:
    rs = [r for r in rows if r["model"] == model and r["arm"] == arm]
    if not rs:
        return f"{model[8:]:5s} {arm:5s} (no runs)"
    k, n = sum(1 for r in rs if float(r["reward"]) >= 1.0), len(rs)  # type: ignore[arg-type]
    lo, hi = wilson(k, n)
    tokens = sum(float(r["tokens"]) for r in rs) / max(k, 1)  # type: ignore[arg-type]
    errors = defaultdict(int)
    for r in rs:
        if r["error"]:
            errors[str(r["error"])] += 1
    return (
        f"{model[8:]:5s} {arm:5s} {k:3d}/{n:<3d} = {k / n * 100:5.1f}% "
        f"[{lo * 100:4.1f}-{hi * 100:4.1f}]  tokens/correct {tokens:7,.0f}  errors {dict(errors)}"
    )


def tolerance_line(rows: list[Row], model: str, arm: str) -> str:
    rs = [r for r in rows if r["model"] == model and r["arm"] == arm]
    parts = []
    for tol in TOLERANCES:
        ok = 0
        for r in rs:
            task = TASKS[str(r["task"])]
            try:
                value = float(r["value"])  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue
            if abs(value - task.answer) <= max(tol * abs(task.answer), task.abs_floor * tol / 0.01):
                ok += 1
        parts.append(f"{tol * 100:g}%: {ok / len(rs) * 100:5.1f}" if rs else "-")
    return f"{model[8:]:5s} {arm:5s} " + " | ".join(parts)


FORCE = "--force" in sys.argv  # score an experiment that ended short (say so in the report)


def complete(rows: list[Row], cells: list[tuple[str, str]], task_names: list[str]) -> bool:
    want = len(cells) * len(task_names) * TRIALS
    have = sum(1 for r in rows if (r["model"], r["arm"]) in cells and r["task"] in task_names)
    print(
        f"  graded {have} of {want}" + ("  (FORCED: incomplete)" if FORCE and have < want else "")
    )
    return have >= want or (FORCE and have > 0)


# --- the four experiments --------------------------------------------------------------------


def main() -> None:
    primary = load_primary()
    base_arms = ["A0", "A1", "A2", "B"]

    print("\n=== 1. Extension: 34 never-run held-out questions ===")
    ext = load_new(str(OVERNIGHT_JOBS / "final-*"), EXT_TASKS)
    if complete(ext, [(m, a) for m in MODELS for a in base_arms], EXT_TASKS):
        for m in MODELS:
            for a in base_arms:
                print("  " + cell_line(ext, m, a))
        for m in MODELS + ["pooled"]:
            ms = MODELS if m == "pooled" else [m]
            for a, b in [("A1", "B"), ("A2", "B"), ("A0", "B")]:
                print(f"  {m[-5:]:6s} {a}->{b}: {fmt_gain(paired_gain(ext, a, ext, b, ms))}")
        clean = [r for r in ext if r["template"] != AMBIGUOUS_TEMPLATE]
        print("  without the ambiguous template:")
        for m in MODELS:
            print("    " + cell_line(clean, m, "B"))
        both = primary + ext
        print("  combined 54 held-out questions (primary 20 + extension 34):")
        for m in MODELS:
            for a in base_arms:
                print("    " + cell_line(both, m, a))
            by_question = paired_gain(both, "A1", both, "B", [m])
            by_template = paired_gain(both, "A1", both, "B", [m], "template")
            print(f"    {m[8:]} A1->B by question: {fmt_gain(by_question)}")
            print(f"    {m[8:]} A1->B by template: {fmt_gain(by_template)}")
        print("  tolerance sweep (extension):")
        for m in MODELS:
            for a in base_arms:
                print("    " + tolerance_line(ext, m, a))

    print("\n=== 2. Fixed agent (A1v2, Bv2) on the 20 primary questions ===")
    v2 = load_new(str(V2_JOBS / "final-pivot_*v2-*"), PRIMARY_TASKS)
    if complete(v2, [(m, a) for m in MODELS for a in ("A1v2", "Bv2")], PRIMARY_TASKS):
        for m in MODELS:
            for a in ("A1v2", "Bv2"):
                print("  " + cell_line(v2, m, a))
            print("  " + cell_line(primary, m, "A1") + "   (primary, for comparison)")
            print("  " + cell_line(primary, m, "B") + "   (primary, for comparison)")
            print(f"  {m[8:]} B->Bv2: {fmt_gain(paired_gain(primary, 'B', v2, 'Bv2', [m]))}")
            print(f"  {m[8:]} A1->A1v2: {fmt_gain(paired_gain(primary, 'A1', v2, 'A1v2', [m]))}")
            print(f"  {m[8:]} A1v2->Bv2: {fmt_gain(paired_gain(v2, 'A1v2', v2, 'Bv2', [m]))}")

    print("\n=== 3. Library arm Bp (shell + pyXSteam) on the 20 primary questions ===")
    bp = load_new(str(V2_JOBS / "final-pivot_bp-*"), PRIMARY_TASKS)
    if complete(bp, [(m, "Bp") for m in MODELS], PRIMARY_TASKS):
        for m in MODELS:
            print("  " + cell_line(bp, m, "Bp"))
            print(f"  {m[8:]} A1->Bp (data): {fmt_gain(paired_gain(primary, 'A1', bp, 'Bp', [m]))}")
            interface = paired_gain(bp, "Bp", primary, "B", [m])
            print(f"  {m[8:]} Bp->B (typed interface): {fmt_gain(interface)}")

    print("\n=== 4. Replicate the primary 480 ===")
    rep = load_new(str(OVERNIGHT_JOBS / "final-*"), PRIMARY_TASKS)
    if complete(rep, [(m, a) for m in MODELS for a in base_arms], PRIMARY_TASKS):
        for m in MODELS:
            for a in base_arms:
                print(
                    "  "
                    + cell_line(rep, m, a)
                    + "   vs primary: "
                    + cell_line(primary, m, a)[12:30]
                )
            print(f"  {m[8:]} replicate A1->B: {fmt_gain(paired_gain(rep, 'A1', rep, 'B', [m]))}")
            a, b = by_unit(primary, m, "B"), by_unit(rep, m, "B")
            shared = sorted(set(a) & set(b))
            agree = sum(1 for t in shared if round(mean(a[t])) == round(mean(b[t])))
            print(f"  {m[8:]} B per-question majority agrees between nights: {agree}/{len(shared)}")


if __name__ == "__main__":
    main()
