# implements: TOOL-COV-210
"""Loader for the known-answer MC/DC corpus (see README.md in this directory).

Every case states HAND-COMPUTED expected results, written before the GCC
output it is compared against is captured. A ``captured`` case is compared
against real GCC 14.4.0 output through :func:`ectt.cov.mcdc.measure_mcdc`;
a ``pending`` case records the expectation until a capture lands. When a
capture disagrees with the expectation, the disagreement is a finding to
explain, never an expectation to edit just to match.

Expected condition ``index`` follows the GCC record: it counts the
decision's NON-constant conditions in source order, which is how the
analyzer orders them and how ``ectt.cov.mcdc`` names records.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ectt.ana.frontend import parse
from ectt.ana.interface import extract
from ectt.ana.model import DecisionModel
from ectt.cov.gcov import read_gcov_document
from ectt.cov.mcdc import McdcResult, measure_mcdc

__all__ = [
    "ANALYZER_ARGS",
    "CORPUS_DIR",
    "EXPECTED_DIR",
    "REPO_ROOT",
    "CorpusCase",
    "CorpusError",
    "analyze_case",
    "case_from_dict",
    "load_case",
    "load_cases",
    "measure_case",
]

CORPUS_DIR = Path(__file__).resolve().parent
EXPECTED_DIR = CORPUS_DIR / "expected"
REPO_ROOT = CORPUS_DIR.parents[2]

#: Parse flags for every corpus case (the corpus avoids per-case dialects).
ANALYZER_ARGS = ["-std=gnu11"]

CAPTURE_STATES = frozenset({"captured", "pending"})
KNOWN_UNMEASURED_REASONS = frozenset(
    {"constant_decision", "no_condition_record", "over_condition_limit", "ambiguous_record"}
)


class CorpusError(Exception):
    """A corpus case is malformed or disagrees with the analyzer (named reason)."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ExpectedCondition:
    """One hand-computed condition status (TOOL-COV-210)."""

    index: int
    expression: str
    seen_true: bool | None
    seen_false: bool | None
    why: str
    negated: bool | None = None  # the analyzer's polarity, when it matters


@dataclass(frozen=True)
class ExpectedDecision:
    """The hand-computed expectation for one decision of one case."""

    function: str
    line: int
    expression: str
    conditions: tuple[ExpectedCondition, ...]
    covered: int
    total: int


@dataclass(frozen=True)
class CorpusCase:
    """One corpus case: a C file, its capture state, and the expectation."""

    name: str
    c_file: Path  # absolute
    capture: str  # captured | pending
    fixture: Path | None  # absolute, when captured
    decisions: tuple[ExpectedDecision, ...]
    unmeasured: tuple[tuple[str, str], ...]  # (function, reason)
    notes: str


def _require(raw: dict[str, Any], key: str, where: str) -> Any:
    if key not in raw:
        raise CorpusError("missing_case_field", f"{where} requires '{key}'")
    return raw[key]


def analyze_case(case: CorpusCase) -> tuple[DecisionModel, ...]:
    """The analyzer's decisions for the case's C file.

    The path must be absolute (a relative path leaves the analyzer's source
    buffer empty and every expression reads as ""), which is how the corpus
    builds ``c_file``.
    """
    unit = extract(parse(case.c_file, args=ANALYZER_ARGS), working_directory=case.c_file.parent)
    assert unit.decisions is not None  # every corpus file declares decisions
    return unit.decisions


def _validate_against_analyzer(case: CorpusCase) -> None:
    """Each expected decision must be the analyzer's decision at that spot."""
    decisions = analyze_case(case)
    for expected in case.decisions:
        found = [d for d in decisions if d.function == expected.function and d.line == expected.line]
        if len(found) != 1:
            raise CorpusError(
                "decision_not_found",
                f"case {case.name!r} expects exactly one decision {expected.function!r} at line "
                f"{expected.line}, the analyzer finds {len(found)}",
            )
        decision = found[0]
        if expected.expression != decision.expression:
            raise CorpusError(
                "expression_mismatch",
                f"case {case.name!r} decision {expected.function!r} expects {expected.expression!r}, "
                f"the analyzer reads {decision.expression!r}",
            )
        written = [c for c in decision.conditions if not c.constant]
        if len(written) != len(expected.conditions):
            raise CorpusError(
                "condition_count_mismatch",
                f"case {case.name!r} decision {expected.function!r} expects {len(expected.conditions)} "
                f"conditions, the analyzer finds {len(written)}",
            )
        for status in expected.conditions:
            if not 0 <= status.index < len(written):
                raise CorpusError(
                    "condition_index_out_of_range",
                    f"case {case.name!r} decision {expected.function!r} condition index "
                    f"{status.index} is out of range 0..{len(written) - 1}",
                )
            source = written[status.index]
            if status.expression != source.expression:
                raise CorpusError(
                    "expression_mismatch",
                    f"case {case.name!r} decision {expected.function!r} condition {status.index} expects "
                    f"{status.expression!r}, the analyzer reads {source.expression!r}",
                )
            if status.negated is not None and status.negated != source.negated:
                raise CorpusError(
                    "polarity_mismatch",
                    f"case {case.name!r} decision {expected.function!r} condition {status.index} expects "
                    f"negated={status.negated}, the analyzer reads {source.negated}",
                )


