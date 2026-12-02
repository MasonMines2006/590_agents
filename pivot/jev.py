"""Minimal client for TypeSafe's System One API (the Jev model).

Jev answers narrow judgment questions about text ("can this be read two ways?") with
probabilities. It does no physics and no arithmetic: every number stays in our own code.

API (docs.typesafe.ai/api): POST {base}/v1/systemone with a bearer key and a JSON body
    {"model": ..., "state": <text or JSON>, "questions": {name: question, ...}}
and the reply carries {"answers": {name: answer, ...}}. Each answer looks like
    {"type": "noul", "noul": 0.93}                               # probability of "yes"
    {"type": "choice", "choice": "b", "confidence": 0.8, "probabilities": {...}}

The key comes from the TYPESAFE_API_KEY environment variable. It is never printed or logged.
We use the plain HTTP API (standard library only) instead of the SDK, so there is no new
dependency and the request is visible in one place.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

BASE_URL = os.environ.get("TYPESAFE_BASE_URL", "https://api.typesafe.ai")
MODEL = os.environ.get("TYPESAFE_DEFAULT_MODEL", "jev-latest")
TIMEOUT_S = 60.0
RETRY_STATUSES = {429, 529}  # rate limited / overloaded: worth waiting and trying again
RETRY_WAITS_S = (2.0, 8.0)  # two retries, then give up loudly

Json = dict[str, Any]
State = str | dict[str, Any] | list[Any]  # plain text, named JSON fields, or a list
Post = Callable[[Json], Json]  # tests pass a fake instead of the real network call


class JevError(RuntimeError):
    """The API could not answer (no key, bad request, or still failing after retries)."""


def noul(instructions: str, true: str | None = None, false: str | None = None) -> Json:
    """A yes/no question. Jev returns the probability that the answer is yes."""
    question: Json = {"type": "noul", "instructions": instructions}
    if true or false:
        question["criteria"] = {"true": true, "false": false}
    return question


def choice(instructions: str, options: dict[str, str]) -> Json:
    """Pick one option. `options` maps each option name to what it means."""
    return {"type": "choice", "instructions": instructions, "criteria": options}


def _ssl_context() -> ssl.SSLContext:
    # python.org builds on macOS ship without system certificates; certifi fixes that.
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def http_post(body: Json) -> Json:
    """Send one request to the real API, retrying only on 429/529."""
    key = os.environ.get("TYPESAFE_API_KEY")
    if not key:
        raise JevError(
            "TYPESAFE_API_KEY is not set. Export it in your shell first (never commit it)."
        )
    request = urllib.request.Request(
        f"{BASE_URL}/v1/systemone",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    for attempt, wait in enumerate((*RETRY_WAITS_S, None)):
        try:
            with urllib.request.urlopen(
                request, timeout=TIMEOUT_S, context=_ssl_context()
            ) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:300]  # the API's reason, never the key
            if error.code in RETRY_STATUSES and wait is not None:
                time.sleep(wait)
                continue
            raise JevError(
                f"TypeSafe API error {error.code} (attempt {attempt + 1}): {detail}"
            ) from error
    raise JevError("unreachable")  # the loop always returns or raises


def ask(state: State, questions: dict[str, Json], post: Post = http_post) -> dict[str, Json]:
    """Ask several independent questions about one state in a single request.

    Questions in one request run in parallel and cannot see each other's answers.
    """
    reply = post({"model": MODEL, "state": state, "questions": questions})
    answers = reply.get("answers")
    if not isinstance(answers, dict) or set(answers) != set(questions):
        raise JevError(f"unexpected reply: asked {sorted(questions)}, got {sorted(answers or {})}")
    return answers
