"""Error-cause labeling: code rules and the Jev policy, with the API faked (no key, no network)."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

PIVOT = Path(__file__).resolve().parents[1] / "pivot"


def load(name: str) -> ModuleType:
    """pivot/ is not a package, so import the script file directly."""
    sys.path.insert(0, str(PIVOT))
    spec = importlib.util.spec_from_file_location(name, PIVOT / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


jev = load("jev")
ap = load("analyze_pivot")


@pytest.fixture(scope="module")
def ec() -> ModuleType:
    try:
        return load("jev_error_causes")
    except (FileNotFoundError, OSError, KeyError) as error:  # needs the sibling task exports
        pytest.skip(f"task exports not available here: {error}")


QUESTION = (
    "Answer this question from the NRC Generic Fundamentals Examination (thermodynamics).\n\n"
    "What is the condensate subcooling?\n\n"
    "There are no answer choices: work the problem. Give it in degF."
)


def steps(*agent_steps: dict) -> list[dict]:
    return [{"source": "user", "message": QUESTION}, *agent_steps]


SUBMIT_ONLY = {
    "source": "agent",
    "message": "",
    "tool_calls": "[{'function_name': 'submit_answer', 'arguments': {'value': 19}}]",
}
SHELL = {
    "source": "agent",
    "message": "",
    "tool_calls": [{"function_name": "shell", "arguments": {"command": "python3 -c 'print(1)'"}}],
    "observation": {"results": [{"content": "1"}]},
}


def trial(**kwargs: object) -> object:
    base = {
        "job": "j",
        "model": "gpt-5.6-luna",
        "arm": "A1",
        "task": "t",
        "template": "x",
        "reward": 0.0,
    }
    return ap.Trial(**(base | kwargs))


@pytest.mark.parametrize(
    ("value", "n"), [(20, 1), (20.0, 1), (18.8, 3), (1250, 3), (0.052, 2), (1246.3, 5)]
)
def test_sig_figs(ec: ModuleType, value: float, n: int) -> None:
    assert ec.sig_figs(value) == n


def test_question_of_strips_boilerplate(ec: ModuleType) -> None:
    assert ec.question_of(steps()) == "What is the condensate subcooling?"


def test_calls_of_reads_both_list_and_repr_string(ec: ModuleType) -> None:
    assert ec.calls_of(SUBMIT_ONLY)[0]["function_name"] == "submit_answer"
    assert ec.calls_of(SHELL)[0]["function_name"] == "shell"


def test_code_causes_in_order(ec: ModuleType) -> None:
    assert (
        ec.code_cause(trial(stale_key=True, submitted_value=506), 18.76, steps(SHELL))
        == "stale_key"
    )
    assert ec.code_cause(trial(submitted_value=20), 18.76, steps(SHELL)) == "rounded_too_coarsely"
    assert (
        ec.code_cause(trial(submitted_value=25.3), 18.76, steps(SUBMIT_ONLY)) == "no_visible_work"
    )
    assert ec.code_cause(trial(submitted_value=25.3), 18.76, steps(SHELL)) is None  # Jev's turn


def test_known_source_from_tool_library_or_tables(ec: ModuleType) -> None:
    tool = {
        "source": "agent",
        "tool_calls": [{"function_name": "steam_properties", "arguments": {}}],
    }
    xsteam = {
        "source": "agent",
        "tool_calls": [
            {
                "function_name": "shell",
                "arguments": {"command": "from pyXSteam.XSteam import XSteam"},
            }
        ],
    }
    assert ec.known_source(trial(), steps(tool)) == "tool_or_library"
    assert ec.known_source(trial(), steps(xsteam)) == "tool_or_library"
    assert ec.known_source(trial(tables_read=True), steps(SHELL)) == "printed_tables"
    assert ec.known_source(trial(), steps(SHELL)) is None


def answers(
    evidence: float = 0.9,
    misread: float = 0.1,
    assumption: float = 0.1,
    source: str = "typed_from_memory",
    p: float = 0.8,
) -> dict[str, Any]:
    return {
        "evidence": {"noul": evidence},
        "misread": {"noul": misread},
        "assumption": {"noul": assumption},
        "property_source": {"choice": source, "probabilities": {source: p}},
    }


@pytest.mark.parametrize(
    ("kwargs", "cause"),
    [
        ({"evidence": 0.2}, "unclear"),
        ({"misread": 0.9}, "misread_question"),
        ({"assumption": 0.8}, "unstated_assumption"),
        ({}, "imprecise_property_values"),
        ({"p": 0.5}, "unclear"),
        ({"source": "tool_or_library"}, "unclear"),
    ],
)
def test_cause_from_jev_policy(ec: ModuleType, kwargs: dict[str, Any], cause: str) -> None:
    assert ec.cause_from_jev(answers(**kwargs)) == cause


def test_jev_request_has_trimmed_work_and_no_extra_fields(ec: ModuleType) -> None:
    long_shell = dict(SHELL, message="x" * 20000)
    state = ec.jev_state(
        "Q?", trial(submitted_value=25.3, submitted_unit="degF"), 18.76, "degF", steps(long_shell)
    )
    assert set(state) == {"question", "submitted", "correct_answer", "work"}
    assert len(state["work"]) <= ec.WORK_CHARS + 40
    sent = []

    def post(body: dict[str, Any]) -> dict[str, Any]:
        sent.append(body)
        return {"answers": answers()}

    reply = jev.ask(state, ec.QUESTIONS, post)
    assert sent[0]["questions"]["property_source"]["type"] == "choice"
    assert json.dumps(sent[0])  # serializable as-is
    assert ec.cause_from_jev(reply) == "imprecise_property_values"
