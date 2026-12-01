"""Tests for pivot/analyze_pivot.py: the statistics and the error codes."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "pivot" / "analyze_pivot.py"


def load_script() -> ModuleType:
    """pivot/ is not a package, so import the script file directly."""
    spec = importlib.util.spec_from_file_location("analyze_pivot", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["analyze_pivot"] = module  # dataclasses need the module registered
    spec.loader.exec_module(module)
    return module


ap = load_script()


@pytest.mark.parametrize(
    ("successes", "n", "low", "high"),
    [
        (0, 10, 0.0, 0.2775),
        (5, 10, 0.2366, 0.7634),
        (10, 10, 0.7225, 1.0),
        (95, 100, 0.8883, 0.9785),
    ],
)
def test_wilson_interval_matches_published_values(
    successes: int, n: int, low: float, high: float
) -> None:
    got_low, got_high = ap.wilson_interval(successes, n)

    assert got_low == pytest.approx(low, abs=1e-3)
    assert got_high == pytest.approx(high, abs=1e-3)


def make_task(answer: float = 209.6, parent_key: float | None = 150.0) -> object:
    return ap.Task(
        name="pivot-dev-x",
        variant_id="X-s22-v0",
        template="superheat",
        parent_qid="X",
        answer=answer,
        unit="degF",
        rel_tol=0.01,
        abs_floor=1.0,
        parent_key=parent_key,
    )


def make_trial(reward: float, value: object, unit: str = "degF", **extra: object) -> object:
    return ap.Trial(
        job="j", model="m", arm="A1", task="pivot-dev-x", template="superheat",
        reward=reward, submitted_value=value, submitted_unit=unit, **extra,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("trial", "code"),
    [
        (make_trial(1.0, 209.6), ""),
        (make_trial(0.0, None), "no_answer"),
        (make_trial(0.0, None, flagged=True), "flagged_wrongly"),
        (make_trial(0.0, 116.4, unit="degC"), "wrong_unit"),
        (make_trial(0.0, 250.0), "wrong_value"),
        (make_trial(0.0, None, exception="AgentTimeoutError"), "timeout_or_crash"),
    ],
)
def test_each_wrong_trial_gets_one_error_code(trial: object, code: str) -> None:
    ap.classify(trial, make_task())

    assert trial.error_code == code  # type: ignore[attr-defined]


def test_answering_with_the_parents_key_is_a_stale_key() -> None:
    trial = make_trial(0.0, 150.4)

    ap.classify(trial, make_task(parent_key=150.0))

    assert trial.stale_key  # type: ignore[attr-defined]


def test_no_stale_key_when_the_parent_key_is_also_correct() -> None:
    trial = make_trial(1.0, 209.6)

    ap.classify(trial, make_task(parent_key=209.0))

    assert not trial.stale_key  # type: ignore[attr-defined]


def test_pass_hat_k_needs_every_trial_of_a_task_right() -> None:
    trials = [make_trial(1.0, 1), make_trial(1.0, 1), make_trial(0.0, 1)]

    cell = ap.cell_summary(trials)

    assert cell["accuracy"] == pytest.approx(2 / 3)
    assert cell["pass_hat_k"] == 0.0
    assert cell["pass_at_k"] == 1.0
    assert cell["k"] == 3


def test_lost_and_gained_uses_the_per_task_majority() -> None:
    def trial(arm: str, task: str, reward: float) -> object:
        return ap.Trial(job="j", model="m", arm=arm, task=task, template="t", reward=reward)

    trials = [
        *[trial("A1", "t1", 0.0) for _ in range(3)],
        *[trial("B", "t1", 1.0) for _ in range(3)],
        *[trial("A1", "t2", 1.0) for _ in range(3)],
        trial("B", "t2", 1.0),
        trial("B", "t2", 0.0),
        trial("B", "t2", 0.0),
    ]

    row = ap.lost_and_gained(trials, "m")[0]

    assert (row["from"], row["to"]) == ("A1", "B")
    assert row["gained"] == ["t1"]
    assert row["lost"] == ["t2"]


@pytest.mark.parametrize(
    ("submitted", "asked"),
    [
        ("ft", "feet (level) or psid (D/P)"),
        ("psia", "psi (gauge or absolute, as the question asks)"),
        ("%", "percent"),
        ("degF, superheated steam", "degF + phase"),
        ("°F", "degF"),
    ],
)
def test_same_unit_in_other_spellings_is_not_a_wrong_unit(submitted: str, asked: str) -> None:
    assert ap.unit_words(submitted) & ap.unit_words(asked)


def test_infra_trials_are_reported_but_left_out_of_accuracy() -> None:
    infra = make_trial(0.0, None, exception="NetworkConnectionError", error_code="infra")
    trials = [make_trial(1.0, 209.6), make_trial(0.0, 250.0), infra]

    cell = ap.cell_summary(trials)

    assert cell["n"] == 2
    assert cell["accuracy"] == pytest.approx(0.5)
    assert cell["infra_errors"] == 1


def test_kill_stalled_parses_ps_elapsed_time() -> None:
    spec = importlib.util.spec_from_file_location("kill_stalled", SCRIPT.parent / "kill_stalled.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.elapsed_seconds("05:03") == 303
    assert module.elapsed_seconds("1:00:00") == 3600
    assert module.elapsed_seconds("2-03:04:05") == 2 * 86400 + 3 * 3600 + 4 * 60 + 5


def test_concurrency_is_twelve_before_the_throttle_then_the_jobs_own_setting() -> None:
    # Before Nov 29 16:10 UTC two 6-trial streams ran at once; after it, one job at a time.
    assert ap.concurrency_at("2026-11-29T03:02:37Z", job_concurrency=6) == 12
    assert ap.concurrency_at("2026-11-29T17:00:00Z", job_concurrency=2) == 2
    assert ap.concurrency_at("2026-11-30T04:00:00Z", job_concurrency=6) == 6


def test_agent_time_is_reported_per_concurrency_setting() -> None:
    fast = make_trial(1.0, 209.6, agent_seconds=10.0, concurrency=2)
    slow = make_trial(1.0, 209.6, agent_seconds=30.0, concurrency=12)

    cell = ap.cell_summary([fast, slow])

    assert cell["agent_seconds_by_concurrency"] == {"2": 10.0, "12": 30.0}


@pytest.mark.parametrize(
    ("exception", "fields", "code"),
    [
        # Never reached the agent: image build, uv/apt install, DNS during setup.
        ("EnvironmentStartTimeoutError", {"agent_started": False}, "infra"),
        ("NonZeroAgentExitCodeError", {"agent_started": False}, "infra"),
        ("CancelledError", {}, "infra"),
        # Same exception, two causes: only the one during machine sleep is infrastructure.
        ("NetworkConnectionError", {"message": "openai.APITimeoutError", "slept": 98.0}, "infra"),
        ("NetworkConnectionError", {"message": "openai.APITimeoutError"}, "timeout_or_crash"),
        ("NonZeroAgentExitCodeError", {"message": "openai.APIConnectionError"}, "infra"),
        # The API rejected our request: ours, even though the model returned nothing.
        ("NonZeroAgentExitCodeError", {"message": "code: invalid_prompt"}, "timeout_or_crash"),
        ("AgentTimeoutError", {}, "timeout_or_crash"),
        ("AgentTimeoutError", {"slept": 310.0}, "infra"),
        ("RuntimeError", {}, "timeout_or_crash"),
        # Post-freeze amendment: a 429 says nothing about the agent.
        ("ApiRateLimitError", {"message": "Error code: 429"}, "infra"),
    ],
)
def test_only_evidence_of_infrastructure_excludes_a_trial(
    exception: str, fields: dict[str, object], code: str
) -> None:
    trial = make_trial(0.0, None, exception=exception, **fields)

    ap.classify(trial, make_task())

    assert trial.error_code == code  # type: ignore[attr-defined]


def test_a_retry_never_replaces_a_failure() -> None:
    def trial(started: str, reward: float, code: str = "") -> object:
        return ap.Trial(
            job="j", model="m", arm="A1", task="t", template="x", reward=reward,
            started_at=started, error_code=code, trial_id=started,
        )  # fmt: skip

    failed, infra = trial("1", 0.0, "timeout_or_crash"), trial("0", 0.0, "infra")
    trials = [trial("4", 1.0), trial("2", 1.0), failed, trial("3", 1.0), infra, failed]

    kept, surplus = ap.first_scored(trials, 3)

    assert [t.started_at for t in kept if t.error_code != "infra"] == ["1", "2", "3"]
    assert infra in kept
    assert surplus == 1


def test_sleep_overlap_counts_only_the_shared_seconds() -> None:
    sleep = [("2026-11-30T10:00:00+00:00", "2026-11-30T10:10:00+00:00")]
    block = {"started_at": "2026-11-30T10:09:00Z", "finished_at": "2026-11-30T10:20:00Z"}

    assert ap.slept_during(block, sleep) == 60.0


def test_paired_results_use_only_tasks_every_arm_ran() -> None:
    def trial(arm: str, task: str, reward: float) -> object:
        return ap.Trial(job="j", model="m", arm=arm, task=task, template="t", reward=reward)

    trials = [trial("A1", "t1", 0.0), trial("B", "t1", 1.0), trial("B", "only_b", 1.0)]

    paired = ap.paired(trials, "m", ["A1", "B"])

    assert paired["tasks"] == 1
    assert paired["cells"]["A1"]["n"] == paired["cells"]["B"]["n"] == 1
    assert paired["gain_a1_to_b"] == 1.0


def test_final_results_stay_unread_until_every_trial_is_graded() -> None:
    graded = [make_trial(1.0, 209.6)] * 479

    assert ap.blocks_scoring("final", graded)
    assert not ap.blocks_scoring("final", [*graded, make_trial(1.0, 209.6)])
    assert not ap.blocks_scoring("dev", graded)
