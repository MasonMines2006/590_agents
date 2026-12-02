"""The environment variables that shell commands run with.

Two jobs:
1. Remove the API keys (every provider's, see redaction.is_secret_name), so
   `python3 -c "import os; ..."` can't print them into the transcript.
2. For the PIVOT arms, cut the shell off from the agent's OWN Python environment.
   The agent runs inside a virtualenv; for arm B that venv contains `iapws`. If
   the venv's bin/ folder were on the shell's PATH, `python3` in the shell would
   be the venv's Python and could `import iapws`, quietly giving A0-A2 the tool.
"""

import os
import sys
from pathlib import Path

from agents590.masons_special_agent.redaction import is_secret_name

# Git opens an editor for commit messages and `rebase --continue`, and a pager
# for `log`/`diff`. Nobody can type into those here, so the command would hang
# until the timeout. These settings make git skip both. PYTHONDONTWRITEBYTECODE
# stops test runs from leaving untracked __pycache__/ folders in the repo.
NON_INTERACTIVE_ENV = {
    "GIT_EDITOR": "true",
    "GIT_PAGER": "cat",
    "PAGER": "cat",
    "PYTHONDONTWRITEBYTECODE": "1",
}

# Variables that point Python at extra packages. Dropped when isolating.
PYTHON_PATH_VARS = ("VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME", "UV_PROJECT_ENVIRONMENT")


def agent_venv_bin_dirs() -> set[str]:
    """The bin/ folders of the virtualenv this agent itself runs in (if any)."""
    dirs: set[str] = set()
    # sys.prefix differs from sys.base_prefix exactly when we are inside a venv.
    if sys.prefix != sys.base_prefix:
        dirs.add(str(Path(sys.prefix) / "bin"))
    virtual_env = os.environ.get("VIRTUAL_ENV")
    if virtual_env:
        dirs.add(str(Path(virtual_env) / "bin"))
    return dirs


def shell_environment(*, isolate_python: bool = False) -> dict[str, str]:
    """Our environment minus secrets, plus non-interactive settings.

    With isolate_python=True (the PIVOT arms), also drop the agent's venv from
    PATH and every variable that adds Python packages, and turn off the user
    site-packages folder, so the shell sees only the system Python.
    """
    inherited = {key: value for key, value in os.environ.items() if not is_secret_name(key)}
    if not isolate_python:
        return {**inherited, **NON_INTERACTIVE_ENV}

    venv_dirs = agent_venv_bin_dirs()
    path_entries = inherited.get("PATH", "").split(os.pathsep)
    kept_path = os.pathsep.join(entry for entry in path_entries if entry not in venv_dirs)
    isolated = {key: value for key, value in inherited.items() if key not in PYTHON_PATH_VARS}
    return {**isolated, **NON_INTERACTIVE_ENV, "PATH": kept_path, "PYTHONNOUSERSITE": "1"}
