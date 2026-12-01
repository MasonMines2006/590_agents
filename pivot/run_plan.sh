#!/usr/bin/env bash
# Run PIVOT cells in complete, balanced ROUNDS of one trial per task.
#
#   pivot/run_plan.sh <dev|final> <trials> "<model> <arm> [<tasks file>]" ...
#   touch pivot/jobs/PAUSE    # pause: finishes the current small job, then waits
#   rm pivot/jobs/PAUSE       # continue
#
# Round r tops every cell up to r scored trials per task before round r+1 starts, so a
# run that stops early is still balanced across arms and models. One job at a time, at
# most CHUNK tasks x 1 trial (about 10 minutes). Nothing is resumed, deleted or rerun
# except infrastructure failures (plan_missing.py). Stops on any 429 or quota error.
set -uo pipefail
SET="$1"; WANT="$2"; shift 2
REPO="$(cd "$(dirname "$0")/.." && pwd)"
JOBS="$REPO/pivot/jobs"
CHUNK="${CHUNK:-10}"
MAX_PASSES="${MAX_PASSES:-8}"   # per cell and round, so nothing can loop forever
DEFAULT_TASKS_FILE=""; [ "$SET" = "final" ] && DEFAULT_TASKS_FILE="pivot/final_subset.txt"
[ -f "$JOBS/STOPPED-$SET.txt" ] && { echo "refusing: see $JOBS/STOPPED-$SET.txt" >&2; exit 3; }

"$REPO/pivot/watchdog.sh" "$SET" & WATCHDOG=$!
caffeinate -is -w $$ &           # no idle sleep; cannot prevent lid-closed sleep
trap 'kill $WATCHDOG 2>/dev/null' EXIT

healthy() {  # wall power, and a container with network whose clock matches the Mac's
  pmset -g batt | grep -q "AC Power" || { echo "waiting: not on wall power"; return 1; }
  local clock; clock="$(perl -e 'alarm 60; exec @ARGV' docker run --rm python:3.12-slim-bookworm \
    python -c 'import time,urllib.request as u; u.urlopen("https://pypi.org/simple/pip/",timeout=20); print(int(time.time()))' 2>/dev/null)"
  [ -n "$clock" ] || { echo "waiting: Docker or network not ready"; return 1; }
  local skew=$(( $(date +%s) - clock )); [ "${skew#-}" -le 60 ] || { echo "waiting: Docker clock off by ${skew}s"; return 1; }
}
ready() {
  while [ -f "$JOBS/PAUSE" ]; do echo "paused $(date '+%a %H:%M')"; sleep 60; done
  until healthy; do sleep 60; done
}
for ROUND in $(seq "$WANT"); do
  for ENTRY in "$@"; do
    read -r MODEL ARM TASKS_FILE <<< "$ENTRY"
    TASKS_FILE="${TASKS_FILE:-$DEFAULT_TASKS_FILE}"
    for _pass in $(seq "$MAX_PASSES"); do
      PLAN="$(python3 "$REPO/pivot/plan_missing.py" "$SET" "$MODEL" "$ARM" "$ROUND" ${TASKS_FILE:+--tasks-file "$TASKS_FILE"})" \
        || { echo "STOPPING: planner failed" >&2; exit 4; }
      [ -z "$PLAN" ] && break
      ready
      TASKS="$(echo "$PLAN" | awk '{print $2}' | head -"$CHUNK" | tr '\n' ' ')"
      NOW="$("$REPO/pivot/concurrency_now.sh")"
      echo "== $(date '+%a %H:%M') round $ROUND $MODEL $ARM: $(echo "$TASKS" | wc -w | tr -d ' ') task(s) at concurrency $NOW"
      TASKS="$TASKS" TRIALS=1 CONCURRENCY="$NOW" "$REPO/pivot/run_arms.sh" "$SET" "$MODEL" "$ARM" || true
      python3 "$REPO/pivot/sleep_log.py" >/dev/null
      python3 "$REPO/pivot/find_limits.py" "$SET" || { echo "STOPPING: rate limit or quota" >&2; exit 3; }
    done
  done
  echo "== $(date '+%a %H:%M') round $ROUND of $WANT done: $SET"
done
echo "== plan done: $SET"
