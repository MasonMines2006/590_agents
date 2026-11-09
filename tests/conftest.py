"""Shared pytest setup for every test file."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Point HOME at an empty folder for every test.

    The agent reads user-level skills from ~/.agents/skills. Without this, the
    tests would see whatever skills the developer has installed, so results
    (and prompt sizes) would change from one machine to another.
    """
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    return home
