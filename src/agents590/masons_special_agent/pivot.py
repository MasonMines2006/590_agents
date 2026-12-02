"""PIVOT: one agent, four tool setups ("arms"), so the only difference is the help.

| Arm | Tools                                    | Extra help                          |
|-----|------------------------------------------|-------------------------------------|
| A0  | submit_answer                            | none (closed book)                  |
| A1  | + shell (python3, standard library only) | none                                |
| A2  | same tools as A1                         | printed steam tables as text files  |
| B   | A1 + steam_properties + load_skill       | the steam-properties skill doc      |

Every arm gets the same system prompt (BASE_PROMPT), the same turn limit, token
cap and time limit. Only the arm-specific paragraph at the end differs.

B is built on A1, not on A2, so "B vs A1" isolates the typed tool. A2 vs A1
isolates the printed tables (what an exam candidate is handed).
"""

import asyncio
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from openai.types.responses import FunctionToolParam

PACKAGE_DIR = Path(__file__).parent
STEAM_TABLES_DIR = PACKAGE_DIR / "steam_tables"
PIVOT_SKILLS_DIR = PACKAGE_DIR / "pivot_skills"
ANSWER_FILE = "answer.json"

# The fixed budget for every arm (the plan's "same budget" rule).
PIVOT_MAX_TURNS = 15

# A small allowlist: reading files and doing arithmetic is all these tasks need.
# No uv, pip, git or make, so the shell cannot install a steam library.
PIVOT_ALLOWED_COMMANDS = [
    "pwd",
    "ls",
    "cat",
    "head",
    "tail",
    "grep",
    "find",
    "sed",
    "sort",
    "wc",
    "echo",
    "python3",
]

# Words that mean "install or download something" (or reach outside the shell's
# own Python). python3 is allowed, so `python3 -m pip install iapws` or a urllib
# download would otherwise get a steam library into arms A0-A2. Like the rest of
# the allowlist this is best effort; the real guarantee is that the A-arm
# containers do not have iapws installed at all (see pivot/harbor/pivot_agent.py).
_FORBIDDEN_IN_COMMANDS = re.compile(
    r"\bpip\d?\b|ensurepip|urllib|\bhttp|socket|\brequests\b|subprocess|os\.system"
    r"|\bvenv\b",
    re.IGNORECASE,
)

# Steam/thermo libraries the leak check looks for.
STEAM_LIBRARIES = ["iapws", "CoolProp", "pyXSteam", "XSteam", "thermo", "cantera", "pyromat"]

BASE_PROMPT = f"""You are answering one question from the NRC Generic Fundamentals \
Examination (PWR thermodynamics). There are no answer choices: work the problem \
and find your own number.

When you have your answer, call submit_answer once with:
- value: a plain number, in the unit the question asks for;
- unit: that unit, for example psia, degF or Btu/lbm;
- flagged: true only if the question is ill-posed or cannot be answered as written.
Submitting ends the run. You have at most {PIVOT_MAX_TURNS} model turns, so do not \
spend them on checks you do not need."""

CLOSED_BOOK_HELP = """

You have no other tools. Work from your own knowledge of steam properties."""

SHELL_HELP = """

The shell tool runs one command whose first word is one of: {commands}.
python3 is available for arithmetic (standard library only; installing or \
downloading packages is refused). Every shell result starts with the exit code."""

TABLES_HELP = """

Printed steam tables (IAPWS-IF97, US units) are in {directory}. README.txt there \
says what each file holds. Read them with cat, grep or sed, and interpolate \
linearly between rows when a value falls between them."""

LIBRARY_HELP = """

The Python package pyXSteam (IAPWS-IF97 steam tables) is installed for python3. For US \
units (degF, psia, Btu/lbm) use: from pyXSteam.XSteam import XSteam; \
steam = XSteam(XSteam.UNIT_SYSTEM_FLS)"""

TOOL_HELP = """

The steam_properties tool returns the full water/steam state (IAPWS-IF97) for two \
given properties. Call load_skill with "steam-properties" before your first \
steam_properties call: it lists the valid input pairs and units."""

# --- Dec 2 "close the gap" arms (exploratory, see pivot/CLOSE_THE_GAP_PLAN.md) ------------
# Written after reading every wrong B run: answers rounded away from the computed value
# ("approximately 20 F" when the tool gave 18.7), steam values or arithmetic done in the
# head, and inches-Hg / psig pressures converted by hand.

PRECISION_HELP = """

Rules for the number you submit:
- Compute every number with a tool: steam_properties for any water or steam property \
(saturation temperature or pressure, enthalpy, entropy, specific volume or density), \
python3 for all arithmetic and unit conversions. Do not use remembered table values or \
mental arithmetic.
- Submit the value you computed at full precision (at least 4 significant figures). Do not \
round it to a "nice" number, even when the question says "approximately": the answer is \
graded against an exact value with a 1% tolerance.
- steam_properties takes absolute pressure. psia = psig + atmospheric pressure, and inches \
Hg vacuum is how far the pressure is BELOW atmospheric, not an absolute pressure."""

