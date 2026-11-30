#!/usr/bin/env bash
# Run PIVOT cells to completion in small chunks, following the concurrency schedule.
#
#   pivot/run_plan.sh <dev|final> <trials> "<model> <arm> [<tasks file>]" ...
#   e.g. pivot/run_plan.sh final 5 "gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_a1"
#
# For each cell (model x arm) it repeats: count the scored trials each task already
# has (across every job of that cell); take up to CHUNK tasks that are short; run ONE
# new Harbor job for them at the concurrency pivot/concurrency_now.sh gives right now.
# So concurrency changes at most one chunk (~10-25 min) after a schedule boundary, no
# trial is ever deleted or resumed, and each trial's concurrency is its job's setting.
# Only one job runs at a time. Stops at the first rate-limit/quota error.
set -uo pipefail

SET="$1"; WANT="$2"; shift 2
REPO="$(cd "$(dirname "$0")/.." && pwd)"
TASKS_DIR="${TASKS_DIR:-$REPO/../../../../nureth22-gfe-variants/exports/harbor}"
[ -d "$TASKS_DIR" ] || TASKS_DIR="$REPO/../nureth22-gfe-variants/exports/harbor"
CHUNK="${CHUNK:-10}"            # tasks per job
MAX_PASSES="${MAX_PASSES:-12}"  # per cell, so a task that always fails can't loop forever
LIMIT_PATTERN='RateLimitError|Error code: 429|insufficient_quota|exceeded your current quota|Too Many Requests'
DEFAULT_TASKS_FILE=""
[ "$SET" = "final" ] && DEFAULT_TASKS_FILE="pivot/final_subset.txt"

"$REPO/pivot/watchdog.sh" "$SET" &
WATCHDOG=$!
trap 'kill $WATCHDOG 2>/dev/null' EXIT

# Prints "<missing> <task>" lines for the short tasks of one cell.
plan() {
    python3 "$REPO/pivot/plan_missing.py" "$SET" "$1" "$2" "$WANT" ${3:+--tasks-file "$3"}
}

for ENTRY in "$@"; do
  read -r MODEL ARM TASKS_FILE <<< "$ENTRY"
  TASKS_FILE="${TASKS_FILE:-$DEFAULT_TASKS_FILE}"
  for _pass in $(seq "$MAX_PASSES"); do
    PLAN="$(plan "$MODEL" "$ARM" "$TASKS_FILE")"
    [ -z "$PLAN" ] && { echo "== $SET $MODEL $ARM complete"; break; }
    # Tasks missing the same number of trials go in one job (Harbor's -k is per job).
    MISSING="$(echo "$PLAN" | cut -d' ' -f1 | sort -rn | head -1)"
    TASKS="$(echo "$PLAN" | awk -v m="$MISSING" '$1 == m {print $2}' | head -"$CHUNK" | tr '\n' ' ')"
    NOW="$("$REPO/pivot/concurrency_now.sh")"
    echo "== $SET $MODEL $ARM: $(echo "$TASKS" | wc -w | tr -d ' ') task(s) x $MISSING trial(s) at concurrency $NOW"
    TASKS="$TASKS" TRIALS="$MISSING" CONCURRENCY="$NOW" "$REPO/pivot/run_arms.sh" "$SET" "$MODEL" "$ARM"
    JOB="$(ls -dt "$REPO"/pivot/jobs/"$SET-$ARM-$MODEL"-* | head -1)"
    if grep -lqE "$LIMIT_PATTERN" "$JOB"/*/agent/stderr.txt 2>/dev/null || [ -f "$REPO/pivot/jobs/STOPPED-$SET.txt" ]; then
      echo "STOPPING: rate-limit or quota errors in $JOB" >&2
      exit 3
    fi
  done
done
echo "== plan done: $SET"
