"""pivot/run_roster.py and pivot/models.toml: planning only, no live calls, no Docker."""

import importlib.util
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_roster", ROOT / "pivot" / "run_roster.py")
assert spec is not None and spec.loader is not None
rr = importlib.util.module_from_spec(spec)
sys.modules["run_roster"] = rr
spec.loader.exec_module(rr)


def model(name: str, provider: str = "openrouter", **kw: object) -> "rr.Model":
    defaults: dict[str, object] = {
        "spec": name, "provider": provider, "family": "f", "line": "l", "generation": "1",
        "free": name.endswith(":free"), "context": 100000, "price_in": 1.0, "price_out": 2.0,
        "tiers": ("smoke", "all"),
    }  # fmt: skip
    return rr.Model(**{**defaults, **kw})


def write_models(tmp_path: Path) -> Path:
    path = tmp_path / "models.toml"
    path.write_text(
        '[[unc]]\nspec = "gpt-4o-mini"\nfamily = "openai"\ntiers = ["smoke"]\n'
        '[[model]]\nspec = "openrouter/qwen/qwen3-32b"\nfamily = "qwen"\n'
        'price_in = 0.08\nprice_out = 0.28\ntiers = ["smoke", "all"]\n'
        '[[model]]\nspec = "openrouter/google/gemma-4-31b-it:free"\nfamily = "google"\n'
        'tiers = ["all"]\n'
    )
    return path


def test_cost_matches_the_documented_held_out_matrix() -> None:
    # MULTI_MODEL.md: 1.164M input and 0.160M output tokens for 240 runs.
    priced = model("x", price_in=1.0, price_out=0.0)
    assert rr.run_cost(priced, 20, 3) == pytest.approx(1.164)
    assert rr.run_cost(model("x", price_in=0.0, price_out=1.0), 20, 3) == pytest.approx(0.16038)
    assert rr.stage_cost(priced, "dev") == pytest.approx(1.164 / 3)


def test_only_unc_and_free_models_are_unbilled() -> None:
    assert not model("gpt-4o", provider="unc").costs_money
    assert not model("openrouter/x/y:free").costs_money
    assert model("openrouter/x/y").costs_money


def test_key_variable_by_provider() -> None:
    assert rr.key_variable("gpt-4o", "unc") == "OPENAI_API_KEY"
    assert rr.key_variable("openrouter/a/b", "openrouter") == "OPENROUTER_API_KEY"
    assert rr.key_variable("anthropic/c", "anthropic") == "ANTHROPIC_API_KEY"
    assert rr.key_variable("ollama/x", "ollama") is None


def test_unknown_tier_is_an_error_naming_the_tiers(tmp_path: Path) -> None:
    models = rr.load_models(write_models(tmp_path))
    with pytest.raises(ValueError, match="all"):
        rr.models_in_tier(models, "nope")
    assert [m.spec for m in rr.models_in_tier(models, "smoke")] == [
        "gpt-4o-mini",
        "openrouter/qwen/qwen3-32b",
    ]


def test_done_models_are_skipped_in_the_dev_stage_only() -> None:
    models = [model("a"), model("b")]
    plan = rr.make_plan(models, "dev", lambda s: s == "a")
    assert [bool(e.skip_reason) for e in plan] == [True, False]
    assert rr.paid_total(plan, "dev") == pytest.approx(rr.stage_cost(models[1], "dev"))
    assert not any(e.skip_reason for e in rr.make_plan(models, "final", lambda s: True))


def test_missing_keys_name_the_variable_not_a_value() -> None:
    plan = rr.make_plan([model("openrouter/a/b"), model("gpt-4o", "unc")], "dev", lambda s: False)
    assert rr.missing_keys(plan, {"OPENAI_API_KEY": "k"}) == {
        "OPENROUTER_API_KEY": ["openrouter/a/b"]
    }
    assert rr.missing_keys(plan, {"OPENAI_API_KEY": "k", "OPENROUTER_API_KEY": "k"}) == {}


def test_dev_command_uses_the_existing_matrix_runner() -> None:
    command, env = rr.dev_command(model("openrouter/qwen/qwen3-32b"))
    assert command[-6:] == ["dev", "openrouter/qwen/qwen3-32b", *rr.ARMS]
    assert command[1].endswith("pivot/run_matrix.sh")
    assert env["TRIALS"] == "1"
    assert len(env["TASKS"].split()) == 20


