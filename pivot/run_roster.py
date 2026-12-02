"""Run the PIVOT dev pass (or the held-out matrix) for a whole list of models.

    uv run --locked python pivot/run_roster.py smoke --dry-run
    uv run --locked python pivot/run_roster.py smoke
    uv run --locked python pivot/run_roster.py paper --stage final --freeze-tag pivot-multi-v1

The models and their prices live in pivot/models.toml, grouped into tiers (smoke, paper,
all). For each model this script runs the same runners as a hand-typed run:

  dev stage    pivot/run_matrix.sh dev <spec> pivot_a0 pivot_a1 pivot_a2 pivot_b
               (20 dev tasks x 4 arms x 1 trial = 80 runs). A model whose four arms
               already have all their dev trials is skipped, so it is safe to re-run.
  final stage  pivot/run_final.py --trials 3 <all cells>   (240 runs per model; it
               tops up whatever is missing, so it needs no skipping)

Before anything paid starts it prints the plan and the total cost estimate and asks you to
type "yes". UNC deployments (free to you) and OpenRouter ":free" models need no
confirmation. --dry-run prints the plan and stops. Keys are only checked for presence.
"""

import argparse
import os
import subprocess
import sys
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from agents590.model_providers import CHAT_ENDPOINTS

REPO = Path(__file__).resolve().parents[1]
MODELS_FILE = REPO / "pivot" / "models.toml"
DEV_SUBSET = REPO / "pivot" / "dev_subset.txt"
ARMS = ("pivot_a0", "pivot_a1", "pivot_a2", "pivot_b")

# Mean tokens per run, per arm, from pivot/results/final_summary.json (the average of
# gpt-5.6-luna and gpt-5.6-terra). Same basis as pivot/MULTI_MODEL.md. No cache discount.
INPUT_TOKENS_PER_RUN = {"pivot_a0": 667, "pivot_a1": 1758, "pivot_a2": 11603, "pivot_b": 5372}
OUTPUT_TOKENS_PER_RUN = {"pivot_a0": 814, "pivot_a1": 1073, "pivot_a2": 556, "pivot_b": 230}
DEV_TASKS = 20
DEV_TRIALS = 1
FINAL_TASKS = 20
FINAL_TRIALS = 3

STAGES = ("dev", "final")
EXIT_RATE_LIMITED = 3  # what run_matrix.sh returns on a 429 / quota error


@dataclass(frozen=True)
class Model:
    """One row of pivot/models.toml."""

    spec: str  # what you pass to --model, e.g. openrouter/qwen/qwen3-32b
    provider: str  # "unc", "openrouter", "anthropic", ...
    family: str
    line: str
    generation: str
    free: bool  # an OpenRouter ":free" variant
    context: int
    price_in: float  # dollars per million tokens
    price_out: float
    tiers: tuple[str, ...]
    note: str = ""

    @property
    def costs_money(self) -> bool:
        """UNC is free to Mason and :free models cost nothing; everything else is billed."""
        return self.provider != "unc" and not self.free


def run_cost(model: Model, tasks: int, trials: int) -> float:
    """Estimated dollars for `tasks` tasks x 4 arms x `trials` trials (list prices)."""
    input_tokens = sum(INPUT_TOKENS_PER_RUN.values()) * tasks * trials
    output_tokens = sum(OUTPUT_TOKENS_PER_RUN.values()) * tasks * trials
    return (input_tokens * model.price_in + output_tokens * model.price_out) / 1_000_000


def stage_cost(model: Model, stage: str) -> float:
    if stage == "dev":
        return run_cost(model, DEV_TASKS, DEV_TRIALS)
    return run_cost(model, FINAL_TASKS, FINAL_TRIALS)


def key_variable(spec: str, provider: str) -> str | None:
    """The environment variable holding the API key for a model, None if it needs none."""
    if provider == "unc":
        return "OPENAI_API_KEY"
    if provider == "anthropic":
        return "ANTHROPIC_API_KEY"
    endpoint = CHAT_ENDPOINTS.get(provider)
    return endpoint.key_env if endpoint is not None and endpoint.key_required else None


