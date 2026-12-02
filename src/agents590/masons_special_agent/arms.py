"""No-argument factories for the four PIVOT arms, registered in pyproject.toml.

Harbor picks an arm by agent name (pivot_a0 ... pivot_b). Every arm is the same
MasonsSpecialAgent class; only the `Arm` passed in differs. See pivot.py.
"""

from agents590.masons_special_agent.agent import MasonsSpecialAgent
from agents590.masons_special_agent.pivot import ARMS


def pivot_a0() -> MasonsSpecialAgent:
    """Closed book: submit_answer only."""
    return MasonsSpecialAgent(arm=ARMS["A0"])


def pivot_a1() -> MasonsSpecialAgent:
    """Shell with python3 (no steam library) + submit_answer."""
    return MasonsSpecialAgent(arm=ARMS["A1"])


def pivot_a2() -> MasonsSpecialAgent:
    """A1 plus printed steam tables as text files."""
    return MasonsSpecialAgent(arm=ARMS["A2"])


def pivot_b() -> MasonsSpecialAgent:
    """A1 plus the typed steam_properties tool (PIPE) and its skill doc."""
    return MasonsSpecialAgent(arm=ARMS["B"])


# --- Dec 2 follow-ups (exploratory; see pivot/OVERNIGHT_PLAN.md) ----------------------


def pivot_a1v2() -> MasonsSpecialAgent:
    """A1 plus the submit reminder and the patient API client."""
    return MasonsSpecialAgent(arm=ARMS["A1v2"])


def pivot_bv2() -> MasonsSpecialAgent:
    """B plus the submit reminder and the patient API client."""
    return MasonsSpecialAgent(arm=ARMS["Bv2"])


def pivot_bp() -> MasonsSpecialAgent:
    """B-prime: A1 plus the pyXSteam library in the shell, no typed tool."""
    return MasonsSpecialAgent(arm=ARMS["Bp"])


# --- Dec 2 "close the gap" arms (exploratory; see pivot/CLOSE_THE_GAP_PLAN.md) ---------


def pivot_b3p() -> MasonsSpecialAgent:
    """Bv2 plus precision rules: compute everything with tools, submit unrounded."""
    return MasonsSpecialAgent(arm=ARMS["B3p"])


def pivot_b3t() -> MasonsSpecialAgent:
    """B3p plus the convert_pressure helper (psig and inches Hg to psia)."""
    return MasonsSpecialAgent(arm=ARMS["B3t"])


def pivot_b3v() -> MasonsSpecialAgent:
    """B3t plus one check: the first submit_answer is provisional."""
    return MasonsSpecialAgent(arm=ARMS["B3v"])
