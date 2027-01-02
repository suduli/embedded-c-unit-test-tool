# implements: TOOL-UIX-190
"""Which input values a range or boundary entry stands for, and how many cases. No Qt here.

The values come from the engine (``ectt.tcm.ranged`` and ``ectt.tcm.derivation``). A range too
large to create is counted by arithmetic and never expanded.

Satisfies: TOOL-UIX-190.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import product

from ectt.core.text import message as text_for
from ectt.tcm.derivation import IntegerDomain, boundary_values, derive_vectors
from ectt.tcm.ranged import expand_integer_range
from ectt.tcm.valueshape import Shape, value_problem

__all__ = ["MOST_CASES", "Made", "RangeEntry", "plan"]

MOST_CASES = 1000


@dataclass(frozen=True)
class RangeEntry:
    name: str
    shape: Shape  # an "int" or "bool" leaf
    low: str
    high: str
    step: str = "1"


@dataclass
class Made:
    rows: list[dict[str, str]] = field(default_factory=list)
    invalid: list[bool] = field(default_factory=list)  # the row holds a value outside its range
    count: int = 0
    left_out: int = 0  # values just outside a range that the type cannot hold
    problem: str = ""


def _number(entry: RangeEntry, text: str) -> int | str:
    """The bound, or what is wrong with it."""
    try:
        number = int(text.strip(), 10)
    except ValueError:
        return text_for("gui.ranges.not_a_number", name=entry.name)
    problem = value_problem(entry.shape, str(number))
    return text_for("gui.values.refused", name=entry.name, problem=problem) if problem else number


def plan(
    entries: Sequence[RangeEntry], *, boundary: bool = False, every_combination: bool = False, outside: bool = False
) -> Made:
    bounds: list[tuple[int, int, int]] = []
    for entry in entries:
        low, high = _number(entry, entry.low), _number(entry, entry.high)
        step = 1 if boundary else _number(entry, entry.step)
        for bound in (low, high, step):
            if isinstance(bound, str):
                return Made(problem=bound)
        assert isinstance(low, int) and isinstance(high, int) and isinstance(step, int)
        if low > high:
            return Made(problem=text_for("gui.ranges.reversed", name=entry.name))
        if step < 1:
            return Made(problem=text_for("gui.ranges.step", name=entry.name))
        bounds.append((low, high, step))
    if not entries:
        return Made()
    return _boundaries(entries, bounds, every_combination, outside) if boundary else _ranges(entries, bounds)


def _too_many(count: int) -> Made:
    return Made(count=count, problem=text_for("gui.ranges.too_many", count=count, most=MOST_CASES))


def _ranges(entries: Sequence[RangeEntry], bounds: list[tuple[int, int, int]]) -> Made:
    count = math.prod((high - low) // step + 1 for low, high, step in bounds)
    if count > MOST_CASES:
        return _too_many(count)
    axes = [expand_integer_range(str(low), str(high), str(step)) for low, high, step in bounds]
    rows = [dict(zip((e.name for e in entries), values, strict=True)) for values in product(*axes)]
    return Made(rows, [False] * count, count)


def _boundaries(
    entries: Sequence[RangeEntry], bounds: list[tuple[int, int, int]], every_combination: bool, outside: bool
) -> Made:
    choices, left_out = {}, 0
    for entry, (low, high, _step) in zip(entries, bounds, strict=True):
        values = boundary_values(IntegerDomain(entry.name, low, high), robust=outside)
        held = tuple(v for v in values if v.valid or not value_problem(entry.shape, v.value))
        left_out += len(values) - len(held)
        choices[entry.name] = held
    sizes = [len(values) for values in choices.values()]
    count = math.prod(sizes) if every_combination else 1 + sum(size - 1 for size in sizes)
    if count > MOST_CASES:
        return _too_many(count)
    strategy = "all_combinations" if every_combination else "one_at_a_time"
    vectors = sorted(
        derive_vectors(choices, strategy=strategy, max_vectors=MOST_CASES),
        key=lambda v: [int(v.values[e.name].value) for e in entries],
    )
    rows = [{e.name: v.values[e.name].value for e in entries} for v in vectors]
    return Made(rows, [v.invalid for v in vectors], len(rows), left_out)
