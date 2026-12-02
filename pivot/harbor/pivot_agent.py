"""Harbor adapter for the PIVOT arms: the course adapter, plus one install rule.

The course's `eval_adapters.local:LocalCliAgent` (in ../agent_evals) installs this
repo into each task container with `uv sync --no-dev`. This subclass changes one
thing: only arm B (`pivot_b`) gets the `pipe` extra (iapws + pint). For A0-A2 the
steam library is never installed in the container, so no shell trick can import it.
That is the main defence for the leak check; the per-run leak check in
pivot.py then *verifies* it and records the result.

It lives here, not in agent_evals, because that repo asks to keep its adapter
generic. Harbor finds it through PYTHONPATH (see `make pivot-dev` in the Makefile):
    PYTHONPATH=pivot/harbor harbor run --agent-import-path pivot_agent:PivotAgent ...
"""

import shlex
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from eval_adapters.local import (  # pyright: ignore[reportMissingImports]
    _INSTALL_DIR,
    _SOURCE_DIR,
    _UV_VERSION,
    _VENV_DIR,
    LocalCliAgent,
    stage_package,
)
from harbor.environments.base import BaseEnvironment  # pyright: ignore[reportMissingImports]

# Agents whose container needs the steam library.
# The "close the gap" arms (pivot/CLOSE_THE_GAP_PLAN.md) are all B-based.
AGENTS_WITH_STEAM_TOOL = {"pivot_b", "pivot_bv2", "pivot_b3p", "pivot_b3t", "pivot_b3v"}
# Dec 2 follow-up arm Bp: pyXSteam goes into the SYSTEM python3, the one the shell uses
# (shell_env.py hides the agent's own venv from the shell). Pinned; no dependencies.
AGENTS_WITH_STEAM_LIBRARY = {"pivot_bp"}
STEAM_LIBRARY_PIN = "pyXSteam==0.4.10"
# Agents whose container gets the printed tables. In dev, 4 of 312 A1 runs found them on
# disk (they used to ship in every container), which gave A1 the help only A2 should have.
AGENTS_WITH_TABLES = {"pivot_a2"}
TABLES = "src/agents590/masons_special_agent/steam_tables"


def remove_other_arms_help(stage: Path, agent: str) -> None:
    """Delete the printed tables from the staged source unless this arm is meant to have them."""
    if agent not in AGENTS_WITH_TABLES:
        shutil.rmtree(stage / TABLES)


class PivotAgent(LocalCliAgent):  # type: ignore[misc]
    """LocalCliAgent, but `uv sync --extra pipe` only for arm B."""

    @staticmethod
    def name() -> str:
        return "pivot-agent"

    def sync_command(self) -> str:
        extra = " --extra pipe" if self.options.agent in AGENTS_WITH_STEAM_TOOL else ""
        return (
            "set -eu; "
            "if ! command -v uv >/dev/null 2>&1; then "
            f"curl -LsSf https://astral.sh/uv/{_UV_VERSION}/install.sh | "
            f"env UV_INSTALL_DIR={_INSTALL_DIR}/bin UV_NO_MODIFY_PATH=1 sh; fi; "
            f"export PATH={_INSTALL_DIR}/bin:$PATH; "
            f"UV_PROJECT_ENVIRONMENT={_VENV_DIR} "
            f"uv sync --locked --no-dev{extra} --python 3.12 --project {_SOURCE_DIR}"
        )

    async def install(self, environment: BaseEnvironment) -> None:
        # Same steps as LocalCliAgent.install, with sync_command() for the last one.
        with TemporaryDirectory(prefix="harbor-pivot-agent-") as directory:
            stage = Path(directory)
            stage_package(self.options.package_path, stage)
            remove_other_arms_help(stage, self.options.agent)
            await environment.upload_dir(stage, _SOURCE_DIR)

        await self.ensure_system_dependencies(environment, ("curl",))
        user = shlex.quote(str(environment.default_user or "root"))
        await self.exec_as_root(
            environment,
            command=f"mkdir -p {_INSTALL_DIR} && chown -R {user} {_INSTALL_DIR}",
        )
        await self.exec_as_agent(environment, command=self.sync_command(), timeout_sec=300)
        if self.options.agent in AGENTS_WITH_STEAM_LIBRARY:
            await self.exec_as_root(
                environment,
                command=f"python3 -m pip install --no-cache-dir --quiet {STEAM_LIBRARY_PIN}",
            )
