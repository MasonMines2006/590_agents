"""Simulated runs of pivot/run_final.py: no Docker, no API, no real sleeping."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "pivot" / "run_final.py"
spec = importlib.util.spec_from_file_location("run_final", SCRIPT)
assert spec is not None and spec.loader is not None
rf = importlib.util.module_from_spec(spec)
sys.modules["run_final"] = rf
spec.loader.exec_module(rf)

TPM = "ApiRateLimitError Error code: 429 - exceeded token rate limit"


class World:
    """A fake API: `script(job number, concurrency)` gives each job's error texts."""

    def __init__(self, cells: list[str], tasks: int, script: object) -> None:
        self.done = {cell: [0] * tasks for cell in cells}
        self.script = script
        self.jobs: list[tuple[str, int, int]] = []
        self.sleeps: list[float] = []
        self.now = 0.0

    def plan(self, cell: str, want: int) -> list[str]:
        return [str(i) for i, n in enumerate(self.done[cell]) if n < want]

    def job(self, cell: str, tasks: list[str], concurrency: int) -> list[str]:
        self.jobs.append((cell, len(tasks), concurrency))
        self.now += 300
        errors = self.script(len(self.jobs), concurrency)  # type: ignore[operator]
        if not errors:
            for task in tasks:
                self.done[cell][int(task)] += 1
        return errors

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds / 60)
        self.now += seconds

    def run(self, trials: int = 3) -> None:
        runner = rf.Runner(self.plan, self.job, lambda: None, self.sleep, lambda: self.now)
        runner.run(list(self.done), trials)


def levels(world: World) -> list[int]:
    return list(dict.fromkeys(level for _, _, level in world.jobs))


def test_rounds_are_balanced_and_use_one_concurrency_each() -> None:
    world = World(["m a", "m b"], 12, lambda _n, _c: [])

    world.run()

    assert all(n == 3 for cell in world.done.values() for n in cell)
    assert levels(world) == [2, 6]
    assert all(size <= level for _, size, level in world.jobs)


def test_a_429_cools_down_longer_each_time_then_tops_up() -> None:
    world = World(["m a"], 6, lambda n, _c: [TPM] if 1 <= n <= 5 else [])

    world.run()

    assert world.sleeps == [2, 4, 8, 15, 15]
    assert world.done["m a"] == [3] * 6


def test_persistent_429s_step_down_only_at_the_next_round() -> None:
    hits = {6: 0}

    def script(_n: int, concurrency: int) -> list[str]:
        if concurrency == 6 and hits[6] < 2:
            hits[6] += 1
            return [TPM]
        return []

    world = World(["m a"], 12, script)
    world.run()

    assert levels(world) == [2, 6, 4]


@pytest.mark.parametrize(
    "error", ["Error code: 429 - insufficient_quota", "Error code: 401 - denied", "Error code: 403"]
)
def test_quota_and_auth_errors_stop_everything(error: str) -> None:
    world = World(["m a"], 6, lambda _n, _c: [error])

    with pytest.raises(rf.Stop):
        world.run()

    assert len(world.jobs) == 1


def test_an_hour_without_a_graded_trial_stops_the_run() -> None:
    world = World(["m a"], 6, lambda _n, _c: [TPM])

    with pytest.raises(rf.Stop, match="hour"):
        world.run()

    assert 3600 < world.now < 3600 * 2


def test_a_content_rejection_is_neither_a_rate_limit_nor_fatal() -> None:
    assert rf.outcome(["Error code: 400 - invalid_prompt"]) == "ok"
    assert rf.outcome([TPM]) == "rate_limit"
