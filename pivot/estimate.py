"""Estimate the held-out run's tokens and wall time from the dev results.

    python3 pivot/estimate.py --trials 5 --concurrency 12

Uses pivot/results/dev_summary.json (from analyze_pivot.py). Per model x arm cell,
the final set has the same number of tasks as dev (54), so:
    runs   = tasks x trials
    tokens = runs x (mean tokens per dev run)
    time   = sum over cells of runs x (mean awake trial seconds) / concurrency
Trial seconds include container setup (~30 s of uv install), which dominates short runs.
"""

import argparse
import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=12, help="trials running at once")
    parser.add_argument("--final-tasks", type=int, default=54)
    args = parser.parse_args()

    dev = json.loads((RESULTS / "dev_summary.json").read_text())
    total_runs = total_tokens = 0
    total_seconds = 0.0
    print(f"{'cell':<22}{'runs':>7}{'tokens':>14}{'trial-hours':>13}")
    for key, cell in dev["cells"].items():
        runs = args.final_tasks * args.trials
        tokens = runs * cell["mean_total_tokens"]
        seconds = runs * cell["awake_trial_seconds"]
        total_runs += runs
        total_tokens += tokens
        total_seconds += seconds
        print(f"{key:<22}{runs:>7}{tokens:>14,.0f}{seconds / 3600:>13.2f}")
    wall_hours = total_seconds / args.concurrency / 3600
    print(
        f"\nTOTAL: {total_runs:,} runs, {total_tokens / 1e6:.1f}M tokens, "
        f"about {wall_hours:.1f} h wall time at {args.concurrency} concurrent trials"
    )


if __name__ == "__main__":
    main()
