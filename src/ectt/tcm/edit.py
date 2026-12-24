# implements: TOOL-UIX-150, TOOL-TCD-140
"""Edits to a :class:`TestCasesFile`: only what was edited changes. No file access.

Satisfies: TOOL-UIX-150, TOOL-TCD-140.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCaseOrigin,
    TestCasesFile,
    refresh_digest,
)
from ectt.tcm.errors import DuplicateTestCaseError, InvalidTestCaseError

__all__ = ["CaseEdit", "apply_edits", "next_case_id"]


@dataclass(frozen=True)
class CaseEdit:
    """One case to change or create. In the value maps a text sets, ``None`` removes."""

    case_id: str
    unit: str
    function: str
    parameters: Mapping[str, str | None] = field(default_factory=dict)
    global_inits: Mapping[str, str | None] = field(default_factory=dict)
    global_finals: Mapping[str, str | None] = field(default_factory=dict)
    return_value: str | None = None
    set_return: bool = False  # False: leave the return expectation as it is
    copy_of: str = ""  # new case only: start from this case of the same file


def _c_name(case_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", case_id)


def next_case_id(function: str, taken: Collection[str]) -> str:
    """``<function>.<n>``, n one past the highest used, so an id is not reused by filling a gap.

    The generator takes at most 64 characters and names C functions after the id, so a long name
    is cut and ``f_1`` counts as ``f.1``.
    """
    prefix = f"{function[:57]}."
    start = _c_name(prefix)
    names = (_c_name(i) for i in taken)
    used = [int(n[len(start):]) for n in names if n.startswith(start) and n[len(start):].isdecimal()]
    return f"{prefix}{max(used, default=0) + 1}"


def _merged(values: Mapping[str, str], changes: Mapping[str, str | None]) -> dict[str, str]:
    out = dict(values)
    for name, value in changes.items():
        if value is None:
            out.pop(name, None)
        else:
            out[name] = value
    return out


def _apply(case: DataDrivenTestCase, edit: CaseEdit) -> DataDrivenTestCase:
    old = case.expected
    finals = _merged(old.global_finals, edit.global_finals)
    returns = edit.return_value if edit.set_return else old.return_value
    gone = {name for name in old.global_finals if name not in finals}
    if old.return_value is not None and returns is None:
        gone.add("return")
    return replace(
        case,
        inputs=TestCaseInputs(
            _merged(case.inputs.parameters, edit.parameters),
            _merged(case.inputs.global_inits, edit.global_inits),
        ),
        expected=TestCaseExpected(
            returns,
            finals,
            old.out_parameters,
            {target: spec for target, spec in old.comparison.items() if target not in gone},
        ),
    )


def apply_edits(
    doc: TestCasesFile, edits: Sequence[CaseEdit], remove: Collection[str] = ()
) -> TestCasesFile:
    """``doc`` with the edits applied; an untouched case is the same object, digest and all."""
    original = {case.case_id: case for case in doc.cases}
    edited: set[str] = set()
    for edit in edits:
        if edit.case_id in edited:
            raise DuplicateTestCaseError(f"test case '{edit.case_id}' is edited twice")
        edited.add(edit.case_id)
    for case_id in remove:
        if case_id not in original:
            raise InvalidTestCaseError(f"cannot remove test case '{case_id}': it is not in the file")
        if case_id in edited:
            raise InvalidTestCaseError(f"test case '{case_id}' is both edited and removed")
    cases = {case_id: case for case_id, case in original.items() if case_id not in remove}
    for edit in edits:
        case = original.get(edit.case_id)
        if case is not None:
            if (case.unit, case.function) != (edit.unit, edit.function):
                raise InvalidTestCaseError(
                    f"test case '{edit.case_id}' is for {case.function} of {case.unit}, "
                    f"not {edit.function} of {edit.unit}"
                )
            changed = _apply(case, edit)
            if changed != case:
                cases[edit.case_id] = refresh_digest(changed)
            continue
        if edit.copy_of:
            source = original.get(edit.copy_of)
            if source is None or (source.unit, source.function) != (edit.unit, edit.function):
                raise InvalidTestCaseError(
                    f"cannot copy test case '{edit.copy_of}': no such case of {edit.function}"
                )
            # A copy of AI-made content stays marked, and nobody has reviewed the copy
            # (TOOL-AIF-080, TOOL-AIF-090).
            origin = (
                replace(source.origin, review_state="unreviewed")
                if source.origin.author == "ai"
                else TestCaseOrigin()
            )
            base = replace(source, case_id=edit.case_id, origin=origin)
        else:
            base = DataDrivenTestCase(
                edit.case_id, edit.unit, edit.function, TestCaseInputs(), TestCaseExpected(), ()
            )
        cases[edit.case_id] = refresh_digest(_apply(base, edit))
    return replace(doc, cases=tuple(cases.values()))