PRESSURE_TOOL_HELP = """

The convert_pressure tool converts between psia, psig, inches Hg absolute and inches Hg \
vacuum, using the atmospheric pressure the question states (or the standard 14.696 psia \
when it states none). Use it for every gauge, vacuum or inches-Hg pressure."""


@dataclass(frozen=True)
class Arm:
    """One tool setup. Frozen, so an arm can't be changed by accident mid-run."""

    name: str
    shell: bool
    steam_tables: bool
    steam_tool: bool
    # Dec 2 follow-ups (exploratory; the original four arms leave all three False):
    submit_nudge: bool = False  # one reminder when the model answers in text, not submit_answer
    patient_api: bool = False  # API client with a 120 s timeout and 2 retries (not 30 s, none)
    steam_library: bool = False  # pyXSteam installed for the shell's python3 (arm Bp)
    # Dec 2 "close the gap" arms (exploratory; every earlier arm leaves all three False):
    precision_rules: bool = False  # compute everything with tools, submit unrounded
    pressure_tool: bool = False  # the convert_pressure helper (psig, inches Hg)
    verify_submit: bool = False  # the first submit_answer is provisional plus one check

    def help_text(self) -> str:
        """The arm-specific paragraph that follows BASE_PROMPT."""
        if not self.shell:
            return CLOSED_BOOK_HELP
        text = SHELL_HELP.format(commands=", ".join(PIVOT_ALLOWED_COMMANDS))
        if self.steam_tables:
            text += TABLES_HELP.format(directory=STEAM_TABLES_DIR)
        if self.steam_tool:
            text += TOOL_HELP
        if self.steam_library:
            text += LIBRARY_HELP
        if self.pressure_tool:
            text += PRESSURE_TOOL_HELP
        if self.precision_rules:
            text += PRECISION_HELP
        return text


ARMS = {
    "A0": Arm("A0", shell=False, steam_tables=False, steam_tool=False),
    "A1": Arm("A1", shell=True, steam_tables=False, steam_tool=False),
    "A2": Arm("A2", shell=True, steam_tables=True, steam_tool=False),
    "B": Arm("B", shell=True, steam_tables=False, steam_tool=True),
    # Dec 2 follow-ups, see pivot/OVERNIGHT_PLAN.md.
    "A1v2": Arm(
        "A1v2",
        shell=True,
        steam_tables=False,
        steam_tool=False,
        submit_nudge=True,
        patient_api=True,
    ),
    "Bv2": Arm(
        "Bv2",
        shell=True,
        steam_tables=False,
        steam_tool=True,
        submit_nudge=True,
        patient_api=True,
    ),
    "Bp": Arm("Bp", shell=True, steam_tables=False, steam_tool=False, steam_library=True),
    # Dec 2 "close the gap" arms, see pivot/CLOSE_THE_GAP_PLAN.md. A ladder: each adds one
    # thing to the one before, so neighbouring arms isolate one fix.
    # B3p = Bv2 + precision rules in the prompt.
    "B3p": Arm(
        "B3p",
        shell=True,
        steam_tables=False,
        steam_tool=True,
        submit_nudge=True,
        patient_api=True,
        precision_rules=True,
    ),
    # B3t = B3p + the convert_pressure helper.
    "B3t": Arm(
        "B3t",
        shell=True,
        steam_tables=False,
        steam_tool=True,
        submit_nudge=True,
        patient_api=True,
        precision_rules=True,
        pressure_tool=True,
    ),
    # B3v = B3t + a check before the answer is final.
    "B3v": Arm(
        "B3v",
        shell=True,
        steam_tables=False,
        steam_tool=True,
        submit_nudge=True,
        patient_api=True,
        precision_rules=True,
        pressure_tool=True,
        verify_submit=True,
    ),
}


# `python3 - <<'EOF'` ... `EOF`: a multi-line Python script fed on stdin. Only a
# QUOTED tag is accepted ('EOF'), because then the shell does not expand $VARS or
# run $(...) inside the script. The script can do nothing `python3 -c` can't.
_HEREDOC_FIRST_LINE = re.compile(r"^python3 - <<'([A-Za-z_]+)'$")


def split_python_heredoc(command: str) -> tuple[str, str] | None:
    """Return (first line, script) for a python3 heredoc command, else None."""
    lines = command.strip().split("\n")
    if len(lines) < 3:
        return None
    match = _HEREDOC_FIRST_LINE.match(lines[0].strip())
    if match is None or lines[-1].strip() != match.group(1):
        return None
    return lines[0].strip(), "\n".join(lines[1:-1])


def pivot_shell_refusal(command: str) -> str | None:
    """Why an arm's shell refuses *command* (beyond the allowlist), or None if allowed."""
    match = _FORBIDDEN_IN_COMMANDS.search(command)
    if match is None:
        return None
    return (
        f"{match.group(0)!r} is not allowed here: installing, downloading or reaching "
        "outside the shell's own Python is refused."
    )


# --- submit_answer ------------------------------------------------------------------