def _models_from_table(rows: list[dict[str, object]], unc: bool) -> list[Model]:
    models: list[Model] = []
    for row in rows:
        spec = str(row["spec"])
        provider = "unc" if unc else spec.partition("/")[0]
        tiers = row.get("tiers", [])
        models.append(
            Model(
                spec=spec,
                provider=provider,
                family=str(row["family"]),
                line=str(row.get("line", "")),
                generation=str(row.get("generation", "")),
                free=spec.endswith(":free"),
                context=int(str(row.get("context", 0))),
                price_in=float(str(row.get("price_in", 0))),
                price_out=float(str(row.get("price_out", 0))),
                tiers=tuple(str(t) for t in tiers) if isinstance(tiers, list) else (),
                note=str(row.get("note", "")),
            )
        )
    return models


def load_models(path: Path = MODELS_FILE) -> list[Model]:
    """Every runnable model: the [[unc]] deployments first, then the [[model]] rows."""
    data = tomllib.loads(path.read_text())
    unc_rows = data.get("unc", [])
    model_rows = data.get("model", [])
    return _models_from_table(unc_rows, unc=True) + _models_from_table(model_rows, unc=False)


def tier_names(models: Sequence[Model]) -> list[str]:
    return sorted({tier for model in models for tier in model.tiers})


def models_in_tier(models: Sequence[Model], tier: str) -> list[Model]:
    chosen = [model for model in models if tier in model.tiers]
    if not chosen:
        raise ValueError(f"Unknown tier '{tier}'. Tiers in models.toml: {tier_names(models)}.")
    return chosen


@dataclass(frozen=True)
class PlanEntry:
    model: Model
    skip_reason: str = ""  # empty = will run


def make_plan(
    models: Sequence[Model], stage: str, is_done: Callable[[str], bool]
) -> list[PlanEntry]:
    """Mark models whose dev pass is already complete. (The final stage tops up itself.)"""
    entries: list[PlanEntry] = []
    for model in models:
        if stage == "dev" and is_done(model.spec):
            entries.append(PlanEntry(model, "dev pass already done"))
        else:
            entries.append(PlanEntry(model))
    return entries


def paid_total(entries: Sequence[PlanEntry], stage: str) -> float:
    return sum(
        stage_cost(e.model, stage) for e in entries if not e.skip_reason and e.model.costs_money
    )


def format_plan(entries: Sequence[PlanEntry], stage: str, tier: str) -> str:
    runs = DEV_TASKS * len(ARMS) * (DEV_TRIALS if stage == "dev" else FINAL_TRIALS)
    lines = [f"Tier '{tier}', stage '{stage}': {runs} runs per model", ""]
    lines.append(f"{'':3}{'model':58}{'cost':>9}  note")
    for entry in entries:
        model = entry.model
        cost = "free" if not model.costs_money else f"${stage_cost(model, stage):.2f}"
        note = entry.skip_reason or ("no confirmation needed" if not model.costs_money else "")
        marker = "-" if entry.skip_reason else "+"
        lines.append(f"{marker:3}{model.spec:58}{cost:>9}  {note}")
    running = [e for e in entries if not e.skip_reason]
    paid = [e for e in running if e.model.costs_money]
    lines += [
        "",
        f"{len(running)} to run ({len(paid)} paid), {len(entries) - len(running)} skipped.",
        f"Estimated paid total: ${paid_total(entries, stage):.2f} (list prices, no cache discount;",
        "talkative reasoning models can cost up to about 2x more).",
    ]
    if any(e.model.free and e.model.provider != "unc" for e in running):
        lines.append(
            "Free OpenRouter models are limited to 50 requests/day (1,000 after buying 10 "
            "credits); one dev pass is about 230 requests."
        )
    return "\n".join(lines)


def missing_keys(
    entries: Sequence[PlanEntry], available: Mapping[str, str | None]
) -> dict[str, list[str]]:
    """Variable name -> specs that need it, for keys that are absent or empty."""
    missing: dict[str, list[str]] = {}
    for entry in entries:
        if entry.skip_reason:
            continue
        variable = key_variable(entry.model.spec, entry.model.provider)
        if variable is not None and not (available.get(variable) or "").strip():
            missing.setdefault(variable, []).append(entry.model.spec)
    return missing


def dev_task_names(subset: Path = DEV_SUBSET) -> list[str]:
    lines = subset.read_text().splitlines()
    return [line.split()[0] for line in lines if line.strip() and not line.startswith("#")]


def runner_spec(model: Model) -> str:
    """The spec the runners expect. Only the UNC deployments are bare names."""
    return model.spec


