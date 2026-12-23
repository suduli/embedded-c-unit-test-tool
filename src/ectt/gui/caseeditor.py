# implements: TOOL-UIX-150
"""The edits of one function's test cases, held until saved. No Qt here.

The file is read and written only by ``test-case-show`` and ``test-case-save`` (TOOL-UIX-010).
A blank cell means "not given": blanking a stored value removes it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from ectt.core.text import message as text_for
from ectt.gui.engine import call
from ectt.tcm.edit import next_case_id

__all__ = ["CaseEditSession", "Column"]

_TITLES = {
    "parameters": "parameter",
    "globals": "before",
    "return": "return",
    "expected_globals": "after",
    "expected_out_parameters": "out",
}


@dataclass(frozen=True)
class Column:
    section: str  # a key of a shown case: "parameters", "globals", "return", "expected_globals", ...
    name: str  # "" for the return
    title: str
    editable: bool = True
    why_not: str = ""


def _column(section: str, name: str, type_name: str = "", editable: bool = True, why: str = "") -> Column:
    title = text_for(f"gui.cases.column.{_TITLES[section]}", name=name)
    if type_name:
        title = text_for("gui.cases.typed", title=title, type=type_name)
    return Column(section, name, title, editable, text_for(f"gui.cases.why.{why}") if why in _REASONS else why)


_REASONS = ("nested", "composite", "return", "unknown", "structured")


def _posix(path: str) -> str:
    text = path.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _natural(case_id: str) -> list[Any]:
    return [int(part) if part.isdecimal() else part for part in re.split(r"(\d+)", case_id)]


def _columns(form: dict[str, Any] | None, cases: list[dict[str, Any]]) -> list[Column]:
    """The function's columns from the analysis, plus one for every value the cases hold beyond them."""
    columns: list[Column] = []
    if form is not None:
        columns += [
            _column("parameters", p["name"], p["type"], p["usable"], "" if p["usable"] else "structured")
            for p in form["parameters"]
        ]
        columns += [_column("globals", g["name"], g["type"], g["input"], "" if g["input"] else g["why_not"]) for g in form["globals"]]
        if form["return"]:
            comparable = form["return_comparable"]
            columns.append(_column("return", "", form["return"], comparable, "" if comparable else "return"))
        columns += [
            _column("expected_globals", g["name"], g["type"], g["expected"], "" if g["expected"] else g["why_not"])
            for g in form["globals"]
        ]
    known = {(c.section, c.name) for c in columns}
    composite = any(isinstance(case["return"], dict) for case in cases)
    for section in _TITLES:
        if section == "return":
            names = [""] if any(case["return"] is not None for case in cases) else []
        else:
            names = sorted({name for case in cases for name in case[section]})
        for name in names:
            if (section, name) in known:
                continue
            why = "nested" if "." in name or "[" in name or section == "expected_out_parameters" else ""
            # Without the analysis the cases are all there is to go by; with it, only a
            # parameter can be edited here (to blank one the function no longer has).
            editable = not why and (form is None or section == "parameters")
            if form is not None and section == "parameters":
                why = "unknown"
            columns.append(_column(section, name, "", editable, why))
    if composite:
        columns = [
            _column("return", "", "", False, "composite") if c.section == "return" else c for c in columns
        ]
    order = list(_TITLES)
    return sorted(columns, key=lambda c: order.index(c.section))


