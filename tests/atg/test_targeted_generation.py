# implements: TOOL-ATG-090
"""Choosing CBMC candidates for uncovered lines, from recorded CBMC 6.11.0 output (#50)."""

from __future__ import annotations

from ectt.atg.cbmc import candidates_for_lines, parse_cbmc_output
from tests.atg.test_cbmc import _driver, _recorded

_RESULT = parse_cbmc_output(_recorded("classify"), _driver("classify"))


def test_only_candidates_reaching_the_wanted_lines_are_kept() -> None:
    line = min(goal.line for goal in _RESULT.goals)
    chosen, missed = candidates_for_lines(_RESULT, {line})
    assert missed == ()
    assert 0 < len(chosen) < len(_RESULT.candidates)
    goals = {goal.goal_id for goal in _RESULT.goals if goal.line == line}
    reached = {g for candidate in chosen for g in _RESULT.covers[candidate.candidate_id]}
    assert goals <= reached


def test_a_line_without_a_reached_goal_is_reported() -> None:
    assert candidates_for_lines(_RESULT, {99999}) == ((), (99999,))


def test_nothing_uncovered_needs_nothing() -> None:
    assert candidates_for_lines(_RESULT, set()) == ((), ())
