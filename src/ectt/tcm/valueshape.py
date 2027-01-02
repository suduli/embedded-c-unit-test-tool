# implements: TOOL-UIX-160, TOOL-UIX-170
"""The shape of a C type as a tree of values, and whether a text may be entered for a leaf.

A shape is plain JSON, so ``test-case-form`` can hand it to the editor and the
generator can walk the same one. Leaves are reached by the path syntax of
``ectt.tcm.nested`` (``.member`` and ``[i]``). Pointers are leaves: their value
is a C expression.

Satisfies: TOOL-UIX-160, TOOL-UIX-170.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from ectt.ana.model import TypeModel
from ectt.core.text import message as text_for

__all__ = ["COMPOSITE", "leaf_shape", "shape_of", "value_problem"]

Shape = dict[str, Any]

COMPOSITE = ("struct", "union", "array")

# The widest each type is on a target ECTT builds for, so no valid value is refused;
# the generated harness still checks that the input holds the value it was given.
_BITS = {
    "char": 8, "signed char": 8, "unsigned char": 8, "short": 16, "unsigned short": 16,
    "int": 32, "unsigned int": 32, "long": 64, "unsigned long": 64,
    "long long": 64, "unsigned long long": 64,
}

_INTEGER = re.compile(r"^([+-]?)\s*(0[xX][0-9a-fA-F]+|0[bB][01]+|0[0-7]*|[1-9][0-9]*)[uUlL]{0,3}$")
_FLOATING = re.compile(
    r"^[+-]?\s*((\d+\.\d*|\.\d+)([eE][+-]?\d+)?|\d+[eE][+-]?\d+|0[xX][0-9a-fA-F.]+[pP][+-]?\d+)[fFlL]?$"
)
#: A token that starts like a number, which therefore has to be one, its signed exponent with it.
_NUMBER_TOKEN = re.compile(
    r"(?<![\w.])(?:0[xX][0-9a-fA-F.]*(?:[pP][+-]?\d+)?|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)[\w.]*"
)


def shape_of(type_ref: str, types: Mapping[str, TypeModel], name: str = "") -> Shape:
    """The value tree of ``type_ref``; ``kind`` "unsupported" says it cannot be entered."""
    return _shape(type_ref, types, name, ())


def _unsupported(name: str) -> Shape:
    return {"kind": "unsupported", "type": name or "?"}


def _builtin(name: str, spelled: str) -> Shape:
    if name in ("_Bool", "bool"):
        return {"kind": "bool", "type": spelled}
    if name in ("float", "double"):
        return {"kind": "float", "type": spelled}
    bits = _BITS.get(name)
    if bits is None:
        return {"kind": "other", "type": spelled}
    low, high = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    if name.startswith("unsigned"):
        low, high = 0, (1 << bits) - 1
    elif name == "char":  # signed or unsigned, as the target says
        high = (1 << bits) - 1
    return {"kind": "int", "type": spelled, "min": low, "max": high}


def _shape(ref: str, types: Mapping[str, TypeModel], alias: str, seen: tuple[str, ...]) -> Shape:
    key = ref.removeprefix("ref:")
    model = types.get(key)
    if model is None or key in seen:
        return _unsupported(alias)
    trail = (*seen, key)
    if model.kind == "typedef":
        if not model.underlying_type:
            return _unsupported(alias or model.name or "")
        # The outermost typedef name is how the declaration spells it.
        return _shape(model.underlying_type, types, alias or model.name or "", trail)
    if model.kind == "builtin":
        return _builtin(model.name or "", alias or model.name or "")
    if model.kind in ("pointer", "function_pointer"):
        return {"kind": "pointer", "type": alias or "pointer"}
    if model.kind == "enum":
        # An enumeration with no name at all is an int to the generator, which has to class it.
        spelled = alias or (f"enum {model.name}" if model.name else "int")
        values = {e.name: e.value for e in model.enumerators}
        return {"kind": "enum", "type": spelled, "names": [e.name for e in model.enumerators], "values": values}
    if model.kind == "array":
        if model.element_type is None or not model.size:
            return _unsupported(alias)
        element = _shape(model.element_type, types, "", trail)
        spelled = alias or f"{element['type']}[{model.size}]"
        return {"kind": "array", "type": spelled, "length": model.size, "element": element}
    if model.kind not in ("struct", "union"):
        return _unsupported(alias)
    members: list[Shape] = []
    for member in model.members:
        # shortcut: an unnamed member (bit padding, C11 anonymous struct or union) is not
        # offered; promote its fields when a project needs them.
        if not member.name:
            continue
        inner = _shape(member.type, types, "", trail)
        if member.bit_width and inner["kind"] == "int":
            if inner["min"] < 0:
                inner = {**inner, "min": -(1 << (member.bit_width - 1)), "max": (1 << (member.bit_width - 1)) - 1}
            else:
                inner = {**inner, "max": (1 << member.bit_width) - 1}
        members.append({**inner, "name": member.name})
    spelled = alias or (f"{model.kind} {model.name}" if model.name else model.kind)
    return {"kind": model.kind, "type": spelled, "members": members} if members else _unsupported(spelled)


def leaf_shape(shape: Shape, steps: Sequence[str | int]) -> Shape | None:
    """The shape at ``steps`` (member names and array indices), or None when there is none."""
    for step in steps:
        if isinstance(step, int):
            if shape["kind"] != "array" or not 0 <= step < shape["length"]:
                return None
            shape = shape["element"]
        else:
            found = next((m for m in shape.get("members", ()) if m["name"] == step), None)
            if found is None:
                return None
            shape = found
    return shape


def _integer(text: str) -> int | None:
    match = _INTEGER.match(text)
    if match is None:
        return None
    sign, digits = match.groups()
    base = 8 if len(digits) > 1 and digits[0] == "0" and digits[1] not in "xXbB" else 0
    return int(sign + digits, base)


def value_problem(shape: Shape, text: str) -> str:
    """Why ``text`` cannot be a value of this leaf, or "". A name or expression is the compiler's to judge."""
    text = text.strip()
    kind = shape["kind"]
    if not text or kind in ("pointer", "other", "unsupported"):
        return ""
    refuse = text_for("gui.values.not_a_value", value=text, type=shape["type"])
    if kind == "enum":
        number = _integer(text)
        return "" if text in shape["names"] or number in shape["values"].values() else refuse
    if any(token in text for token in (";", "{", "}", "#", '"')):
        return refuse
    if kind == "float":
        numbers = _NUMBER_TOKEN.findall(text)
        good = _FLOATING.match(text) or all(_integer(n) is not None or _FLOATING.match(n) for n in numbers)
        return "" if good else refuse
    number = _integer(text)
    if number is None:
        if _FLOATING.match(text) or any(_integer(n) is None for n in _NUMBER_TOKEN.findall(text)):
            return refuse
        return ""
    low, high = (0, 1) if kind == "bool" else (shape["min"], shape["max"])
    if low <= number <= high:
        return ""
    return text_for("gui.values.out_of_range", value=text, type=shape["type"], low=low, high=high)