def dev_command(model: Model) -> tuple[list[str], dict[str, str]]:
    """The run_matrix.sh call (and extra environment) for one model's dev pass."""
    command = ["bash", str(REPO / "pivot" / "run_matrix.sh"), "dev", runner_spec(model), *ARMS]
    env = {
        "TASKS": " ".join(dev_task_names()),
        "TRIALS": str(DEV_TRIALS),
        "CONCURRENCY": "2",
    }
    return command, env


def final_command(models: Sequence[Model], freeze_tag: str) -> tuple[list[str], dict[str, str]]:
    """One run_final.py call for every model x arm cell (it runs balanced rounds)."""
    cells = [f"{runner_spec(model)} {arm}" for model in models for arm in ARMS]
    command = [sys.executable, str(REPO / "pivot" / "run_final.py"), "--trials", "3", *cells]
    return command, {"FREEZE_TAG": freeze_tag, "AMENDED_TAG": freeze_tag}


def dev_pass_done(spec: str) -> bool:
    """True when plan_missing.py says all four arms have their one trial per dev task."""
    for arm in ARMS:
        result = subprocess.run(
            [
                sys.executable,
                str(REPO / "pivot" / "plan_missing.py"),
                "dev",
                spec,
                arm,
                str(DEV_TRIALS),
                "--tasks-file",
                "pivot/dev_subset.txt",
            ],
            capture_output=True,
            text=True,
            cwd=REPO,
        )
        if result.returncode != 0 or result.stdout.strip():
            return False
    return True


def run_command(command: list[str], extra_env: dict[str, str]) -> int:
    return subprocess.run(command, cwd=REPO, env={**os.environ, **extra_env}).returncode


def ask_yes(prompt: str) -> bool:
    return input(prompt).strip().lower() == "yes"


def run_roster(
    entries: Sequence[PlanEntry],
    stage: str,
    freeze_tag: str,
    execute: Callable[[list[str], dict[str, str]], int] = run_command,
) -> dict[str, int]:
    """Run everything that is not skipped. Returns spec -> exit code."""
    running = [e.model for e in entries if not e.skip_reason]
    if stage == "final":
        command, env = final_command(running, freeze_tag)
        code = execute(command, env)
        return {model.spec: code for model in running}
    results: dict[str, int] = {}
    for model in running:
        command, env = dev_command(model)
        results[model.spec] = execute(command, env)
        if results[model.spec] == EXIT_RATE_LIMITED:
            print(f"!! {model.spec} hit a rate limit or quota; moving on to the next model.")
    return results


def main(
    argv: Sequence[str] | None = None,
    *,
    is_done: Callable[[str], bool] = dev_pass_done,
    confirm: Callable[[str], bool] = ask_yes,
    execute: Callable[[list[str], dict[str, str]], int] = run_command,
    models_file: Path = MODELS_FILE,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tier", help="smoke, paper, all (see pivot/models.toml)")
    parser.add_argument("--stage", choices=STAGES, default="dev")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and stop")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation for paid models")
    parser.add_argument("--env-file", default=str(REPO / ".env"))
    parser.add_argument("--freeze-tag", default="", help="git tag of the frozen code (final stage)")
    args = parser.parse_args(argv)

    try:
        models = models_in_tier(load_models(models_file), args.tier)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    entries = make_plan(models, args.stage, is_done)
    print(format_plan(entries, args.stage, args.tier))
    if args.dry_run:
        return 0
    if args.stage == "final" and not args.freeze_tag:
        print(
            "The final stage needs --freeze-tag (the tag you froze the code with).", file=sys.stderr
        )
        return 2

    env_values = {**dotenv_values(args.env_file), **os.environ}
    absent = missing_keys(entries, env_values)
    if absent:
        for variable, specs in absent.items():
            print(f"Missing {variable} in {args.env_file} (needed by {len(specs)} model(s)).")
        return 2
    total = paid_total(entries, args.stage)
    if total > 0 and not args.yes:
        if not confirm(f"This will spend about ${total:.2f}. Type 'yes' to start: "):
            print("Not started.")
            return 1
    results = run_roster(entries, args.stage, args.freeze_tag, execute)
    failed = {spec: code for spec, code in results.items() if code != 0}
    print(f"Finished: {len(results) - len(failed)} ok, {len(failed)} with errors.")
    for spec, code in failed.items():
        print(f"  {spec}: exit {code}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
