# Bootstrapping: using the agent to work on the agent

"Bootstrapping" means pointing `masons_special_agent` at this repository and
letting it read, plan and (eventually) change its own code. The risk is that the
agent runs shell commands with your permissions. Its built-in allowlist is a guard
rail, not a wall (see "Local isolation" in the README), so we run it inside a
container where the only thing it can touch is this repo.

There are two ways to get that container. Both use the same idea as `make sandbox`.

| | Dev container (`.devcontainer/`) | `make sandbox` |
| --- | --- | --- |
| What you get | VS Code itself running inside the container: editor, terminal, Pylance, Ruff, tests | A bash shell in a throwaway container |
| Lifetime | Kept until you rebuild it | Deleted when you exit |
| Best for | Day-to-day work on the agent | A quick one-off agent run |

**Recommendation:** use the dev container. Everything you do in VS Code (terminal,
test explorer, the agent) then happens inside the box.

## Open the dev container

One-time setup:

1. Install the VS Code extension **Dev Containers** (`ms-vscode-remote.remote-containers`).
2. Make sure Docker Desktop is running.
3. Make sure `.env` exists and is filled in (`cp .env.example .env`, then add your
   UNC key and deployment). If it's missing, the container still starts with an
   empty one, but model calls will fail.

Then: open the repo folder in VS Code, press `Cmd+Shift+P`, choose
**Dev Containers: Reopen in Container**. The first build takes a minute or two;
after that `uv sync --locked` runs automatically. When the bottom-left corner says
`Dev Container: 590_agents`, you are inside.

What the config does, and why (details are in comments in the files):

- **`Dockerfile`**: the `ghcr.io/astral-sh/uv` Python 3.12 image (same family as
  `make sandbox`) plus `git`, `make`, `ripgrep`, and `nodejs`. Node is there because
  `pyright` (in `make check`) is a Node program; without it `make check` crashed.
- **`.env` via `--env-file`**: your key becomes an environment variable at run time.
  It is never copied into the image, because anything in an image layer stays there
  for good.
- **`/dev/null` mounted over `/work/.env`**: the variables are still set, but the
  file looks empty inside the container, so an agent that runs `cat .env` gets
  nothing.
- **A Docker volume over `/work/.venv`**: your Mac's `.venv` holds macOS binaries
  that can't run on Linux. The volume gives the container its own `.venv` at the
  same path, so `pyproject.toml` and `.vscode/settings.json` work unchanged.
  Side effect: an empty `.venv/` folder may appear on your Mac. Running `uv sync` on
  the Mac fills it again.

## Run the agent on itself

In the dev container terminal, start in **plan mode**. It's read-only: `write_file`
is refused, and the shell only allows `cat, diff, git (status/log/diff/show), grep,
head, ls, pwd, tail, wc`.

```sh
uv run agents590 masons_special_agent --cwd /work --plan --max-turns 12 --verbose \
  -i "Explain how load_skill in src/agents590/masons_special_agent/skills.py works. Cite line numbers. Do not change any files."
```

The dev container already sets the env vars, so you don't need `--env-file`.
(Outside the container, add `--env-file .env`.)

When you want it to actually edit code, do it on a branch so `git diff` shows
exactly what it changed and `git checkout .` undoes it:

```sh
git switch -c agent/try-something
uv run agents590-chat --session self --max-turns 20 \
  -i "Add a docstring to <function>, then run make check and make test"
git diff                      # review every change yourself
make check && make test       # don't trust "tests pass" until you've seen it
```

## What was verified (2026-11-08, overnight)

Verified with plain `docker build` / `docker run` and the same mounts as
`devcontainer.json`. The `devcontainer` CLI and VS Code's "Reopen in Container"
button were **not** tested.

```sh
docker build -t agents590-devcontainer -f .devcontainer/Dockerfile .devcontainer
docker run --rm --env-file "$PWD/.env" \
  --mount "type=bind,source=$PWD,target=/work" \
  --mount "type=volume,source=agents590-venv-verify,target=/work/.venv" \
  --mount "type=bind,source=/dev/null,target=/work/.env,readonly" \
  -w /work agents590-devcontainer \
  bash -c 'uv sync --locked && make check && make test'
```

- `make check`: ruff passed, format check passed (38 files), pyright `0 errors`.
  The first try failed (`nodeenv failed`) until `nodejs` was added to the image.
- `make test`: `132 passed` before the fix below, and `135 passed` after it.
- `wc -c < .env` inside the container printed `0`, so the file really is hidden.

### Demo: the agent ran on its own repo, and that turned up a bug

**Run 1** (`--plan --max-turns 8`, same question as above). The agent read
`skills.py` and `agent.py`, then tried
`grep -n -E 'load_skill|skills_prompt|...' agent.py`. Plan mode refused it with
`could not parse the command: No closing quotation`. The agent burned the rest of
its 8 turns retrying smaller greps and stopped with
"Could not finish the task in 8 model calls."

Cause: `plan_mode_refusal` in `policy.py` split the command on every `|` *before*
handling quotes, so the `|` inside the quoted regex cut the string in half.
The fix (commit `fix: allow quoted pipes in --plan shell commands`) tokenizes with
`shlex(..., punctuation_chars=True)`, so only an unquoted `|`/`||` splits the
pipeline. Three new test cases cover it. `ls || touch x` and
`grep 'a|b' f | tee out` are still refused.

**Run 2** (after the fix, `--max-turns 12`) finished in 5 model calls (~16k input
tokens) and gave a correct 5-bullet summary. Spot-checking its citations:
`agent.py` lines (218–234 tool schema, 382–386 dispatch, 408–410 system prompt)
were right. Its `skills.py` line numbers were off by 1–3 lines. It also tried
`sed -n` once, which plan mode correctly refused.

This is the bootstrapping loop working as intended: run the agent on itself,
watch where it gets stuck, then fix the agent.

## Known gaps

- **Git inside a worktree container:** if you open a `git worktree` folder (like
  `590_agents-devcontainer`) in the container, `git` doesn't work there. The
  worktree's `.git` file points at a path on your Mac that isn't mounted. Opening
  the main `590_agents` checkout works normally.
- **Not tested in VS Code itself:** extension install and the `${devcontainerId}`
  volume name were not exercised, since the `devcontainer` CLI wasn't installed.
- **Runs as root** inside the container. That's fine on Docker Desktop for Mac
  (files you create still belong to you on the Mac), but on Linux hosts, files
  can end up owned by root.
- **Network is open** in the container, which the agent needs to reach the model
  API. The container protects your *files*, not the network.
- **Plan-mode allowlist has no `sed`/`rg`/`find`.** The agent tried `sed -n` to
  read a line range. Adding `rg` would be easy. `sed` and `find` are harder,
  because `sed -i` and `find -delete` can write.
- **Changes under `/work` are real changes to your repo.** The container
  doesn't undo them, so work on a branch.
