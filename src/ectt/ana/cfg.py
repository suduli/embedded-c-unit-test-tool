"""CFG capability contract and cyclomatic complexity (WP-ANA-05).

TOOL-PAR-070 asks for a per-function control flow graph. libclang cannot
supply one (SDD-001 §4.2, DSN-ANA-040), so the CFG sits behind a capability
record and consumers degrade rather than break. Which mechanism *builds* the
CFG is the open ADR-001 §2.4 decision (custom builder vs a future C++
analyzer); nothing here claims a CFG exists.

TOOL-PAR-120 asks for cyclomatic complexity per function in the model. It is
computed from the syntax-tree decision inventory (``ectt.ana.decisions``) plus
the ``case`` labels, so it needs no CFG and counts the code the compiler sees:
excluded preprocessor branches do not count, decisions from macros do.

Satisfies: TOOL-PAR-070 (degrade contract), TOOL-PAR-120 (computation).
Design: SDD-001 §4.2 (DSN-ANA-040), ADR-001 §2.4/§2.5.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ectt.ana.model import DecisionModel

__all__ = [
    "CFG_UNAVAILABLE_REASON",
    "CfgCapability",
    "cyclomatic_complexity",
    "function_complexity",
]

#: Why the CFG is unavailable in this build: the producer mechanism is the
#: open ADR-001 §2.4 decision. Recorded as data so consumers degrade with a
#: reason instead of breaking on a missing graph.
CFG_UNAVAILABLE_REASON = (
    "cfg producer not selected: ADR-001 section 2.4 decision is open "
    "(libclang supplies no CFG; see WP-SPIKE-01 evidence)"
)

@dataclass(frozen=True)
class CfgCapability:
    """The declared CFG capability of this build (DSN-ANA-040)."""

    available: bool
    reason: str

    @staticmethod
    def cfg_unavailable() -> CfgCapability:
        """The current build's capability: no CFG, with the recorded reason."""
        return CfgCapability(available=False, reason=CFG_UNAVAILABLE_REASON)


def cyclomatic_complexity(decision_points: int) -> int:
    """Return the standard MCC value: decision points + 1."""
    if decision_points < 0:
        raise ValueError("decision_points must be non-negative")
    return decision_points + 1


def function_complexity(function_cursor: Any, decisions: Sequence[DecisionModel]) -> int:
    """McCabe complexity of one function from its complete decision inventory.

    Every condition of a controlling expression adds one. An ``&&``/``||``
    expression that controls nothing adds one per operator. Each ``case`` label
    adds one.
    """
    points = sum(len(d.conditions) - (d.kind == "expression") for d in decisions)
    points += sum(1 for node in function_cursor.walk_preorder() if node.kind.name == "CASE_STMT")
    return cyclomatic_complexity(points)
