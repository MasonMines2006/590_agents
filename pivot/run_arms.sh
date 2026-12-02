#!/usr/bin/env bash
# Run PIVOT arms on the frozen Harbor tasks with one model.
#
#   pivot/run_arms.sh <dev|final> <model> <arm> [<arm> ...]
#   e.g. TRIALS=3 pivot/run_arms.sh dev gpt-5.6-luna pivot_a1 pivot_b
#        TRIALS=1 pivot/run_arms.sh dev anthropic/claude-haiku-5-5 pivot_b
#
# <model> is a UNC deployment name (gpt-5.6-luna) or a provider spec such as
# anthropic/..., openrouter/<org>/<model>, groq/..., together/..., ollama/<model:tag>
# (see src/agents590/model_providers.py and pivot/MULTI_MODEL.md). Job folders use the
# spec with / and : replaced by _ (anthropic_claude-haiku-5-5).
#
# Settings (environment variables, all optional):
#   TRIALS=3          attempts per task (Harbor -k)
#   CONCURRENCY=6     trials run at once (Harbor -n)
#   TASKS="glob ..."  task-name globs to include (default: every task in the set)
#   TASKS_DIR=...     the frozen exports (default: ../../nureth22-gfe-variants/exports/harbor)
#   EVALS_DIR=...     the course eval repo with Harbor (default: ../../agent_evals)
#   FREEZE_TAG=...    tag the held-out code must match (default: pivot-final-v1)
#   AMENDED_TAG=...   tag the runner files must match (default: pivot-final-v1-amended)
#
# The fixed budget is the same for every arm: 15 model turns and 8,192 output tokens
# per call (set in the agent), 600 s run limit (agent), 300 s Harbor agent timeout
# (the tasks say 660 s, so the multiplier below scales them to 300 s).
set -euo pipefail

if [ "$#" -lt 3 ]; then
  echo "usage: $0 <dev|final> <model> <arm> [<arm> ...]" >&2
  exit 2
fi
SET="$1"; MODEL="$2"; shift 2
# Job folder names cannot hold "/" (and ":" is awkward), e.g. ollama/llama3.1:8b.
MODEL_TAG="$(printf '%s' "$MODEL" | tr '/:' '__')"
# Harbor gets the UNC names with the openai/ prefix, as before; provider specs as given.
case "$MODEL" in
  */*) HARBOR_MODEL="$MODEL" ;;
  *) HARBOR_MODEL="openai/$MODEL" ;;
esac
FREEZE_TAG="${FREEZE_TAG:-pivot-final-v1}"
AMENDED_TAG="${AMENDED_TAG:-pivot-final-v1-amended}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
TASKS_DIR="${TASKS_DIR:-$REPO/../../../../nureth22-gfe-variants/exports/harbor}"
EVALS_DIR="${EVALS_DIR:-$REPO/../../../../agent_evals}"
# Worktrees live three levels below the main checkout; fall back to sibling repos.
[ -d "$TASKS_DIR" ] || TASKS_DIR="$REPO/../nureth22-gfe-variants/exports/harbor"
[ -d "$EVALS_DIR" ] || EVALS_DIR="$REPO/../agent_evals"
TRIALS="${TRIALS:-3}"
CONCURRENCY="${CONCURRENCY:-6}"
HARBOR_TIMEOUT_MULTIPLIER="0.4545"  # 660 s task timeout x 0.4545 = 300 s
ENV_FILE="$REPO/.env"               # read on the host only; never uploaded

case "$SET" in
  dev) ;;
  final)
    # Never run the held-out set on unfrozen code: everything that can change a run (agent,
    # dependencies, adapter, scoring, task list) must equal the pivot-final-v1 tag. Committing
    # results while the final run is going is fine.
    # The runner changed on Dec 1 (pivot-final-v1-amended); these files did not and may not.
    FROZEN=(src pyproject.toml uv.lock pivot/harbor pivot/plan_missing.py pivot/final_subset.txt)
    AMENDED=(pivot/analyze_pivot.py pivot/run_arms.sh pivot/run_final.py)
    # A later multi-model study freezes its own code with its own tag (FREEZE_TAG).
    if ! git -C "$REPO" rev-parse -q --verify "refs/tags/$FREEZE_TAG" >/dev/null ||
       ! git -C "$REPO" rev-parse -q --verify "refs/tags/$AMENDED_TAG" >/dev/null ||
       ! git -C "$REPO" diff --quiet "$FREEZE_TAG" -- "${FROZEN[@]}" ||
       ! git -C "$REPO" diff --quiet "$AMENDED_TAG" -- "${AMENDED[@]}" ||
       [ -n "$(git -C "$REPO" status --porcelain -- src pivot/harbor)" ]; then
      echo "refusing the final set: frozen files must match the tag $FREEZE_TAG" >&2
      exit 1
    fi
    ;;
  *) echo "set must be dev or final" >&2; exit 2 ;;
esac
[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE (copy .env.example)" >&2; exit 1; }

PATTERNS="${TASKS:-pivot-$SET-*}"
TASK_FLAGS=()
for pattern in $PATTERNS; do TASK_FLAGS+=(--include-task-name "$pattern"); done

# Infrastructure settings, learned the hard way on Nov 28-29 (see pivot/RUNBOOK.md):
# - Docker's BuildKit builder deadlocked overnight and every new trial hung at
#   "docker compose build". The classic builder kept working, so use it.
# - The Mac went to idle sleep and network calls failed. `caffeinate -i` (below)
#   prevents idle sleep while Harbor runs. It does NOT stop sleep when the lid closes.
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0 COMPOSE_BAKE=false

mkdir -p "$REPO/pivot/jobs"
for ARM in "$@"; do
  JOB="$SET-$ARM-$MODEL_TAG-$(date +%Y%m%d-%H%M%S)"
  echo "== $JOB: $TRIALS trial(s), concurrency $CONCURRENCY"
  (
    cd "$EVALS_DIR"
    PYTHONPATH="$REPO/pivot/harbor" caffeinate -i uv run --locked harbor run \
      --path "$TASKS_DIR" "${TASK_FLAGS[@]}" \
      --agent pivot_agent:PivotAgent --env docker \
      --ak agent="$ARM" --ak package_path="$REPO" --ak env_file="$ENV_FILE" \
      --model "$HARBOR_MODEL" \
      -k "$TRIALS" -n "$CONCURRENCY" \
      --agent-timeout-multiplier "$HARBOR_TIMEOUT_MULTIPLIER" \
      --jobs-dir "$REPO/pivot/jobs" --job-name "$JOB"
  )
done
