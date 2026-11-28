# implements: TOOL-PAR-150
"""Seeded random boolean expressions: the extractor's conditions match the generator.

The generator builds a random ``&&`` / ``||`` / ``!`` expression from unique
parameter names and knows exactly which conditions it planted, in source
order, at which negation depth. The extractor's answer must match that
intent for the decision it records: condition count, order, expression text
and ``negated`` flag. Fixed seeds are the test ids; there is no wall clock,
no network and no snapshot that can drift.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract

SEEDS = [0, 1, 7, 42, 1337]


@dataclass(frozen=True)
class Leaf:
    """One planted condition: the parameter name and its negation depth parity."""

    name: str
    negated: bool


def _build(rng: random.Random, depth: int, counter: list[int]) -> tuple[str, list[Leaf]]:
    """A random boolean expression: (source text, planted leaves in source order)."""
    if depth <= 0 or rng.random() < 0.35:
        leaf = Leaf(f"c{counter[0]}", False)
        counter[0] += 1
        return leaf.name, [leaf]
    choice = rng.choice(("and", "or", "not"))
    if choice == "not":
        text, leaves = _build(rng, depth - 1, counter)
        spelled = f"!{text}" if " " not in text else f"!({text})"
        return spelled, [Leaf(leaf.name, not leaf.negated) for leaf in leaves]
    left, left_leaves = _build(rng, depth - 1, counter)
    right, right_leaves = _build(rng, depth - 1, counter)
    operator = " && " if choice == "and" else " || "
    return f"({left}{operator}{right})", left_leaves + right_leaves


def _translation_unit(expression: str, leaves: list[Leaf]) -> str:
    parameters = ", ".join(f"int {leaf.name}" for leaf in leaves)
    return f"int probe({parameters}) {{ if ({expression}) {{ return 1; }} return 0; }}\n"


@pytest.mark.parametrize("seed", SEEDS)
def test_extracted_conditions_match_the_generator(tmp_path: Path, seed: int) -> None:
    """verifies: TOOL-PAR-150 — count, order, text and negation parity agree."""
    rng = random.Random(seed)
    expression, leaves = _build(rng, 3, [0])
    source = tmp_path / f"seeded_{seed}.c"
    source.write_text(_translation_unit(expression, leaves), encoding="utf-8")

    unit = extract(parse(source, args=["-std=gnu11"]), working_directory=tmp_path)

    assert unit.decisions is not None
    assert len(unit.decisions) == 1
    decision = unit.decisions[0]
    assert decision.kind == "if"
    assert [(condition.expression, condition.negated) for condition in decision.conditions] == [
        (leaf.name, leaf.negated) for leaf in leaves
    ]
    # Every planted condition is a parameter: none is constant, none from a macro.
    assert all(not condition.constant for condition in decision.conditions)


def test_deep_nesting_keeps_order_and_parity(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-150 — a fixed deep expression exercises all three operators."""
    expression = "(!(c0 && (c1 || !c2)) && !!c3)"
    leaves = [("c0", True), ("c1", True), ("c2", False), ("c3", False)]
    source = tmp_path / "deep.c"
    source.write_text(
        "int probe(int c0, int c1, int c2, int c3) { if ("
        + expression
        + ") { return 1; } return 0; }\n",
        encoding="utf-8",
    )
    unit = extract(parse(source, args=["-std=gnu11"]), working_directory=tmp_path)
    assert unit.decisions is not None and unit.decisions_complete
    decision = unit.decisions[0]
    assert [(condition.expression, condition.negated) for condition in decision.conditions] == leaves
