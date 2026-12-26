# implements: TOOL-COV-050, TOOL-COV-060, TOOL-COV-070, TOOL-COV-080
"""MC/DC results from ``llvm-cov export`` of a ``-fcoverage-mcdc`` build (issue #506).

Read against export version 3 as written by Clang 21.1.8. Another major version
is reported unmeasured, not guessed at.

Clang records one yes/no per condition: was it shown to decide the outcome on
its own. So a shown condition counts both outcomes with both directions seen,
and one not shown counts none with both directions unknown. The figures are
therefore **not comparable** with GCC's, which credits single outcomes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from ectt.cov.errors import CoverageError
from ectt.cov.mcdc import (
    ConditionStatus,
    DecisionCoverage,
    McdcResult,
    UnmeasuredDecision,
    _Decision,
    _match,
    _skipped,
    _width,
)

__all__ = ["LLVM_MCDC_FORM", "LLVM_MCDC_MECHANISM", "measure_llvm_mcdc"]

#: LLVM: other conditions held fixed, or not evaluated because of short-circuiting.
LLVM_MCDC_FORM = "unique_cause_short_circuit"
LLVM_MCDC_MECHANISM = "clang -fcoverage-mcdc"

_EXPORT_TYPE = "llvm.coverage.json.export"
_EXPORT_MAJOR = "3"
# [line, column, end line, end column, times true, times false, file, expanded file, kind, [shown, ...]]
_FIELDS = 10


def _record(raw: Any, file: str, function: str) -> DecisionCoverage:
    if not (
        isinstance(raw, list) and len(raw) == _FIELDS and isinstance(raw[0], int)
        and isinstance(raw[9], list) and all(isinstance(shown, bool) for shown in raw[9])
    ):
        raise CoverageError(f"unexpected MC/DC record in {file}: {raw!r}", reason="inconsistent_condition_record")
    return DecisionCoverage(
        file=file,
        function=function,
        line=raw[0],
        expression=None,
        conditions=tuple(
            ConditionStatus(i, None, True if shown else None, True if shown else None)
            for i, shown in enumerate(raw[9])
        ),
        covered=2 * sum(raw[9]),
    )


def measure_llvm_mcdc(
    export: Mapping[str, Any] | None,
    file: str,
    *,
    decisions: Sequence[_Decision] | None = None,
    compiler_version: str | None = None,
) -> McdcResult:
    """Measure MC/DC for ``file``, named as the export names it.

    ``decisions`` are that file's analysis-model decisions (None when not extracted).
    """

    def result(status: str, reason: str | None, **found: Any) -> McdcResult:
        return McdcResult(
            file=file,
            status=status,
            reason=reason,
            compiler_version=compiler_version,
            max_conditions=None,
            decisions_known=decisions is not None,
            form=LLVM_MCDC_FORM,
            mechanism=LLVM_MCDC_MECHANISM,
            **found,
        )

    if export is None:
        return result("unmeasured", "no_coverage_data")
    if export.get("type") != _EXPORT_TYPE or str(export.get("version", "")).split(".")[0] != _EXPORT_MAJOR:
        return result("unmeasured", "unsupported_export_version")

    records: list[DecisionCoverage] = []
    known = False
    for data in export.get("data", ()):
        for function in data.get("functions", ()):
            files = function.get("filenames", [])
            if file not in files:
                continue
            known = True
            # A static function is exported as "file.c:name".
            name = str(function.get("name", "")).rsplit(":", 1)[-1]
            records.extend(
                _record(raw, file, name)
                for raw in function.get("mcdc_records", ())
                if isinstance(raw, list) and len(raw) > 6 and files[raw[6]] == file
            )
    if not known:
        return result("unmeasured", "no_data_for_file")

    expected = decisions is not None and any(_width(d) > 1 for d in decisions)
    # Clang records no single-condition decision: branch coverage already says it all.
    compound = None if decisions is None else [d for d in decisions if _width(d) != 1]
    skipped: tuple[UnmeasuredDecision, ...] = ()
    if compound is not None:
        records, problems = _match(records, compound)
        skipped = _skipped(compound, problems, None, "Clang")
    if not records and (decisions is None or expected):
        return result("unmeasured", "no_condition_data", unmeasured=skipped)
    records = [
        r if r.expression is not None
        else replace(r, conditions=tuple(replace(c, seen_true=None, seen_false=None) for c in r.conditions))
        for r in records
    ]
    return result("measured", None, decisions=tuple(records), unmeasured=skipped)
