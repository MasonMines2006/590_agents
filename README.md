# 590 agents

Standalone Python 3.12 CLI agents for COMP 590. Each implementation lives in its
own package under `src/agents590/`; all share one CLI and typed interface. This
project owns model configuration and agent logic. The sibling `evals/` project
owns Harbor tasks and adapters. Harbor is not a dependency of this package.

## Setup and usage

```sh
uv sync --locked
uv run agents590 --list
uv run agents590 krisj_echo -i "Hello from the CLI"
uv run python -m agents590 krisj_echo --instruction "The same shared entry point"
```

`-i` / `--instruction` passes one instruction. `--cwd` selects an existing working
directory, `--model` overrides the agent's model, and `--env-file` explicitly loads
configuration without overriding variables already exported in the shell.

Phase A run controls make repeated local use easier without changing the existing
invocation contract. `--session NAME` labels a run, while `--state-dir DIR` saves a
human-readable JSON record and makes `--resume RUN_ID` possible. Run records are
only written when one of those three flags is given, so a plain `-i` run (how Harbor
calls the CLI) leaves no files behind. `--jsonl` emits one machine-readable result
line, `--quiet` suppresses the response, and `--verbose` shows run metadata.

Agent-specific controls are passed through `RunContext`; `masons_special_agent`
honors all of them, other agents may ignore them. `--plan` makes the run read-only
(`write_file` is refused and the shell only runs read-only commands) and asks for a
plan. `--max-turns` caps model calls (default 30) and `--max-tool-calls` caps tool
calls. For example:

```sh
uv run agents590-chat --env-file .env --session coding --max-turns 20 \
  -i "Inspect the tests and explain the next fix"
# Follow-up: the coding agent receives the prior conversation automatically.
uv run agents590-chat --env-file .env --session coding -i "Now implement that fix and run the tests"
uv run agents590 masons_special_agent --state-dir .agents590 --resume RUN_ID
```

The `krisj_echo` agent returns the instruction without tools or API requests. The
`krisj_starter` agent is the migrated course scaffold: its model/tool loop intentionally
raises `NotImplementedError` until implemented. Its settings already support
per-run model overrides through `RunContext.model`.

For use outside this checkout:

```sh
uv tool install --editable /absolute/path/to/590_agents
agents590 krisj_echo -i "An instruction from another project"
```

Changes to implementation source are picked up by new invocations. Reinstall or
run `uv sync` after changing entry-point registrations in `pyproject.toml`.

## Add an agent

1. Create a package such as `src/agents590/my_agent/`.
2. Implement a no-argument class with `async run(instruction: str, context:
   RunContext) -> str`. Honor `context.cwd` when executing tools and use
   `context.model` for the explicit model override.
3. Register `my-agent = "agents590.my_agent:MyAgent"` under
   `[project.entry-points."agents590.agents"]`, then run `uv sync`.
4. Add pytest tests and run `make check` and `make test`.

`agents590 my-agent -i "..."` and `python -m agents590 <agent> -i "..."`
then use the same implementation. Entry points also allow separately installed
packages to register additional agents. Duplicate names produce an error.

## UNC Azure configuration

```sh
cp .env.example .env
# Fill in your UNC subscription key and an enabled deployment alias.
uv run agents590 krisj_starter --env-file .env --model openai/YOUR_DEPLOYMENT -i "..."
```

The coding loop remains a scaffold. To explicitly make one billable connectivity
request through the migrated smoke command, run `make smoke`.

| Setting | Azure alias (takes precedence) | Meaning |
| --- | --- | --- |
| `OPENAI_API_KEY` | `AZURE_OPENAI_API_KEY` | UNC subscription key |
| `OPENAI_MODEL` | `AZURE_OPENAI_DEPLOYMENT` | Default deployment alias |
| `OPENAI_ENDPOINT` | `AZURE_OPENAI_ENDPOINT` | HTTPS origin; defaults to `https://azureaiapi.cloud.unc.edu` |

The explicit `--model` wins over environment defaults. The provider removes an
optional `openai/` prefix, preserves the deployment alias, and sends standard OpenAI SDK requests to the UNC `/openai/v1/` gateway with bearer authentication.
Requests use `store=False` and `background=False`. Blank explicit settings fail;
public OpenAI endpoints are rejected. `OPENAI_BASE_URL` is ignored because the
client sets its base URL explicitly. Keep `.env` private; it is excluded from
Git and built wheels.

This configuration was migrated from `evals/src/coding_agent/provider.py`, whose
UNC routing was checked against LearnWithAI revision
`5c239db1b27abdb28c1969fbb1046ee0d700ea53`. Tests use mocked HTTP transports.

## Development

```sh
make check  # Ruff lint/format and Pyright static type checking
make test   # pytest, with no live model requests
```

VS Code recommends Python, Pylance, and Ruff. Pylance and the Pyright CLI share
the strict `[tool.pyright]` configuration in `pyproject.toml`; VS Code uses
`.venv/bin/python`. Python source is annotated and the distribution includes
`py.typed`. `make clean` removes generated caches and build output while keeping
the virtual environment and `.env`.

## Local isolation (`make sandbox`)

Harbor already runs agents inside Docker. Local runs (`agents590-chat` on your own
machine) do not, so run them with `make sandbox`: it opens a shell in a throwaway
container where only this repo is mounted, `.env` is passed as environment variables
but hidden as a file, and the container is deleted on exit. See the comments on the
target in the `Makefile`.

For longer sessions, open the repo in the VS Code dev container (`.devcontainer/`),
which applies the same isolation to the whole editor. See `docs/BOOTSTRAPPING.md`.

The container is the real security boundary. `masons_special_agent`'s shell
allowlist only checks a command's first word, and allowed programs such as
`python3`, `make`, `uv`, `pytest` and `git` can run arbitrary code (for example
`python3 -c "print(open('.env').read())"`), so no first-word allowlist can be safe
while they are allowed. What the agent does enforce: `read_file`/`write_file` stay
inside `--cwd` and refuse secret-looking names such as `.env`; shell commands do not
inherit `OPENAI_API_KEY`/`AZURE_OPENAI_API_KEY`; and `--plan` limits the shell to a
small read-only allowlist. Treat these as guard rails against accidents, not against
a determined model.

## Evaluate through Harbor

The sibling `evals/` repository supplies the generic installed-agent adapter:

```sh
cd ../agent_evals
make agent AGENT=krisj_echo
make agent AGENT=my-agent MODEL=openai/YOUR_DEPLOYMENT ENV_FILE=../590_agents/.env
```

The second command requires that agent to be registered and implemented and may
make billable model requests. The adapter uploads a source snapshot containing
the package metadata, README, and `src/`, installs its locked runtime dependencies in an isolated sandbox
virtual environment, and invokes `python -m agents590 <agent> -i <instruction>`.
Credentials are read from the explicit environment file on the host and passed
as process environment values; the file itself is not uploaded. New agents need
no new Harbor adapter.
