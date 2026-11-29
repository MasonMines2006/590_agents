#!/usr/bin/env bash
# Stop PIVOT's Harbor runs at the first rate-limit or quota error.
#
#   pivot/watchdog.sh <dev|final> &
#
# Every 60 s it searches this repo's job logs for that set. On a hit it writes
# pivot/jobs/STOPPED-<set>.txt (which trial, which error line) and sends SIGINT to
# the `harbor run` processes writing into this repo's pivot/jobs, so Harbor stops
# and keeps every finished trial. It never retries anything.
set -uo pipefail

SET="$1"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
JOBS="$REPO/pivot/jobs"
PATTERN='RateLimitError|Error code: 429|insufficient_quota|exceeded your current quota|Too Many Requests'

IDLE_CHECKS=0  # minutes in a row with no harbor run (e.g. between two arms)
while true; do
  sleep 60
  HIT="$(grep -lE "$PATTERN" "$JOBS"/"$SET"-*/*/agent/stderr.txt 2>/dev/null | head -1)"
  if [ -n "$HIT" ]; then
    {
      echo "stopped at $(date): rate-limit or quota error"
      echo "trial: $HIT"
      grep -hE "$PATTERN" "$HIT" | head -3
    } > "$JOBS/STOPPED-$SET.txt"
    pkill -INT -f "harbor run.*$JOBS" || true
    echo "watchdog: stopped $SET runs, see $JOBS/STOPPED-$SET.txt" >&2
    exit 3
  fi
  # Exit quietly once no harbor run for this repo has been seen for 3 minutes.
  if pgrep -f "harbor run.*$JOBS" >/dev/null; then IDLE_CHECKS=0; else IDLE_CHECKS=$((IDLE_CHECKS + 1)); fi
  [ "$IDLE_CHECKS" -ge 3 ] && exit 0
done
