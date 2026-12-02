#!/usr/bin/env bash
# Run several arms for ONE model, one Harbor job per arm, and stop early on
# rate-limit or quota errors (the plan's "stop immediately" rule).
#
#   pivot/run_matrix.sh <dev|final> <model> <arm> [<arm> ...]
#   e.g. TRIALS=3 CONCURRENCY=6 pivot/run_matrix.sh dev gpt-5.6-luna pivot_a1 pivot_b
#        TRIALS=3 CONCURRENCY=2 pivot/run_matrix.sh dev groq/qwen/qwen3-32b pivot_a1 pivot_b
#
# Run one of these per model at the same time to use both models' rate limits.
set -uo pipefail

SET="$1"; MODEL="$2"; shift 2
# The same folder-safe name run_arms.sh uses (anthropic/claude-x -> anthropic_claude-x).
MODEL_TAG="$(printf '%s' "$MODEL" | tr '/:' '__')"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
# Text that means the provider is throttling us or the quota is gone.
# (rate_limit_error and overloaded_error are Anthropic's names for the same thing.)
LIMIT_PATTERN='RateLimitError|Error code: 429|insufficient_quota|quota|Too Many Requests|rate_limit_error|overloaded_error'

for ARM in "$@"; do
  "$REPO/pivot/run_arms.sh" "$SET" "$MODEL" "$ARM"
  # The newest job for this arm and model.
  JOB="$(ls -dt "$REPO"/pivot/jobs/"$SET-$ARM-$MODEL_TAG"-* | head -1)"
  HITS="$(grep -lE "$LIMIT_PATTERN" "$JOB"/*/agent/stderr.txt 2>/dev/null | wc -l | tr -d ' ')"
  echo "== $(basename "$JOB"): $HITS trial(s) with rate-limit/quota errors"
  if [ "$HITS" -gt 0 ]; then
    echo "STOPPING $MODEL: rate-limit or quota errors in $JOB" >&2
    exit 3
  fi
done
echo "== done: $SET $MODEL $*"
