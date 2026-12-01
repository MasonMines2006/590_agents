.PHONY: setup check test smoke sandbox clean pivot-dev pivot-final pivot-runs

# ---- PIVOT (COMP 590H final project) -------------------------------------
# Live runs cost model quota. Jobs run one at a time (pivot/run_plan.sh).
# Override per run, e.g.: make pivot-dev TRIALS=3 CONCURRENCY_FIXED=2
TRIALS ?= 3
FINAL_TRIALS ?= 3
PIVOT_ARMS = pivot_a1 pivot_b pivot_a0 pivot_a2
# The final run uses a fixed, stratified 20-task subset (pivot/select_final_subset.py),
# 480 runs at 3 trials, chosen before any final result existed.
FINAL_TASKS := $(shell grep -v '^\#' pivot/final_subset.txt | cut -d' ' -f1 | tr '\n' ' ')

setup:
	uv sync --locked

check:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked pyright

test:
	uv run --locked python -m pytest

# Makes one billable UNC Azure Responses API request.
smoke:
	uv run --locked --env-file .env openai-smoke

# Open a shell in a throwaway Docker container for local agent sessions.
#  - Only this repo is visible to the agent (mounted at /work). Your home
#    folder, SSH keys and other projects are not.
#  - .env is passed as environment variables with --env-file. The file itself
#    is hidden: /dev/null is mounted over /work/.env, so `cat .env` is empty.
#  - The container's virtualenv lives in /opt/venv, so it never touches the
#    macOS .venv in this folder.
#  - --rm deletes the container when you exit. Changes under /work are real
#    changes to this repo, so commit or branch first.
# Inside, run e.g.: uv run agents590-chat --session demo -i "..."
SANDBOX_IMAGE ?= ghcr.io/astral-sh/uv:python3.12-bookworm-slim
sandbox:
	docker run --rm -it \
		--env-file .env \
		-v "$(CURDIR)":/work \
		-v /dev/null:/work/.env:ro \
		-w /work \
		-e UV_PROJECT_ENVIRONMENT=/opt/venv \
		$(SANDBOX_IMAGE) \
		bash -c 'uv sync --locked && exec bash'

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov build dist
	rm -f .coverage .coverage.*
	find src tests -type d \( -name __pycache__ -o -name '*.egg-info' \) -prune -exec rm -rf {} +

# PIVOT runs go through pivot/run_plan.sh: one job at a time, in chunks of 10 tasks,
# at the concurrency pivot/concurrency_now.sh gives (6 from 23:00 to 08:00 ET, else 2).
# Dev: A1 and B on all 54 dev tasks; A0 and A2 on the 20-task pivot/dev_subset.txt.
PIVOT_CELLS_DEV = "gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_a1" "gpt-5.6-luna pivot_b" \
	"gpt-5.6-terra pivot_b" "gpt-5.6-luna pivot_a0 pivot/dev_subset.txt" \
	"gpt-5.6-terra pivot_a0 pivot/dev_subset.txt" "gpt-5.6-luna pivot_a2 pivot/dev_subset.txt" \
	"gpt-5.6-terra pivot_a2 pivot/dev_subset.txt"
PIVOT_CELLS_FINAL = "gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_a1" "gpt-5.6-luna pivot_b" \
	"gpt-5.6-terra pivot_b" "gpt-5.6-luna pivot_a0" "gpt-5.6-terra pivot_a0" \
	"gpt-5.6-luna pivot_a2" "gpt-5.6-terra pivot_a2"

pivot-dev:
	pivot/run_plan.sh dev $(TRIALS) $(PIVOT_CELLS_DEV)
	python3 pivot/analyze_pivot.py dev
	python3 pivot/estimate.py --final-tasks 20 --trials $(FINAL_TRIALS) --concurrency 2

# PIVOT held-out set (the 20-task pivot/final_subset.txt). Freeze first
# (git tag pivot-final-v1): run_arms.sh refuses the final set without a clean tag.
pivot-final:
	python3 pivot/run_final.py --trials $(FINAL_TRIALS) $(PIVOT_CELLS_FINAL)
	python3 pivot/analyze_pivot.py final
	python3 pivot/build_assets.py

# The whole live sequence in one command: dev, freeze (tag), held-out.
pivot-runs: pivot-dev
	git diff --quiet && git diff --cached --quiet || (echo "commit everything first" && exit 1)
	git tag pivot-final-v1
	$(MAKE) pivot-final
