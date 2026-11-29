.PHONY: setup check test smoke sandbox clean pivot-dev pivot-final pivot-runs

# ---- PIVOT (COMP 590H final project) -------------------------------------
# Live runs cost model quota. Jobs run one at a time (pivot/run_queue.sh).
# Override per run, e.g.: make pivot-dev TRIALS=3 CONCURRENCY=6
TRIALS ?= 3
FINAL_TRIALS ?= 5
CONCURRENCY ?= 2
PIVOT_ARMS = pivot_a1 pivot_b pivot_a0 pivot_a2
# The final run uses a fixed, stratified 20-task subset (pivot/select_final_subset.py),
# about 800 runs at 5 trials, chosen before any final result existed.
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

# PIVOT dev set: one job at a time, CONCURRENCY trials in total (2 since Nov 29,
# because the laptop was overloaded). A1 and B use all 54 dev tasks; A0 and A2 use
# the stratified 20-task pivot/dev_subset.txt. Then the metrics and a final estimate.
pivot-dev:
	CONCURRENCY=$(CONCURRENCY) TRIALS=$(TRIALS) pivot/run_queue.sh dev \
		"gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_a1" "gpt-5.6-luna pivot_b" "gpt-5.6-terra pivot_b" \
		"gpt-5.6-luna pivot_a0 pivot/dev_subset.txt" "gpt-5.6-terra pivot_a0 pivot/dev_subset.txt" \
		"gpt-5.6-luna pivot_a2 pivot/dev_subset.txt" "gpt-5.6-terra pivot_a2 pivot/dev_subset.txt"
	python3 pivot/analyze_pivot.py dev
	python3 pivot/estimate.py --final-tasks 20 --trials $(FINAL_TRIALS) --concurrency $(CONCURRENCY)

# PIVOT held-out set (the 20-task pivot/final_subset.txt), one job at a time. Freeze
# first (git tag pivot-final-v1): run_arms.sh refuses the final set without a clean tag.
pivot-final:
	CONCURRENCY=$(CONCURRENCY) TRIALS=$(FINAL_TRIALS) pivot/run_queue.sh final \
		"gpt-5.6-luna pivot_a1" "gpt-5.6-terra pivot_a1" "gpt-5.6-luna pivot_b" "gpt-5.6-terra pivot_b" \
		"gpt-5.6-luna pivot_a0" "gpt-5.6-terra pivot_a0" "gpt-5.6-luna pivot_a2" "gpt-5.6-terra pivot_a2"
	python3 pivot/analyze_pivot.py final
	python3 pivot/build_assets.py

# The whole live sequence in one command: dev, freeze (tag), held-out.
pivot-runs: pivot-dev
	git diff --quiet && git diff --cached --quiet || (echo "commit everything first" && exit 1)
	git tag pivot-final-v1
	$(MAKE) pivot-final
