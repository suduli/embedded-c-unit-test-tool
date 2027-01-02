# implements: TOOL-UIX-150, TOOL-UIX-160, TOOL-UIX-170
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
from ectt.tcm.errors import ValueParseError
from ectt.tcm.nested import parse_expected_path
from ectt.tcm.valueshape import (
    COMPOSITE,
    MOST_ELEMENTS,
    element_count,
    leaf_shape,
    sized_shape,
    value_problem,
)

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
    shape: dict[str, Any] | None = field(default=None, compare=False)  # from the analysis

    @property
    def composite(self) -> bool:
        return self.shape is not None and self.shape["kind"] in COMPOSITE

    @property
    def counted(self) -> bool:
        """A pointer parameter that takes a number of elements, or what is expected of one."""
        return self.shape is not None and self.shape["kind"] == "pointer" and "element" in self.shape


def _column(
    section: str, name: str, type_name: str = "", editable: bool = True, why: str = "",
    shape: dict[str, Any] | None = None,
) -> Column:
    title = text_for(f"gui.cases.column.{_TITLES[section]}", name=name)
    if type_name:
        title = text_for("gui.cases.typed", title=title, type=type_name)
    reason = text_for(f"gui.cases.why.{why}") if why in _REASONS else why
    return Column(section, name, title, editable, reason, shape)


def _split(key: str) -> tuple[str, tuple[str | int, ...]]:
    try:
        path = parse_expected_path(key)
    except ValueParseError:
        return key, ()
    return path.root, path.steps