def case_from_dict(raw: dict[str, Any]) -> CorpusCase:
    """Build and validate one corpus case from its JSON document."""
    name = _require(raw, "case", "case document")
    c_file = REPO_ROOT / _require(raw, "c_file", f"case {name!r}")
    if not c_file.is_file():
        raise CorpusError("c_file_missing", f"case {name!r} C file {c_file.name} is missing")
    capture = _require(raw, "capture", f"case {name!r}")
    if capture not in CAPTURE_STATES:
        raise CorpusError("unknown_capture_state", f"case {name!r} capture state {capture!r} is not known")
    fixture = None
    if capture == "captured":
        fixture = REPO_ROOT / _require(raw, "fixture", f"captured case {name!r}")
        if not fixture.is_file():
            raise CorpusError("fixture_missing", f"case {name!r} fixture {fixture.name} is missing")
    if not _require(raw, "notes", f"case {name!r}").strip():
        raise CorpusError("missing_case_field", f"case {name!r} requires a non-empty 'notes'")

    decisions: list[ExpectedDecision] = []
    for d_raw in _require(raw, "decisions", f"case {name!r}"):
        function = _require(d_raw, "function", f"case {name!r} decision")
        where = f"case {name!r} decision {function!r}"
        conditions: list[ExpectedCondition] = []
        indexes: set[int] = set()
        for c_raw in _require(d_raw, "conditions", where):
            index = _require(c_raw, "index", f"{where} condition")
            if index in indexes:
                raise CorpusError("duplicate_condition_index", f"{where} lists condition {index} twice")
            indexes.add(index)
            for flag in ("seen_true", "seen_false"):
                value = _require(c_raw, flag, f"{where} condition {index}")
                if value is not None and not isinstance(value, bool):
                    raise CorpusError(
                        "invalid_seen_flag",
                        f"{where} condition {index} {flag} must be true, false or null, got {value!r}",
                    )
            why = _require(c_raw, "why", f"{where} condition {index}")
            if not isinstance(why, str) or not why.strip():
                raise CorpusError(
                    "missing_case_field",
                    f"{where} condition {index} requires a witness note ('why')",
                )
            negated = c_raw.get("negated")
            if negated is not None and not isinstance(negated, bool):
                raise CorpusError(
                    "invalid_seen_flag",
                    f"{where} condition {index} negated must be a boolean, got {negated!r}",
                )
            conditions.append(
                ExpectedCondition(
                    index=index,
                    expression=_require(c_raw, "expression", f"{where} condition {index}"),
                    seen_true=c_raw["seen_true"],
                    seen_false=c_raw["seen_false"],
                    why=why,
                    negated=negated,
                )
            )
        decision = ExpectedDecision(
            function=function,
            line=_require(d_raw, "line", where),
            expression=_require(d_raw, "expression", where),
            conditions=tuple(conditions),
            covered=_require(d_raw, "covered", where),
            total=_require(d_raw, "total", where),
        )
        if decision.total != 2 * len(decision.conditions):
            raise CorpusError(
                "covered_total_mismatch",
                f"{where} states total {decision.total} for {len(decision.conditions)} conditions",
            )
        if all(c.seen_true is not None and c.seen_false is not None for c in decision.conditions):
            not_true = sum(1 for c in decision.conditions if c.seen_true is False)
            not_false = sum(1 for c in decision.conditions if c.seen_false is False)
            if decision.covered != decision.total - not_true - not_false:
                raise CorpusError(
                    "covered_total_mismatch",
                    f"{where} states covered {decision.covered}, expected "
                    f"{decision.total - not_true - not_false} from the per-condition statuses",
                )
        decisions.append(decision)

    unmeasured: list[tuple[str, str]] = []
    for u_raw in raw.get("unmeasured", []):
        reason = _require(u_raw, "reason", f"case {name!r} unmeasured entry")
        if reason not in KNOWN_UNMEASURED_REASONS:
            raise CorpusError(
                "unknown_unmeasured_reason", f"case {name!r} unmeasured reason {reason!r} is not known"
            )
        unmeasured.append((_require(u_raw, "function", f"case {name!r} unmeasured entry"), reason))

    case = CorpusCase(
        name=name,
        c_file=c_file,
        capture=capture,
        fixture=fixture,
        decisions=tuple(decisions),
        unmeasured=tuple(unmeasured),
        notes=raw["notes"],
    )
    _validate_against_analyzer(case)
    return case


def load_case(name: str) -> CorpusCase:
    """One corpus case by name, fully validated."""
    path = EXPECTED_DIR / f"{name}.json"
    return case_from_dict(json.loads(path.read_text(encoding="utf-8")))


def load_cases() -> tuple[CorpusCase, ...]:
    """Every case in the corpus, in name order, each fully validated."""
    return tuple(load_case(p.stem) for p in sorted(EXPECTED_DIR.glob("*.json")))


def measure_case(case: CorpusCase) -> McdcResult:
    """Measure a captured case against its committed real-GCC fixture."""
    if case.capture != "captured" or case.fixture is None:
        raise CorpusError("not_captured", f"case {case.name!r} has no capture to compare against")
    document = read_gcov_document(case.fixture.read_bytes())
    return measure_mcdc(document, case.c_file.name, decisions=analyze_case(case))
