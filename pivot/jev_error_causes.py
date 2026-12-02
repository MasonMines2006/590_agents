"""Why was each wrong answer wrong? Code decides what it can; Jev judges the rest. EXPLORATORY.

    python3 pivot/jev_error_causes.py --dry-run   # counts + one example request, no API key needed
    TYPESAFE_API_KEY=... python3 pivot/jev_error_causes.py

Scope: every graded run whose error code is `wrong_value`, across the frozen primary 480 and the
four Dec 2 follow-up runs. The frozen results and their error codes are not changed: this adds a
second, finer label ("cause") beside them.

Who decides what:
  code  stale key (answered the parent question's printed key), rounded too coarsely (the key
        rounded to the submitted number of significant figures IS the submitted value), and
        "no visible work" (only a submit_answer call: the model's reasoning is hidden).
  Jev   only for runs with visible work (shell code, tool calls or written steps). It reads the
        question and a trimmed copy of the work and answers four narrow questions (QUESTIONS).
        It never checks numbers: steam-table values and arithmetic are exactly what it is bad at.
  code  turns Jev's probabilities into one cause with fixed rules (cause_from_jev).

Validation built in: for runs where code KNOWS where the steam values came from (a steam_properties
call, pyXSteam in the shell, or printed tables in the conversation), we compare Jev's
`property_source` answer with the truth and report the agreement. A 30-run sample sheet is written
for a person to label by hand; agreement on that sheet is the real test.
"""

from __future__ import annotations

import argparse
import ast
import csv
import glob
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_overnight as ao  # noqa: E402
import analyze_pivot as ap  # noqa: E402
from jev import Json, Post, ask, choice, http_post, noul  # noqa: E402

FLAG = 0.7  # Noul probability at or above which we act on a "yes"
EVIDENCE_MIN = 0.5  # below this, Jev says the work doesn't show enough to tell
SOURCE_MIN = 0.67  # Choice probability needed to act on property_source (TypeSafe docs' example)
WORK_CHARS = 5000  # trimmed work sent to Jev (head + tail): large state full of noise hurts it
SAMPLE_SIZE = 30
SEED = 590
QUESTION_END = "There are no answer choices"
RESULTS = HERE / "results"

# (name, jobs directory, task list); each keeps the first 3 scored trials per task and cell
SOURCES = [
    ("primary", ao.WORKTREES / "pivot-final-a9cf11/pivot/jobs", ao.PRIMARY_TASKS),
    ("ext", ao.OVERNIGHT_JOBS, ao.EXT_TASKS),
    ("rep", ao.OVERNIGHT_JOBS, ao.PRIMARY_TASKS),
    ("v2_bp", ao.V2_JOBS, ao.PRIMARY_TASKS),
]

SOURCE_OPTIONS = {
    "tool_or_library": "Steam property values came from calling a steam-property tool or library "
    "(for example steam_properties, or pyXSteam / XSteam in Python code).",
    "printed_tables": "Steam property values were read from steam tables printed in the chat.",
    "typed_from_memory": "Steam property values were typed in as plain numbers, from memory.",
    "own_formula": "Steam property values came from an approximate formula the agent wrote.",
    "none_needed": "The work uses no steam property values at all.",
}

QUESTIONS: dict[str, Json] = {
    "evidence": noul(
        "Does `work` show enough of how the agent reached `submitted` (code, tool calls or "
        "written steps) to tell what kind of mistake it made?"
    ),
    "misread": noul(
        "Does `work` solve for a different quantity, state point or interpretation than `question` "
        "asks for (for example reading a percent change differently, or using the wrong location)?"
    ),
    "assumption": noul(
        "Does `work` rely on an assumption that `question` does not state and that changes the "
        "answer (for example treating a process as ideal or a state as saturated, unprompted)?"
    ),
    "property_source": choice(
        "In `work`, where did the steam property values (enthalpy, entropy, saturation temperature "
        "and so on) come from?",
        SOURCE_OPTIONS,
    ),
}


# --- reading a run ----------------------------------------------------------------------


def trial_dir(jobs: Path, trial: ap.Trial) -> Path:
    for result in glob.glob(str(jobs / trial.job / f"{trial.task}__*" / "result.json")):
        if json.loads(Path(result).read_text()).get("id") == trial.trial_id:
            return Path(result).parent
    raise FileNotFoundError(f"no trial dir for {trial.job} {trial.task} {trial.trial_id}")