@dataclass
class CaseEditSession:
    root: str
    analysis: str
    unit: str
    function: str
    file: str = ""
    columns: list[Column] = field(default_factory=list)
    comments: int = 0
    error: str = ""  # why something is missing; shown to the user
    loaded: bool = False
    can_add: bool = False
    other_files: list[str] = field(default_factory=list)  # more files holding cases of the unit
    _digest: str = ""
    _cases: dict[str, dict[str, Any]] = field(default_factory=dict)  # every case of the file
    _elsewhere: list[str] = field(default_factory=list)
    _parameters: list[str] = field(default_factory=list)
    _changes: dict[str, dict[tuple[str, str], str]] = field(default_factory=dict)
    _new: dict[str, str] = field(default_factory=dict)  # new id to the case it copies, or ""
    _removed: set[str] = field(default_factory=set)
    _tolerance: set[tuple[str, str]] = field(default_factory=set)  # expectations that need one

    @classmethod
    def open(cls, root: str, analysis: str, unit: str, function: str, file: str = "") -> CaseEditSession:
        session = cls(root, analysis, unit, function, file)
        argv = ["test-case-show", "--root", root, "--unit", unit]
        shown = call([*argv, "--file", file] if file else argv)
        if not shown.ok or not shown.data:
            session.error = shown.error
            return session
        session._take(shown.data)
        session.file = shown.data["file"]
        session._elsewhere = shown.data["taken_ids"]
        session.other_files = [name for name in shown.data["unit_files"] if name != session.file]
        session.loaded = session.can_add = True
        form = None
        if analysis:
            answer = call(["test-case-form", "--analysis", analysis, "--unit", unit, "--function", function])
            if answer.ok and answer.data:
                form = answer.data
                session._parameters = [p["name"] for p in form["parameters"]]
                session._tolerance = {("expected_globals", g["name"]) for g in form["globals"] if g["needs_tolerance"]}
                if form["return_needs_tolerance"]:
                    session._tolerance.add(("return", ""))
                if not all(p["usable"] for p in form["parameters"]):
                    session.error, session.can_add = text_for("gui.cases.cannot_add"), False
            else:
                # Existing cases can still be edited; a new one might not be runnable.
                session.error, session.can_add = answer.error, False
        cases = [session._cases[case_id] for case_id in session.rows()]
        session.columns = _columns(form, cases)
        if form is None:
            session._parameters = [c.name for c in session.columns if c.section == "parameters"]
            # No types to go by: a case holding a tolerance shows that its expectation needs one.
            session._tolerance = {
                ("return", "") if target == "return" else ("expected_globals", target)
                for case in cases
                for target in case["tolerances"]
            }
            if not analysis and not cases:
                # Nothing says what the inputs are; a case without them stops the unit's build.
                session.error, session.can_add = text_for("gui.cases.needs_analysis"), False
        return session

    def _take(self, view: dict[str, Any]) -> None:
        self._digest, self.comments = view["digest"], view["comments"]
        self._cases = {case["id"]: case for case in view["cases"]}

    def rows(self) -> list[str]:
        stored = [
            case_id
            for case_id, case in self._cases.items()
            if case["function"] == self.function
            and _posix(case["unit"]) == _posix(self.unit)
            and case_id not in self._removed
        ]
        return sorted(stored, key=_natural) + list(self._new)

    def _stored(self, case_id: str, column: Column) -> str:
        case = self._cases.get(self._new.get(case_id, case_id))
        if case is None:
            return ""
        if column.section == "return":
            value = case["return"]
        else:
            value = case[column.section].get(column.name)
        if isinstance(value, dict):
            return json.dumps(value, sort_keys=True)
        return value or ""

    def value(self, case_id: str, column: Column) -> str:
        key = (column.section, column.name)
        changes = self._changes.get(case_id, {})
        return changes[key] if key in changes else self._stored(case_id, column)

    def why_not(self, case_id: str, column: Column) -> str:
        """Why this cell cannot be changed, or ``""`` when it can."""
        if not column.editable:
            return column.why_not
        if (column.section, column.name) in self._tolerance:
            case = self._cases.get(self._new.get(case_id, case_id))
            target = column.name or "return"
            if case is None or target not in case["tolerances"]:
                return text_for("gui.cases.why.tolerance")
        return ""

    def set_value(self, case_id: str, column: Column, text: str) -> None:
        editable = column.editable and not self.why_not(case_id, column)
        if not editable or case_id not in self.rows():
            return
        if not text.strip():
            text = ""
        key = (column.section, column.name)
        changes = self._changes.setdefault(case_id, {})
        if text == self._stored(case_id, column):
            changes.pop(key, None)
        else:
            changes[key] = text
        if not changes:
            del self._changes[case_id]

    def _new_id(self) -> str:
        # Ids of removed cases are still in ``_cases``, so none is handed out before the save.
        return next_case_id(self.function, [*self._cases, *self._elsewhere, *self._new])

    def add(self) -> str:
        case_id = self._new_id()
        self._new[case_id] = ""
        return case_id

    def copy(self, case_id: str) -> str:
        new = self._new_id()
        # A copy of an unsaved case starts where that one started, with the same edits.
        self._new[new] = self._new.get(case_id, case_id)
        if case_id in self._changes:
            self._changes[new] = dict(self._changes[case_id])
        return new

    def remove(self, case_id: str) -> None:
        self._changes.pop(case_id, None)
        if self._new.pop(case_id, None) is None and case_id in self._cases:
            self._removed.add(case_id)

    def problems(self, case_id: str) -> list[str]:
        return [
            text_for("gui.cases.no_value", name=column.name)
            for column in self.columns
            if column.section == "parameters"
            and column.name in self._parameters
            and not self.value(case_id, column)
        ]

    @property
    def dirty(self) -> bool:
        return bool(self._changes or self._new or self._removed)

    def _edit(self, case_id: str) -> dict[str, Any]:
        # A copy keeps its source's spelling of the unit, which the save compares exactly.
        case = self._cases.get(case_id) or self._cases.get(self._new.get(case_id, ""))
        edit: dict[str, Any] = {
            "id": case_id,
            "unit": case["unit"] if case else self.unit,
            "function": self.function,
        }
        if self._new.get(case_id):
            edit["copy_of"] = self._new[case_id]
        for (section, name), text in self._changes.get(case_id, {}).items():
            if section == "return":
                edit["return"] = text or None
            else:
                edit.setdefault(section, {})[name] = text or None
        return edit

    def save(self, discard_comments: bool = False) -> str:
        """``""`` when saved (or nothing to save), else why not; every edit is then still here."""
        if not self.dirty:
            return ""
        ids = dict.fromkeys([*self._changes, *self._new])
        argv = [
            "test-case-save", "--root", self.root, "--file", self.file, "--digest", self._digest,
            "--edits", json.dumps([self._edit(case_id) for case_id in ids]),
        ]
        if self._removed:
            argv += ["--remove", json.dumps(sorted(self._removed))]
        if discard_comments:
            argv.append("--discard-comments")
        result = call(argv)
        if not result.ok or not result.data:
            return result.error
        self._take(result.data)
        self._changes, self._new, self._removed = {}, {}, set()
        return ""
