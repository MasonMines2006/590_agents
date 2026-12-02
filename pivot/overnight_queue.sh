#!/usr/bin/env bash
# Dec 2 overnight queue, in Mason's order (see pivot/OVERNIGHT_PLAN.md):
#   1 extension (already running; we wait for its PID) -> 2 fixed agent -> 3 Bp -> 4 replicate.
# Each step runs even if the one before stopped early; every step logs to pivot/jobs/.
set -u
O="$(cd "$(dirname "$0")/.." && pwd)"                    # worktree pivot-overnight (frozen code)
V="$O/../pivot-v2"                                       # worktree pivot-v2 (branch pivot/v2-fixes)
L="gpt-5.6-luna"; T="gpt-5.6-terra"
say() { echo "== $(date '+%a %H:%M') $*"; }

EXT_PID="$(cat "$O/pivot/jobs/overnight-ext.pid")"
say "waiting for run 1 (extension, pid $EXT_PID)"
while kill -0 "$EXT_PID" 2>/dev/null; do sleep 60; done
say "run 1 finished"

say "run 2: fixed agent (A1v2, Bv2) on the 20 primary tasks"
(cd "$V" && python3 pivot/run_overnight.py --tasks-file pivot/final_subset.txt --trials 3 \
  "$L pivot_a1v2" "$L pivot_bv2" "$T pivot_a1v2" "$T pivot_bv2") > "$V/pivot/jobs/overnight-v2.log" 2>&1
say "run 2 exit $?"

say "run 3: library arm (Bp) on the 20 primary tasks"
(cd "$V" && python3 pivot/run_overnight.py --tasks-file pivot/final_subset.txt --trials 3 \
  "$L pivot_bp" "$T pivot_bp") > "$V/pivot/jobs/overnight-bp.log" 2>&1
say "run 3 exit $?"

say "run 4: replicate the primary 480 (frozen code)"
(cd "$O" && python3 pivot/run_overnight.py --tasks-file pivot/final_subset.txt --trials 3 \
  "$L pivot_a0" "$L pivot_a1" "$L pivot_a2" "$L pivot_b" \
  "$T pivot_a0" "$T pivot_a1" "$T pivot_a2" "$T pivot_b") > "$O/pivot/jobs/overnight-rep.log" 2>&1
say "run 4 exit $?"
say "QUEUE DONE"