_REASONS = ("nested", "composite", "return", "unknown", "structured", "const_output")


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
            _column("parameters", p["name"], p["type"], p["usable"], "" if p["usable"] else "structured", p.get("shape"))
            for p in form["parameters"]
        ]
        columns += [
            _column("globals", g["name"], g["type"], g["input"], "" if g["input"] else g["why_not"], g.get("shape"))
            for g in form["globals"]
        ]
        if form["return"]:
            comparable = form["return_comparable"]
            columns.append(
                _column("return", "", form["return"], comparable, "" if comparable else "return", form.get("return_shape"))
            )
        columns += [
            _column(
                "expected_globals", g["name"], g["type"], g["expected"], "" if g["expected"] else g["why_not"], g.get("shape")
            )
            for g in form["globals"]
        ]
        held = {_split(name)[0] for case in cases for name in case["expected_out_parameters"]}
        columns += [
            _column(
                "expected_out_parameters", p["name"], p["type"], p["output"], "" if p["output"] else "const_output", p["shape"]
            )
            for p in form["parameters"]
            if p["output"] or (p["name"] in held and "element" in p["shape"])
        ]
    known = {(c.section, c.name) for c in columns}
    trees = {(c.section, c.name) for c in columns if c.composite or c.counted}
    composite = any(isinstance(case["return"], dict) for case in cases)
    for section in _TITLES:
        if section == "return":
            names = [""] if any(case["return"] is not None for case in cases) else []
        else:
            names = sorted({name for case in cases for name in case[section]})
        for name in names:
            if (section, name) in known or (section, _split(name)[0]) in trees:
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
    #: What the unit's harness stubs, from the analysis; None without it.
    dependencies: list[dict[str, Any]] | None = None
    other_files: list[str] = field(default_factory=list)  # more files holding cases of the unit
    _digest: str = ""
    _cases: dict[str, dict[str, Any]] = field(default_factory=dict)  # every case of the file
    _elsewhere: list[str] = field(default_factory=list)
    _parameters: list[str] = field(default_factory=list)
    _changes: dict[str, dict[tuple[str, str], str]] = field(default_factory=dict)
    _new: dict[str, str] = field(default_factory=dict)  # new id to the case it copies, or ""
    _removed: set[str] = field(default_factory=set)
    _robust: set[str] = field(default_factory=set)  # new cases that supply invalid input
    _tolerance: set[tuple[str, str]] = field(default_factory=set)  # expectations that need one
    #: Values a smaller count dropped since the last save, given back when the count grows again.
    _dropped: dict[str, dict[tuple[str, str], str]] = field(default_factory=dict)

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
                session.dependencies = form["stubs"]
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

    def shape(self, case_id: str, column: Column) -> dict[str, Any] | None:
        """The column's shape in this case: a pointer parameter with a count is an array."""
        if column.shape is None or not column.counted:
            return column.shape
        count = element_count(self._given(case_id, column)) or 0
        return sized_shape(column.shape, count) if 0 < count <= MOST_ELEMENTS else column.shape

    def _given(self, case_id: str, column: Column) -> str:
        """What the cell of the parameter holds: a count, a C expression or nothing."""
        return self.value(case_id, Column("parameters", column.name, ""))

    def _stored_path(self, case_id: str, column: Column, path: str) -> str:
        """``path``, or "" where the file holds ``out[0]`` as plain ``out``, as the CSV import writes it."""
        if path != "[0]" or column.section != "expected_out_parameters" or column.shape is None or not column.counted:
            return path
        case = self._cases.get(self._new.get(case_id, case_id))
        held = case[column.section] if case else {}
        scalar = column.shape["element"]["kind"] not in COMPOSITE
        return "" if scalar and column.name in held and column.name + path not in held else path

    def _stored(self, case_id: str, column: Column, path: str = "") -> str:
        case = self._cases.get(self._new.get(case_id, case_id))
        if case is None:
            return ""
        if column.section in ("return", "call_order"):
            value = case[column.section]
        else:
            value = case[column.section].get(column.name + path)
        if isinstance(value, dict) or (isinstance(value, list) and value):
            return json.dumps(value, sort_keys=True)
        return value or ""

    def value(self, case_id: str, column: Column, path: str = "") -> str:
        """The value of the column, or of the member or element ``path`` below it."""
        path = self._stored_path(case_id, column, path)
        key = (column.section, column.name + path)
        changes = self._changes.get(case_id, {})
        return changes[key] if key in changes else self._stored(case_id, column, path)

    def leaves(self, case_id: str, column: Column) -> dict[str, str]:
        """Every given member or element of a structured column, by its path below it."""
        case = self._cases.get(self._new.get(case_id, case_id))
        names = set(case[column.section]) if case and column.section != "return" else set()
        names |= {name for section, name in self._changes.get(case_id, {}) if section == column.section}
        found = {}
        if self._stored_path(case_id, column, "[0]") == "":
            names.add(column.name + "[0]")
        for name in sorted(names, key=_natural):
            root, steps = _split(name)
            if root == column.name and steps:
                path = name[len(root):]
                if value := self.value(case_id, column, path):
                    found[path] = value
        return found

    def why_not(self, case_id: str, column: Column, path: str = "") -> str:
        """Why this cell cannot be changed, or ``""`` when it can."""
        if not column.editable:
            return column.why_not
        shape = self.shape(case_id, column)
        output = column.section == "expected_out_parameters"
        # An array parameter given whole points to something the harness does not know either.
        unsized = (column.counted and shape == column.shape) or (output and column.composite and self._given(case_id, column))
        if unsized and (path or output):
            return text_for("gui.cases.why.no_elements", name=column.name)
        if path and shape is not None:
            leaf = leaf_shape(shape, _split(column.name + path)[1])
            if leaf is None or (column.section != "parameters" and leaf["kind"] in ("pointer", "other", "unsupported")):
                return text_for("gui.cases.why.leaf")
        if self.needs_tolerance(case_id, column, path) and not self.tolerance(case_id, column, path):
            return text_for("gui.cases.why.tolerance")
        return ""

    def needs_tolerance(self, case_id: str, column: Column, path: str = "") -> bool:
        """Whether this expected value is a fraction, which is only ever compared within a tolerance."""
        shape = self.shape(case_id, column)
        if path and shape is not None:
            leaf = leaf_shape(shape, _split(column.name + path)[1])
            return (leaf is not None and leaf["kind"] == "float"
                    and column.section in ("expected_globals", "expected_out_parameters"))
        return (column.section, column.name) in self._tolerance

    def _tolerance_of(self, case_id: str, column: Column, path: str) -> Column:
        return Column("tolerances", column.name + self._stored_path(case_id, column, path) or "return", "")

    def tolerance(self, case_id: str, column: Column, path: str = "") -> str:
        """How far off the expected value may be; "" when nothing says so."""
        return self.value(case_id, self._tolerance_of(case_id, column, path))

    def set_tolerance(self, case_id: str, column: Column, text: str, path: str = "") -> None:
        if case_id in self.rows():
            self._change(case_id, self._tolerance_of(case_id, column, path), "", text.strip())

    def set_value(self, case_id: str, column: Column, text: str, path: str = "") -> str:
        """Hold the edit; ``""`` when held, else why the text cannot be a value of the type."""
        refusal = self.why_not(case_id, column, path)
        if refusal or case_id not in self.rows():
            return refusal
        if not text.strip():
            text = ""
        steps = _split(column.name + path)[1] if path else ()
        shape = self.shape(case_id, column)
        leaf = None if shape is None else leaf_shape(shape, steps)
        fresh = text != self.value(case_id, column, path)  # what is stored is not judged again
        if fresh and leaf is not None and leaf["kind"] not in COMPOSITE and (problem := value_problem(leaf, text)):
            return text_for("gui.values.refused", name=column.name + path, problem=problem)
        if fresh and not path and column.section == "parameters" and (column.counted or (column.composite and text)):
            count = element_count(text) or 0 if column.counted else 0
            if count > MOST_ELEMENTS:
                return text_for("gui.values.too_many", name=column.name, most=MOST_ELEMENTS)
            if not count and text.lstrip().startswith("["):
                problem = text_for("gui.values.not_a_value", value=text, type=column.shape["type"] if column.shape else "")
                return text_for("gui.values.refused", name=column.name, problem=problem)
            if count:
                text = f"[{count}]"
            self._drop_elements(case_id, column, count)
        if text and path and shape is not None:
            self._leave_one_member(case_id, column, shape, steps)
            if column.composite and column.section == "parameters":
                # A parameter is given whole or member by member, never both.
                self._change(case_id, column, "", "")
            if column.section == "expected_out_parameters" and self._stored_path(case_id, column, "[0]"):
                # A plain ``out`` beside ``out[0]``, or for a structured value, is no expectation.
                self._change(case_id, column, "", "")
        self._change(case_id, column, self._stored_path(case_id, column, path), text)
        if column.counted and column.section == "parameters" and not path:
            self._give_back(case_id, column, element_count(text) or 0)
        return ""

    def _drop_elements(self, case_id: str, column: Column, count: int) -> None:
        """Blank what is given and expected of the parameter's elements from ``count`` on."""
        for section in ("parameters", "expected_out_parameters"):
            below = Column(section, column.name, "", shape=column.shape)
            for path in self.leaves(case_id, below):
                step = _split(column.name + path)[1][0]
                if not isinstance(step, int) or step >= count:
                    self._drop(case_id, below, self._stored_path(case_id, below, path))
        if not count:
            self._drop(case_id, Column("expected_out_parameters", column.name, ""), "")

    def _drop(self, case_id: str, column: Column, path: str) -> None:
        if value := self.value(case_id, column, path):
            self._dropped.setdefault(case_id, {})[column.section, column.name + path] = value
            self._change(case_id, column, path, "")

    def _give_back(self, case_id: str, column: Column, count: int) -> None:
        dropped = self._dropped.get(case_id, {})
        for section, name in list(dropped):
            root, steps = _split(name)
            first = steps[0] if steps else 0  # a plain ``out`` is ``out[0]``
            if root == column.name and isinstance(first, int) and first < count:
                self._change(case_id, Column(section, name, ""), "", dropped.pop((section, name)))

    def _leave_one_member(
        self, case_id: str, column: Column, whole: dict[str, Any], steps: tuple[str | int, ...]
    ) -> None:
        """A union holds one member: giving one drops the others."""
        prefix = ""
        for depth, step in enumerate(steps):
            shape = leaf_shape(whole, steps[:depth])
            if shape is not None and shape["kind"] == "union":
                for other in self.leaves(case_id, column):
                    rest = other[len(prefix):]
                    if other.startswith(prefix + ".") and _split("u" + rest)[1][0] != step:
                        self._change(case_id, column, other, "")
            prefix += f"[{step}]" if isinstance(step, int) else f".{step}"

    def _change(self, case_id: str, column: Column, path: str, text: str) -> None:
        key = (column.section, column.name + path)
        changes = self._changes.setdefault(case_id, {})
        if text == self._stored(case_id, column, path):
            changes.pop(key, None)
        else:
            changes[key] = text
        if not changes:
            del self._changes[case_id]

    def _new_id(self) -> str:
        # Ids of removed cases are still in ``_cases``, so none is handed out before the save.
        return next_case_id(self.function, [*self._cases, *self._elsewhere, *self._new])

    def stub_names(self, case_id: str) -> list[str]:
        """The dependencies the case says something about."""
        case = self._cases.get(self._new.get(case_id, case_id))
        names = set(case["stub_specs"]) if case else set()
        names |= {name for section, name in self._changes.get(case_id, {}) if section == "stub_specs"}
        return sorted(name for name in names if self.stub_spec(case_id, name))

    def stub_spec(self, case_id: str, name: str) -> dict[str, Any] | None:
        """The case's setting of one dependency, as the ``.tests`` file holds it."""
        text = self.value(case_id, Column("stub_specs", name, ""))
        return json.loads(text) if text else None

    def set_stub(self, case_id: str, name: str, spec: dict[str, Any] | None) -> None:
        if case_id in self.rows():
            text = json.dumps(spec, sort_keys=True) if spec else ""
            self._change(case_id, Column("stub_specs", name, ""), "", text)

    def call_order(self, case_id: str) -> list[str]:
        """The stubbed calls the case expects, in order."""
        text = self.value(case_id, Column("call_order", "", ""))
        return json.loads(text) if text else []

    def set_call_order(self, case_id: str, names: list[str]) -> None:
        if case_id in self.rows():
            self._change(case_id, Column("call_order", "", ""), "", json.dumps(names) if names else "")

    def add(self) -> str:
        case_id = self._new_id()
        self._new[case_id] = ""
        return case_id

    def copy(self, case_id: str) -> str:
        new = self._new_id()
        if case_id in self._robust:
            self._robust.add(new)
        # A copy of an unsaved case starts where that one started, with the same edits.
        self._new[new] = self._new.get(case_id, case_id)
        if case_id in self._changes:
            self._changes[new] = dict(self._changes[case_id])
        return new

    def mark_robust(self, case_id: str) -> None:
        if case_id in self._new:
            self._robust.add(case_id)

    def clear_expected(self, case_id: str) -> None:
        """Blank every expected value, also one that no column lets a person edit."""
        case = self._cases.get(self._new.get(case_id, case_id))
        for section in ("expected_globals", "expected_out_parameters"):
            names = set(case[section]) if case else set()
            names |= {name for changed, name in self._changes.get(case_id, {}) if changed == section}
            for name in sorted(names):
                self._change(case_id, Column(section, "", ""), name, "")
        self._change(case_id, Column("return", "", ""), "", "")

    def remove(self, case_id: str) -> None:
        self._changes.pop(case_id, None)
        self._dropped.pop(case_id, None)
        self._robust.discard(case_id)
        if self._new.pop(case_id, None) is None and case_id in self._cases:
            self._removed.add(case_id)

    def problems(self, case_id: str) -> list[str]:
        return [
            text_for("gui.cases.no_value", name=column.name)
            for column in self.columns
            if column.section == "parameters"
            and column.name in self._parameters
            and not self.value(case_id, column)
            and not (column.composite and self.leaves(case_id, column))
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
        if case_id in self._robust:
            edit["robustness"] = True
        for (section, name), text in self._changes.get(case_id, {}).items():
            if section == "return":
                edit["return"] = text or None
            elif section == "call_order":
                edit["call_order"] = json.loads(text) if text else []
            elif section == "stub_specs":
                edit.setdefault("stubs", {})[name] = json.loads(text) if text else None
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
        self._changes, self._new, self._removed, self._robust, self._dropped = {}, {}, set(), set(), {}
        return ""
