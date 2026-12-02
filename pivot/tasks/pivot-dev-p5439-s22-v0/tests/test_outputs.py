"""Grade /app/answer.json against the hidden IAPWS-95 key for this task."""

import json
from pathlib import Path

from harbor_check import check, load_response

TESTS_DIR = Path(__file__).parent
ANSWER_PATH = Path("/app/answer.json")


def test_answer_matches_key():
    expected = json.loads((TESTS_DIR / "expected.json").read_text())
    passed, reason = check(expected, load_response(ANSWER_PATH))
    assert passed, reason
