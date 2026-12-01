#!/usr/bin/env bash
# Once a minute: stop on 429/quota, kill stuck Docker steps, prune finished images.
#   pivot/watchdog.sh <dev|final>     (started by run_plan.sh, ends with it)
set -uo pipefail
SET="$1"; REPO="$(cd "$(dirname "$0")/.." && pwd)"; JOBS="$REPO/pivot/jobs"; MINUTES=0
while true; do
  sleep 60; MINUTES=$((MINUTES + 1))
  python3 "$REPO/pivot/kill_stalled.py" "$SET" --minutes 20 >&2 || true
  if ! python3 "$REPO/pivot/find_limits.py" "$SET"; then
    pkill -INT -f "harbor run.*$JOBS.*$SET-pivot" || true; exit 3
  fi
  [ $((MINUTES % 10)) -eq 0 ] && "$REPO/pivot/prune_images.sh"
done
