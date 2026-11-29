#!/usr/bin/env bash
# Rerun the trials of an existing PIVOT Harbor job that ended in an infrastructure
# error, keeping every other trial as it is.
#
#   pivot/resume_job.sh pivot/jobs/<job folder>
#
# Harbor's `job resume --filter-error-type` deletes the trials with those exception
# types and runs them again. The removed trials are first copied to
# pivot/jobs/replaced/<job>/ so nothing is lost.
set -euo pipefail
JOB="$(cd "$1" && pwd)"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
EVALS_DIR="${EVALS_DIR:-$REPO/../../../../agent_evals}"
[ -d "$EVALS_DIR" ] || EVALS_DIR="$REPO/../agent_evals"
# Same infrastructure settings as run_arms.sh.
export DOCKER_BUILDKIT=0 COMPOSE_DOCKER_CLI_BUILD=0 COMPOSE_BAKE=false
# Exceptions that come from Docker or the network, never from the model.
INFRA_ERRORS=(EnvironmentStartTimeoutError AgentSetupTimeoutError NetworkConnectionError RuntimeError)
# Normally a model failure, but pass these too when the machine slept mid-run, e.g.
#   EXTRA_ERRORS="AgentTimeoutError NonZeroAgentExitCodeError" pivot/resume_job.sh <job>
read -r -a EXTRA <<< "${EXTRA_ERRORS:-}"
INFRA_ERRORS+=("${EXTRA[@]}")

# Keep a copy of every trial that is about to be rerun.
mkdir -p "$REPO/pivot/jobs/replaced/$(basename "$JOB")"
for result in "$JOB"/*/result.json; do
  if python3 -c "import json,sys; e=(json.load(open(sys.argv[1])).get('exception_info') or {}).get('exception_type'); sys.exit(0 if e in sys.argv[2:] else 1)" "$result" "${INFRA_ERRORS[@]}"; then
    cp -R "$(dirname "$result")" "$REPO/pivot/jobs/replaced/$(basename "$JOB")/"
  fi
done
FLAGS=()
for error in "${INFRA_ERRORS[@]}"; do FLAGS+=(--filter-error-type "$error"); done
cd "$EVALS_DIR"
PYTHONPATH="$REPO/pivot/harbor" caffeinate -i uv run --locked harbor job resume -p "$JOB" "${FLAGS[@]}"