def test_final_command_has_a_cell_per_model_and_arm() -> None:
    command, env = rr.final_command([model("a/b"), model("c/d")], "pivot-multi-v1")
    assert command[-8:] == [f"{m} {arm}" for m in ("a/b", "c/d") for arm in rr.ARMS]
    assert env["FREEZE_TAG"] == "pivot-multi-v1"


def test_dry_run_runs_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[list[str]] = []
    code = rr.main(
        ["smoke", "--dry-run"],
        is_done=lambda s: False,
        execute=lambda c, e: calls.append(c) or 0,
        models_file=write_models(tmp_path),
    )
    assert code == 0 and calls == []
    assert "Estimated paid total" in capsys.readouterr().out


def write_env(tmp_path: Path, text: str) -> list[str]:
    env = tmp_path / ".env"
    env.write_text(text)
    return ["--env-file", str(env)]


def test_paid_run_needs_a_yes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    args = ["smoke", *write_env(tmp_path, "OPENAI_API_KEY=a\nOPENROUTER_API_KEY=b\n")]
    calls: list[list[str]] = []

    def execute(command: list[str], env: dict[str, str]) -> int:
        calls.append(command)
        return 0

    models_file = write_models(tmp_path)
    kw = {"is_done": lambda s: False, "execute": execute, "models_file": models_file}
    assert rr.main(args, confirm=lambda p: False, **kw) == 1 and calls == []  # type: ignore[arg-type]
    assert rr.main(args, confirm=lambda p: True, **kw) == 0  # type: ignore[arg-type]
    assert len(calls) == 2


def test_unpaid_models_start_without_asking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    path = tmp_path / "m.toml"
    path.write_text('[[unc]]\nspec = "gpt-4o"\nfamily = "openai"\ntiers = ["smoke"]\n')
    calls: list[list[str]] = []

    def refuse(prompt: str) -> bool:
        raise AssertionError("asked for confirmation on a free model")

    code = rr.main(
        ["smoke", *write_env(tmp_path, "OPENAI_API_KEY=a\n")],
        is_done=lambda s: False,
        confirm=refuse,
        execute=lambda c, e: calls.append(c) or 0,
        models_file=path,
    )
    assert code == 0 and len(calls) == 1


def test_missing_key_stops_before_any_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    calls: list[list[str]] = []
    code = rr.main(
        ["smoke", "--yes", *write_env(tmp_path, "OPENAI_API_KEY=a\n")],
        is_done=lambda s: False,
        execute=lambda c, e: calls.append(c) or 0,
        models_file=write_models(tmp_path),
    )
    assert code == 2 and calls == []


def test_a_rate_limited_model_does_not_stop_the_others() -> None:
    plan = rr.make_plan([model("a"), model("b")], "dev", lambda s: False)
    seen: list[str] = []

    def execute(command: list[str], env: dict[str, str]) -> int:
        seen.append(command[-5])
        return rr.EXIT_RATE_LIMITED if command[-5] == "a" else 0

    results = rr.run_roster(plan, "dev", "", execute)
    assert seen == ["a", "b"] and results == {"a": 3, "b": 0}


def test_real_models_file_is_consistent() -> None:
    data = tomllib.loads((ROOT / "pivot" / "models.toml").read_text())
    models = rr.load_models()
    specs = [m.spec for m in models]
    assert len(specs) == len(set(specs))
    assert {"smoke", "paper", "all"} <= set(rr.tier_names(models))
    excluded = {row["spec"] for row in data["excluded"]}
    assert not excluded & set(specs)
    for row, m in zip(data["unc"] + data["model"], models, strict=True):
        # Stored cost fields must agree with the prices (regenerate if they drift).
        assert row["dev_cost"] == pytest.approx(rr.stage_cost(m, "dev"), abs=0.006)
        assert row["matrix_cost"] == pytest.approx(rr.stage_cost(m, "final"), abs=0.006)
        assert m.context >= 16000
    smoke = rr.models_in_tier(models, "smoke")
    assert len({m.family for m in smoke}) >= 10
