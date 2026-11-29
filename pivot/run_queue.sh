#!/usr/bin/env bash
# Run PIVOT jobs ONE AT A TIME, so at most CONCURRENCY trials (containers) run in total.
#
#   CONCURRENCY=2 pivot/run_queue.sh <dev|final> "<model> <arm> [<tasks file>]" ...
#   e.g. pivot/run_queue.sh dev "gpt-5.6-luna pivot_b" "gpt-5.6-luna pivot_a0 pivot/dev_subset.txt"
#
# For each entry: if a job for that set/arm/model already exists, it is resumed (only
# its missing or interrupted trials run again); otherwise a new job starts. Stops at
# the first rate-limit or quota error. The watchdog (stall killer + 429 stop) runs
# alongside. Concurrency changes wall time only, never what the model sees.
set -uo pipefail

SET="$1"; shift
REPO="$(cd "$(dirname "$0")/.." && pwd)"
export CONCURRENCY="${CONCURRENCY:-2}" TRIALS="${TRIALS:-3}"
LIMIT_PATTERN='RateLimitError|Error code: 429|insufficient_quota|exceeded your current quota|Too Many Requests'
# Interrupting a job (to change concurrency) leaves cancelled trials; rerun those too.
export EXTRA_ERRORS="${EXTRA_ERRORS:-CancelledError}"

"$REPO/pivot/watchdog.sh" "$SET" &
WATCHDOG=$!

for ENTRY in "$@"; do
  read -r MODEL ARM TASKS_FILE <<< "$ENTRY"
  JOB="$(ls -dt "$REPO"/pivot/jobs/"$SET-$ARM-$MODEL"-* 2>/dev/null | head -1)"
  if [ -n "$JOB" ] && [ -f "$JOB/config.json" ]; then
    echo "== resume $(basename "$JOB") at concurrency $CONCURRENCY"
    # Lower the job's own concurrency setting before resuming it.
    python3 - "$JOB/config.json" "$CONCURRENCY" <<'PY'
import json, sys
path, n = sys.argv[1], int(sys.argv[2])
config = json.load(open(path))
config["n_concurrent_trials"] = n
json.dump(config, open(path, "w"), indent=4)
PY
    "$REPO/pivot/resume_job.sh" "$JOB"
  else
    TASKS=""
    if [ -n "${TASKS_FILE:-}" ]; then
      TASKS="$(grep -v '^#' "$REPO/$TASKS_FILE" | cut -d' ' -f1 | tr '\n' ' ')"
    elif [ "$SET" = "final" ]; then
      TASKS="$(grep -v '^#' "$REPO/pivot/final_subset.txt" | cut -d' ' -f1 | tr '\n' ' ')"
    fi
    TASKS="$TASKS" "$REPO/pivot/run_arms.sh" "$SET" "$MODEL" "$ARM"
    JOB="$(ls -dt "$REPO"/pivot/jobs/"$SET-$ARM-$MODEL"-* | head -1)"
  fi
  if grep -lqE "$LIMIT_PATTERN" "$JOB"/*/agent/stderr.txt 2>/dev/null || [ -f "$REPO/pivot/jobs/STOPPED-$SET.txt" ]; then
    echo "STOPPING: rate-limit or quota errors in $JOB" >&2
    kill "$WATCHDOG" 2>/dev/null
    exit 3
  fi
done
kill "$WATCHDOG" 2>/dev/null
echo "== queue done: $SET"