def read_steps(directory: Path) -> list[dict[str, Any]]:
    return json.loads((directory / "agent" / "trajectory.json").read_text())["steps"]


def calls_of(step: dict[str, Any]) -> list[dict[str, Any]]:
    """tool_calls is a list in newer runs and a Python-repr string in older ones."""
    raw = step.get("tool_calls") or []
    return ast.literal_eval(raw) if isinstance(raw, str) else list(raw)


def question_of(steps: list[dict[str, Any]]) -> str:
    first = str(steps[0].get("message") or "")
    body = first.split("\n", 1)[1] if "\n" in first else first
    return " ".join(body.partition(QUESTION_END)[0].split())


def has_work(steps: list[dict[str, Any]]) -> bool:
    for step in steps[1:]:
        if str(step.get("message") or "").strip():
            return True
        if any(call["function_name"] != "submit_answer" for call in calls_of(step)):
            return True
    return False


def work_text(steps: list[dict[str, Any]]) -> str:
    """The agent's visible work as plain text, trimmed to head + tail."""
    parts = []
    for step in steps[1:]:
        if message := str(step.get("message") or "").strip():
            parts.append(f"[agent says] {message[:800]}")
        for call in calls_of(step):
            parts.append(f"[calls {call['function_name']}] {str(call.get('arguments'))[:1200]}")
        if observation := step.get("observation"):
            parts.append(f"[result] {str(observation)[:400]}")
    text = "\n".join(parts)
    if len(text) <= WORK_CHARS:
        return text
    half = WORK_CHARS // 2
    return text[:half] + "\n[... middle trimmed ...]\n" + text[-half:]


def known_source(trial: ap.Trial, steps: list[dict[str, Any]]) -> str | None:
    """Where the steam values came from, when code can tell for sure (used to check Jev)."""
    calls = [call for step in steps for call in calls_of(step)]
    if any(call["function_name"] == "steam_properties" for call in calls):
        return "tool_or_library"
    if any("XSteam" in str(call.get("arguments")) for call in calls):
        return "tool_or_library"
    if trial.tables_read:
        return "printed_tables"
    return None


# --- deciding the cause -------------------------------------------------------------------


def sig_figs(value: float) -> int:
    """Significant figures of a submitted number: 20 -> 1, 18.8 -> 3, 1250 -> 3, 0.052 -> 2.

    Trailing zeros of a whole number don't count (a model that writes "20" for 18.76 rounded).
    """
    mantissa = f"{abs(value):.10g}".split("e")[0]  # '20', '18.8', '1250', '0.052'
    if "." in mantissa:
        digits = mantissa.replace(".", "").lstrip("0")
    else:
        digits = mantissa.lstrip("0").rstrip("0")
    return max(len(digits), 1)


def round_sig(x: float, n: int) -> float:
    if x == 0:
        return 0.0
    return round(x, n - 1 - math.floor(math.log10(abs(x))))


