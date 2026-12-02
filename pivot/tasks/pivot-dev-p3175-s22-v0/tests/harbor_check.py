"""Check one agent answer against a precomputed key. Standard library only.

This file is copied unchanged into every exported Harbor task's tests/ folder.
Task containers don't have gfe_variants, CoolProp or iapws installed, so this
module must import nothing outside the standard library (a test enforces it).

The key in expected.json was computed with IAPWS-95 at export time, so grading
is still done by physics code, never by an LLM.

Answer format (what the agent writes to /app/answer.json, e.g. through the
harness's submit_answer tool):
    {"value": 307.3, "unit": "degF", "flagged": false}
Only "value" is graded. "unit" and "flagged" are kept for the error analysis.
"""

from __future__ import annotations

import json
import math
from pathlib import Path


def is_close(value: float, answer: float, rel_tol: float, abs_floor: float) -> bool:
    """Within rel_tol of the answer, or within abs_floor, whichever is looser.

    The floor matters for small answers such as a 7 degF subcooling, where 1%
    would be only 0.07 degF.
    """
    return abs(value - answer) <= max(rel_tol * abs(answer), abs_floor)


def check(expected: dict, response: dict | None) -> tuple[bool, str]:
    """Return (passed, reason). `response` is None when there is no usable answer file."""
    if response is None:
        return False, "no answer: /app/answer.json is missing or not a JSON object"

    value = response.get("value")
    # bool is a subclass of int in Python, so reject it explicitly.
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not is_number or not math.isfinite(value):
        return False, f"value is not a number: {value!r}"

    answer = expected["answer"]
    if is_close(float(value), answer, expected["rel_tol"], expected["abs_tol_floor"]):
        return True, "correct"
    return False, f"wrong value: got {value}, expected {answer:.4g} {expected['unit']}"


def load_response(path: Path) -> dict | None:
    """Read answer.json. Missing, unreadable or non-object files all count as no answer."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
