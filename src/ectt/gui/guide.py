# implements: TOOL-UIX-030, TOOL-UIX-110, TOOL-UIX-170
"""The guided flow without Qt: what the form asks for, what each answer may be, and which paths have run.

What is asked follows from the C keywords of a declaration: a ``struct`` becomes its members, an ``enum`` a list of
names, ``unsigned char`` a number from 0 to 255, and what is ``const`` is not asked back.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.tcm.valueshape import COMPOSITE, Shape

__all__ = ["DONE", "MOST_FIELDS", "Field", "checked", "fields", "hint", "missing", "path_states", "path_text", "suggested"]

#: A value with more parts than this is shown as a tree: a page of boxes is no longer a form.
MOST_FIELDS = 24
#: The states of a path that leave nothing to do.
DONE = ("done", "shared")
_LOOPS = ("for", "while")


@dataclass(frozen=True)
class Field:
    """One box of the form: a whole value, or one member or element of it."""

    column: Column
    path: str
    label: str
    shape: Shape | None


def fields(session: CaseEditSession, case_id: str, column: Column) -> list[Field]:
    """The boxes for ``column``; more than ``MOST_FIELDS`` says it needs a tree."""
    shape = session.shape(case_id, column)
    name = column.name or text_for("gui.guide.result")
    if shape is None or shape["kind"] not in COMPOSITE:
        return [Field(column, "", name, shape)]
    found: list[Field] = []

    def visit(part: Shape, path: str) -> None:
        if len(found) > MOST_FIELDS:
            return
        if part["kind"] == "array":
            for index in range(min(part["length"], MOST_FIELDS + 1)):
                visit(part["element"], f"{path}[{index}]")
        elif part["kind"] in COMPOSITE:
            for member in part["members"]:
                visit(member, f"{path}.{member['name']}")
        else:
            found.append(Field(column, path, name + path, part))

    visit(shape, "")
    return found


def hint(shape: Shape | None) -> str:
    """What may be entered, in words."""
    if shape is None:
        return ""
    if shape["kind"] == "int":
        if shape["max"] >= 2**31 - 1:  # a range this long is not read; a value outside it is still refused
            return text_for("gui.guide.hint.large" if shape["min"] else "gui.guide.hint.large_unsigned")
        return text_for("gui.guide.hint.int", low=shape["min"], high=shape["max"])
    known = ("bool", "enum", "float")
    return text_for(f"gui.guide.hint.{shape['kind'] if shape['kind'] in known else 'other'}")


def missing(session: CaseEditSession) -> tuple[str, str]:
    """``(test, input)`` of the first input that no test may leave out, or two empty texts."""
    for case_id in session.rows():
        for column in session.columns:
            if column.section == "parameters" and column.editable and not (
                session.value(case_id, column) or session.leaves(case_id, column)
            ):
                return case_id, column.name
    return "", ""


def checked(session: CaseEditSession, case_id: str) -> int:
    """How many values the test compares after the call."""
    sections = ("return", "expected_globals", "expected_out_parameters")
    return sum(
        max(len(session.leaves(case_id, column)), bool(session.value(case_id, column)))
        for column in session.columns if column.section in sections
    )


def path_text(path: Mapping[str, Any]) -> str:
    """A path as the source spells it."""
    word, text = path["keyword"], path["text"]
    if word == "case":
        return f"case {text}:"
    if word == "default":
        return "default:"
    if word == "?:":
        return f"{text} ? … : …"
    return f"{word} ({text})" if text else word


def path_states(
    paths: Sequence[Mapping[str, Any]], end: int, rows: Sequence[tuple[int, int, str]], one_way: Collection[int] = ()
) -> list[str]:
    """For each path: ``unknown``, ``waiting``, ``partly``, ``done`` or ``shared`` (it has no code of its own).

    ``one_way`` holds the lines whose decision has not gone every way yet.

    Coverage is per line, and a label such as ``case X:`` has no count: the first counted line after it speaks for it.
    """
    status = {line: word for line, _count, word in rows if line <= end}
    if not status:
        return ["unknown"] * len(paths)
    states: list[str] = []
    for index, path in enumerate(paths):
        line = next((n for n in sorted(status) if n >= path["line"]), 0)
        word = status.get(line, "")
        following = paths[index + 1] if index + 1 < len(paths) else None
        label = path["keyword"] in ("case", "default", "else")
        if not word:
            states.append("unknown")
        elif word == "uncovered":
            states.append("waiting")
        elif label and following is not None and following["keyword"] in ("case", "default") and line >= following["line"]:
            states.append("shared")
        elif (word == "partial" or line in one_way) and not label:
            states.append("partly")
        else:
            states.append("done")
    return states


def suggested(functions: Sequence[dict[str, Any]], tested: set[tuple[str, str]]) -> dict[str, Any] | None:
    """The function to try next: one that can be called, has no test, and has the fewest paths and outside calls."""
    open_ones = [f for f in functions if not f["static"] and not f["main"] and (f["unit"], f["name"]) not in tested]
    return min(open_ones, key=lambda f: (len(f["calls_outside"]), len(f["paths"])), default=None)
