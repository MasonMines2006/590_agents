#!/usr/bin/env bash
# Top up an arm/model so every task has TRIALS scored trials, by running small new jobs.
#
#   CONCURRENCY=2 pivot/fill_missing.sh <dev|final> <model> <arm> <trials> [tasks file]
#
# Why: `harbor job resume --filter-error-type` sometimes deleted failed trials without
# rerunning them (Nov 29). This counts, per task, the trials in ALL jobs of this
# set/arm/model that finished without an exception, then runs one new job per
# "missing count" (tasks missing 1, tasks missing 2, ...). analyze_pivot.py merges
# every job of the same set/arm/model, so the result is one complete cell.
set -uo pipefail

SET="$1"; MODEL="$2"; ARM="$3"; WANT="$4"; TASKS_FILE="${5:-}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
TASKS_DIR="${TASKS_DIR:-$REPO/../../../../nureth22-gfe-variants/exports/harbor}"
[ -d "$TASKS_DIR" ] || TASKS_DIR="$REPO/../nureth22-gfe-variants/exports/harbor"

# Prints lines "<missing count> <task name>" for every task that is short.
PLAN="$(python3 - "$REPO" "$TASKS_DIR" "$SET" "$MODEL" "$ARM" "$WANT" "$TASKS_FILE" <<'PY'
import glob, json, sys
from collections import Counter
from pathlib import Path
repo, tasks_dir, set_name, model, arm, want, tasks_file = sys.argv[1:8]
if tasks_file:
    names = [l.split()[0] for l in (Path(repo) / tasks_file).read_text().splitlines()
             if l.strip() and not l.startswith("#")]
else:
    names = sorted(p.name for p in Path(tasks_dir).glob(f"pivot-{set_name}-*"))
done = Counter()
for path in glob.glob(f"{repo}/pivot/jobs/{set_name}-{arm}-{model}-*/*/result.json"):
    result = json.loads(Path(path).read_text())
    if not result.get("exception_info") and result.get("verifier_result"):
        done[result["task_name"]] += 1
for name in names:
    missing = int(want) - done[name]
    if missing > 0:
        print(missing, name)
PY
)"
if [ -z "$PLAN" ]; then
  echo "fill: $SET $MODEL $ARM already has $WANT scored trials per task"
  exit 0
fi
for missing in $(echo "$PLAN" | cut -d' ' -f1 | sort -u); do
  TASKS="$(echo "$PLAN" | awk -v m="$missing" '$1 == m {print $2}' | tr '\n' ' ')"
  echo "fill: $SET $MODEL $ARM: $(echo "$TASKS" | wc -w | tr -d ' ') task(s) missing $missing trial(s)"
  TASKS="$TASKS" TRIALS="$missing" "$REPO/pivot/run_arms.sh" "$SET" "$MODEL" "$ARM"
done
