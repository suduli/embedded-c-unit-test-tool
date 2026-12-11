"""The host result reader against hostile streams (B5).

The reader must never report a pass that the stream does not support. A
stream may be truncated, interleaved, carry huge numbers, control characters
or duplicate ids; every outcome must be either records the stream backs, or
a named protocol error from ectt.exh.errors.
"""

from __future__ import annotations

import random

import pytest

from ectt.exh.errors import (
    DuplicateTestResultError,
    InvalidResultRecordError,
    MalformedResultStreamError,
    UnknownTestResultError,
)
from ectt.exh.runner import _parse_result_stream
from ectt.tcm.compare import ValueParseError, _parse_int_text

DIGEST = "ab" * 32
NAMED = (MalformedResultStreamError, UnknownTestResultError, DuplicateTestResultError, InvalidResultRecordError)
TESTS = ("t.alpha", "t.beta", "t.gamma")


def _parse(text: str, tests: tuple[str, ...] = TESTS):
    return _parse_result_stream(text, frozenset(tests), dict.fromkeys(tests, DIGEST))


def _generate(rng: random.Random) -> str:
    """A random stream of protocol lines, chatter, duplicates and a cut-off tail."""
    lines: list[str] = []
    for _ in range(rng.randint(0, 12)):
        kind = rng.random()
        test = rng.choice((*TESTS, "t.unknown"))
        if kind < 0.35:
            lines.append(f"RESULT {test} {rng.choice(['pass', 'fail', 'error', 'timeout', 'bogus'])}")
        elif kind < 0.6:
            number = rng.choice([str(rng.randint(0, 500)), "0", "-3", "1" * rng.randint(20, 40), "x"])
            lines.append(f"FAILURE {test} assert expect actual f.c {number}")
        elif kind < 0.8:
            lines.append(rng.choice(["framework chatter", "", "RESULTS t.alpha pass", "# note"]))
        else:
            lines.append(f"RESULT {test} pass")
    rng.shuffle(lines)
    text = "\n".join(lines) + ("\n" if rng.random() < 0.5 else "")
    if rng.random() < 0.3 and text:
        text = text[: rng.randint(0, len(text))]  # truncated mid-stream
    return text


def _supported_pass_ids(text: str) -> set[str]:
    """Test ids for which the stream holds exactly one RESULT pass line and no FAILURE line."""
    results: dict[str, list[str]] = {}
    failed: set[str] = set()
    for raw in text.splitlines():
        tokens = raw.strip().split()
        if len(tokens) == 3 and tokens[0] == "RESULT":
            results.setdefault(tokens[1], []).append(tokens[2])
        elif len(tokens) >= 2 and tokens[0] == "FAILURE":
            failed.add(tokens[1])
    return {tid for tid, outs in results.items() if outs == ["pass"] and tid not in failed}


@pytest.mark.parametrize("seed", range(400))
def test_seeded_hostile_streams_never_invent_a_pass(seed: int) -> None:
    text = _generate(random.Random(seed))
    try:
        records = _parse(text)
    except NAMED:
        return
    supported = _supported_pass_ids(text)
    for record in records:
        if record.outcome == "pass":
            assert record.test_id in supported, (seed, record.test_id, text)
        assert record.test_id in TESTS


@pytest.mark.parametrize(
    "text",
    [
        "RESULT t.alpha pas",  # truncated outcome
        "RESULT t.alpha",  # truncated line
        "RESULT t.alpha pass\x00",  # NUL glued to the outcome
        "RESULT t.alpha\x0bpass\n",  # vertical tab splits the line
        "RESULT t.alpha pass\nRESULT t.alpha pass\n",  # duplicate id
        "RESULT t.alpha pass\nRESULT t.alpha fail\n",  # duplicate with a different outcome
        "RESULT t.unknown pass\n",  # unallocated id
        "FAILURE t.alpha a e a f.c 3\nRESULT t.alpha pass\n",  # failure before a pass
        "RESULT t.alpha pass\nFAILURE t.alpha a e a f.c 3\n",  # failure after a pass
        "RESULT t.alpha fail\n",  # fail with no failure record
        "FAILURE t.alpha a e a f.c 3\n",  # failure with no result
        "RESULT t.alpha fail\nFAILURE t.alpha a e a f.c 0\n",  # line 0
        "RESULT t.alpha fail\nFAILURE t.alpha a e a f.c -4\n",  # negative line
    ],
)
def test_hostile_handwritten_streams_raise_a_named_error_or_back_their_outcomes(text: str) -> None:
    try:
        records = _parse(text)
    except NAMED:
        return
    supported = _supported_pass_ids(text)
    assert all(record.test_id in supported for record in records if record.outcome == "pass")


def test_huge_line_number_is_accepted_as_a_failure_and_never_a_pass() -> None:
    records = _parse("RESULT t.alpha fail\nFAILURE t.alpha a e a f.c " + "9" * 60 + "\n")
    assert [(r.test_id, r.outcome, len(r.failures)) for r in records] == [("t.alpha", "fail", 1)]


def test_a_stream_cut_before_any_result_yields_no_records() -> None:
    assert _parse("") == ()
    assert _parse("framework chatter only\n") == ()


def test_superscript_digit_line_number_is_a_named_protocol_error() -> None:
    with pytest.raises(MalformedResultStreamError):
        _parse("RESULT t.alpha fail\nFAILURE t.alpha a e a f.c \u00b2\n")


def test_a_line_number_too_long_to_convert_is_a_named_protocol_error() -> None:
    with pytest.raises(MalformedResultStreamError):
        _parse("RESULT t.alpha fail\nFAILURE t.alpha a e a f.c " + "9" * 5000 + "\n")


def test_the_comparison_engine_names_a_superscript_digit_too() -> None:
    """The same str.isdigit() trap in integer value text."""
    with pytest.raises(ValueParseError):
        _parse_int_text("\u00b2", path="x")

