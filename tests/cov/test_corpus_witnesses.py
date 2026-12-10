"""Every witness vector a corpus 'why' text names must compute the outcome it claims.

The corpus expectations under tests/cov/corpus/expected/ carry hand-written
'why' texts such as "t: (1,1) decides 1 vs (0,1) deciding 0". Those are
arithmetic claims about the decision expression. This module checks them
against the expression itself, so a wrong vector or a wrong outcome in a
text fails the suite instead of living on as an explanation.

Witnesses are checked against the full matrix, not against the calls a case
makes: a text may name a vector that is not among the calls, but its claimed
outcome must still be the one the expression computes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

EXPECTED_DIR = Path(__file__).parent / "corpus" / "expected"

# "(1,0,1) decides 1" and "(0,0,1) deciding 0"; vectors with letters or
# "does not decide" phrasing are deliberately not matched.
_WITNESS = re.compile(r"\(([01](?:,[01])*)\) (?:decides|deciding) ([01])")


def _to_python(expression: str) -> str:
    return expression.replace("&&", " and ").replace("||", " or ").replace("!", " not ")


def _variables(expression: str) -> list[str] | None:
    """Distinct condition names in order of first appearance, or None if the
    expression is not a plain boolean expression over single-letter names
    (macros and function calls with side effects are not checked here)."""
    tokens = re.findall(r"[A-Za-z_]\w*", expression)
    if any(len(token) != 1 for token in tokens):
        return None
    names: list[str] = []
    for token in tokens:
        if token not in names:
            names.append(token)
    return names


def witness_mismatches(expression: str, why: str) -> list[str]:
    names = _variables(expression)
    if names is None:
        return []
    code = _to_python(expression)
    problems: list[str] = []
    for vector_text, outcome_text in _WITNESS.findall(why):
        vector = [int(bit) for bit in vector_text.split(",")]
        if len(vector) != len(names):
            problems.append(f"({vector_text}) has {len(vector)} values, expression has {len(names)} names")
            continue
        env = dict(zip(names, (bool(bit) for bit in vector), strict=True))
        computed = int(bool(eval(code, {"__builtins__": {}}, env)))
        if computed != int(outcome_text):
            problems.append(f"({vector_text}) computes {computed}, text says {outcome_text}")
    return problems


def _decisions() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for path in sorted(EXPECTED_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.extend(
            (path.name, decision["expression"], condition["why"])
            for decision in data["decisions"]
            for condition in decision["conditions"]
        )
    return rows


@pytest.mark.parametrize(("file_name", "expression", "why"), _decisions())
def test_every_named_witness_computes_its_claimed_outcome(file_name: str, expression: str, why: str) -> None:
    assert witness_mismatches(expression, why) == [], f"{file_name}: {why}"


def test_a_wrong_witness_outcome_is_reported() -> None:
    # The error the earlier nested_full text made: (1,0,0) gives 0, not 1.
    problems = witness_mismatches("a && (b || c)", "f: (0,0,0) decides 0 vs (1,0,0) deciding 1")
    assert problems == ["(1,0,0) computes 0, text says 1"]


def test_a_witness_with_the_wrong_arity_is_reported() -> None:
    problems = witness_mismatches("a && b", "t: (1,1,1) decides 1 vs (0,1) deciding 0")
    assert problems == ["(1,1,1) has 3 values, expression has 2 names"]


def test_macro_and_call_expressions_are_not_checked() -> None:
    assert witness_mismatches("BOTH(a, b)", "t: (1,1) decides 0") == []
    assert witness_mismatches("a && bump(n)", "t: (1,1) decides 0") == []