def code_cause(trial: ap.Trial, key: float, steps: list[dict[str, Any]]) -> str | None:
    if trial.stale_key:
        return "stale_key"
    try:
        value = float(trial.submitted_value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    n = sig_figs(value)
    if n <= 2 and math.isclose(round_sig(key, n), value, rel_tol=1e-9):
        return "rounded_too_coarsely"
    if not has_work(steps):
        return "no_visible_work"
    return None


def cause_from_jev(answers: dict[str, Json]) -> str:
    if answers["evidence"]["noul"] < EVIDENCE_MIN:
        return "unclear"
    if answers["misread"]["noul"] >= FLAG:
        return "misread_question"
    if answers["assumption"]["noul"] >= FLAG:
        return "unstated_assumption"
    source = answers["property_source"]
    picked = source["choice"]
    if (
        picked in ("typed_from_memory", "own_formula")
        and source["probabilities"][picked] >= SOURCE_MIN
    ):
        return "imprecise_property_values"
    return "unclear"


def jev_state(
    question: str, trial: ap.Trial, key: float, unit: str, steps: list[dict[str, Any]]
) -> Json:
    return {
        "question": question,
        "submitted": f"{trial.submitted_value} {trial.submitted_unit}".strip(),
        "correct_answer": f"{key:.4g} {unit}",
        "work": work_text(steps),
    }


# --- running it -----------------------------------------------------------------------------


def wrong_runs() -> list[tuple[str, Path, ap.Trial]]:
    runs = []
    for name, jobs, tasks in SOURCES:
        trials = [t for t in ap.load_trials(str(jobs / "final-*"), ao.TASKS) if t.task in tasks]
        trials, _ = ap.first_scored(trials, ao.TRIALS)
        runs += [(name, jobs, t) for t in trials if t.error_code == "wrong_value"]
    return runs


def label(run: tuple[str, Path, ap.Trial], post: Post, dry_run: bool) -> dict[str, Any]:
    source, jobs, trial = run
    task = ao.TASKS[trial.task]
    directory = trial_dir(jobs, trial)
    steps = read_steps(directory)
    row: dict[str, Any] = {
        "source": source,
        "model": trial.model[8:],
        "arm": trial.arm,
        "task": trial.task,
        "template": trial.template,
        "submitted": trial.submitted_value,
        "key": task.answer,
        "trial_dir": str(directory.relative_to(ao.WORKTREES)),  # no home-folder path in results
        "known_source": known_source(trial, steps) or "",
    }
    row["cause"] = code_cause(trial, task.answer, steps)
    row["decided_by"] = "code" if row["cause"] else "jev"
    if row["cause"] or dry_run:
        return row
    answers = ask(
        jev_state(question_of(steps), trial, task.answer, task.unit, steps), QUESTIONS, post
    )
    row["cause"] = cause_from_jev(answers)
    row |= {name: answers[name]["noul"] for name in ("evidence", "misread", "assumption")}
    row["property_source"] = answers["property_source"]["choice"]
    row["property_source_p"] = answers["property_source"]["probabilities"][row["property_source"]]
    return row


def summary(rows: list[dict[str, Any]]) -> str:
    causes = sorted({r["cause"] or "(jev, not run)" for r in rows})
    arms = sorted({r["arm"] for r in rows})
    lines = [
        "# Why wrong answers were wrong (exploratory; code + Jev)",
        "",
        f"{len(rows)} `wrong_value` runs. Columns are arms; cells are run counts.",
        "",
        "| Cause | " + " | ".join(arms) + " | Total |",
        "|---|" + "---|" * (len(arms) + 1),
    ]
    for cause in causes:
        counts = [
            sum(1 for r in rows if (r["cause"] or "(jev, not run)") == cause and r["arm"] == a)
            for a in arms
        ]
        lines.append(f"| {cause} | " + " | ".join(map(str, counts)) + f" | {sum(counts)} |")
    checked = [r for r in rows if r.get("property_source") and r["known_source"]]
    agree = sum(1 for r in checked if r["property_source"] == r["known_source"])
    lines += [
        "",
        "## Check against code-known property sources",
        "",
        f"Jev's `property_source` matches the known source on {agree} of {len(checked)} runs"
        + (f" ({agree / len(checked):.0%})." if checked else "."),
        "",
        "Hand-label `jev_label_sample.csv` (column `mason_cause`) for the real accuracy check.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dry-run", action="store_true", help="no API calls; print counts and one request"
    )
    args = parser.parse_args()

    runs = wrong_runs()
    rows = []
    for i, run in enumerate(runs, start=1):
        rows.append(label(run, http_post, args.dry_run))
        if i % 25 == 0:
            print(f"{i}/{len(runs)}")
    print(Counter((r["decided_by"], r["cause"] or "-") for r in rows).most_common())
    if args.dry_run:
        example = next(
            run for run, row in zip(runs, rows, strict=True) if row["decided_by"] == "jev"
        )
        _, jobs, trial = example
        steps = read_steps(trial_dir(jobs, trial))
        task = ao.TASKS[trial.task]
        state = jev_state(question_of(steps), trial, task.answer, task.unit, steps)
        print(json.dumps({"state": state, "questions": QUESTIONS}, indent=1)[:4000])
        return
    RESULTS.mkdir(exist_ok=True)
    fields = sorted({key for row in rows for key in row})
    with (RESULTS / "jev_error_causes.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    jev_rows = [r for r in rows if r["decided_by"] == "jev"]
    sample = random.Random(SEED).sample(jev_rows, min(SAMPLE_SIZE, len(jev_rows)))
    with (RESULTS / "jev_label_sample.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["arm", "model", "task", "template", "trial_dir", "cause", "mason_cause"],
        )
        writer.writeheader()
        writer.writerows(
            {
                **{k: r[k] for k in ("arm", "model", "task", "template", "trial_dir", "cause")},
                "mason_cause": "",
            }
            for r in sample
        )
    (RESULTS / "jev_error_causes.md").write_text(summary(rows))
    print(f"wrote {RESULTS / 'jev_error_causes.md'}")


if __name__ == "__main__":
    main()
