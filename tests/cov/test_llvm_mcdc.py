# implements: TOOL-COV-050, TOOL-COV-070, TOOL-COV-080
"""MC/DC from ``llvm-cov export``, read from a real Clang 21.1.8 export (issue #506).

``fixtures/llvm21_mcdc_export.json`` was written on an Ubuntu 26.04 CI runner for::

    int three(int a, int b, int c) { if (a && (b || c)) return 1; return 0; }
    int value(int a, int b) { return a && b; }
    int seven(int a,...,int g) { if (a||b||c||d||e||f||g) return 1; return 0; }
    int main(void) { three(1,1,0); three(0,1,0); value(1,1); seven(1,0,0,0,0,0,0); return 0; }
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ectt.cov.llvm_mcdc import measure_llvm_mcdc

_EXPORT = json.loads((Path(__file__).parent / "fixtures" / "llvm21_mcdc_export.json").read_text(encoding="utf-8"))
_FILE = _EXPORT["data"][0]["files"][0]["filename"]


@dataclass(frozen=True)
class _Condition:
    expression: str
    constant: bool = False
    negated: bool = False


@dataclass(frozen=True)
class _Decision:
    function: str
    line: int
    expression: str
    conditions: tuple[_Condition, ...]
    kind: str = "if"

    @property
    def start_line(self) -> int:
        return self.line

    @property
    def end_line(self) -> int:
        return self.line


def _decision(function: str, line: int, names: str) -> _Decision:
    return _Decision(function, line, " && ".join(names), tuple(map(_Condition, names)))


def test_only_the_condition_shown_independent_counts() -> None:
    result = measure_llvm_mcdc(_EXPORT, _FILE, compiler_version="21.1.8")
    assert (result.status, result.covered, result.total) == ("measured", 2, 24)
    assert result.decisions_known is False
    three = next(d for d in result.decisions if d.function == "three")
    assert three.covered == 2
    assert [c.seen_true for c in three.conditions] == [None, None, None]  # unnamed: direction unknown
    assert result.mechanism == "clang -fcoverage-mcdc"


def test_records_take_their_text_from_the_analysis_decisions() -> None:
    decisions = [_decision("three", 1, "abc"), _decision("value", 2, "ab"), _decision("seven", 3, "abcdefg")]
    result = measure_llvm_mcdc(_EXPORT, _FILE, decisions=decisions)
    three = result.decisions[0]
    assert three.expression == "a && b && c"
    assert [(c.seen_true, c.seen_false) for c in three.conditions] == [(True, True), (None, None), (None, None)]
    assert result.complete


def test_a_decision_without_a_record_is_listed() -> None:
    decisions = [_decision("three", 1, "abc"), _decision("gone", 9, "ab")]
    result = measure_llvm_mcdc(_EXPORT, _FILE, decisions=decisions)
    (skipped,) = result.unmeasured
    assert (skipped.function, skipped.reason) == ("gone", "no_condition_record")
    assert "Clang" in skipped.detail
    assert not result.complete


def test_missing_or_unknown_data_is_unmeasured() -> None:
    assert measure_llvm_mcdc(None, _FILE).reason == "no_coverage_data"
    assert measure_llvm_mcdc(_EXPORT, "other.c").reason == "no_data_for_file"
    assert measure_llvm_mcdc({**_EXPORT, "version": "2.0.1"}, _FILE).reason == "unsupported_export_version"