SUBMIT_ANSWER_TOOL: FunctionToolParam = {
    "type": "function",
    "name": "submit_answer",
    "description": (
        "Submit your final answer. This writes /app/answer.json and ends the run, "
        "so call it once, when you are sure."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "value": {
                "type": ["number", "null"],
                "description": "Your answer as a plain number (null only if flagged)",
            },
            "unit": {"type": "string", "description": "The unit of value, e.g. degF"},
            "flagged": {
                "type": "boolean",
                "description": "true if the question is ill-posed or unanswerable as written",
            },
        },
        "required": ["value", "unit", "flagged"],
        "additionalProperties": False,
    },
    "strict": True,
}

SUBMITTED_PREFIX = "Submitted: "


@dataclass(frozen=True)
class Submission:
    """The result of one submit_answer call."""

    ok: bool
    message: str
    answer: dict[str, object] | None = None


def submit_answer(args: dict[str, object], cwd: Path) -> Submission:
    """Check the arguments, then write answer.json (the file the grader reads)."""
    value = args.get("value")
    unit = args.get("unit")
    flagged = args.get("flagged")
    if not isinstance(flagged, bool):
        return Submission(False, "[error] flagged must be true or false.")
    if not isinstance(unit, str):
        return Submission(False, "[error] unit must be a string, e.g. 'degF'.")
    # bool is a subclass of int in Python, so True would pass a plain int check.
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    if is_number and not math.isfinite(value):  # type: ignore[arg-type]
        is_number = False
    if not is_number and not (flagged and value is None):
        return Submission(False, "[error] value must be a plain finite number, e.g. 209.6.")

    answer: dict[str, object] = {"value": value, "unit": unit, "flagged": flagged}
    try:
        (cwd / ANSWER_FILE).write_text(json.dumps(answer) + "\n")
    except OSError as error:
        return Submission(False, f"[error] Could not write {ANSWER_FILE}: {error}")
    message = f"{SUBMITTED_PREFIX}{value} {unit} (flagged={flagged})"
    return Submission(True, message, answer)


# --- steam_properties (arm B) ------------------------------------------------------

_PROPERTY_NAMES = ["pressure", "temperature", "quality", "enthalpy", "entropy"]


def _input_fields(number: int) -> dict[str, object]:
    return {
        f"input{number}": {"type": "string", "enum": _PROPERTY_NAMES},
        f"value{number}": {"type": "number"},
        f"unit{number}": {
            "type": "string",
            "description": "psia, F, Btu/lbm, Btu/lbm-R (or SI); '' for quality",
        },
    }


STEAM_PROPERTIES_TOOL: FunctionToolParam = {
    "type": "function",
    "name": "steam_properties",
    "description": (
        "Water/steam state from IAPWS-IF97 for two given properties. Returns phase, "
        "region, quality, P, T, h, s, v, u (US and SI units) and the saturation "
        "values at that pressure. Pressures are absolute (psia, not psig)."
    ),
    "parameters": {
        "type": "object",
        "properties": {**_input_fields(1), **_input_fields(2)},
        "required": ["input1", "value1", "unit1", "input2", "value2", "unit2"],
        "additionalProperties": False,
    },
    "strict": True,
}


def run_steam_properties(args: dict[str, object]) -> str:
    """Call the PIPE tool and return JSON text: the state, or an error the model can fix."""
    # Imported here: pipe needs iapws/pint, which only arm B's install has.
    from agents590.masons_special_agent.pipe import SteamInputError, steam_properties

    try:
        result = steam_properties(
            input1=str(args.get("input1")),
            value1=args.get("value1"),  # type: ignore[arg-type]  # checked inside the tool
            unit1=str(args.get("unit1", "")),
            input2=str(args.get("input2")),
            value2=args.get("value2"),  # type: ignore[arg-type]
            unit2=str(args.get("unit2", "")),
        )
    except SteamInputError as error:
        return json.dumps(error.to_dict())
    return json.dumps(result)


# --- the leak check ---------------------------------------------------------------

_LEAK_CHECK_SCRIPT = (
    "import importlib.util as u; "
    f"print(','.join(n for n in {STEAM_LIBRARIES!r} if u.find_spec(n) is not None))"
)


async def steam_libraries_reachable(cwd: Path) -> list[str]:
    """Which steam libraries the shell's python3 could import, run from *cwd*.

    Uses the same environment as the shell tool, so it tests what the model
    could actually do. An empty list means arms A0-A2 can't compute steam
    properties from a library. The result goes into every run's diagnostics.
    """
    # Imported here to avoid a circular import (shell_env is also used by agent.py).
    from agents590.masons_special_agent.shell_env import shell_environment

    try:
        proc = await asyncio.create_subprocess_exec(
            "python3",
            "-c",
            _LEAK_CHECK_SCRIPT,
            cwd=cwd,
            env=shell_environment(isolate_python=True),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        async with asyncio.timeout(20):
            stdout, _ = await proc.communicate()
    except (OSError, TimeoutError):
        return ["leak-check-failed"]
    names = stdout.decode().strip()
    return [name for name in names.split(",") if name]
