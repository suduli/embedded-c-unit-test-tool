"""What a pointer parameter points to, as the editor and the generator see it. verifies: TOOL-UIX-160, TOOL-TCD-040"""

from __future__ import annotations

import pytest

from ectt.ana.model import StructMemberModel, TypeModel
from ectt.tcm.valueshape import element_count, parameter_shape, sized_shape

TYPES = {
    "int": TypeModel("builtin", "int"),
    "void": TypeModel("builtin", "void"),
    "cfg": TypeModel("struct", "Cfg", members=(StructMemberModel("gain", "ref:int"),)),
    "opaque": TypeModel("struct", "Opaque"),
    "ptr.int": TypeModel("pointer", target="ref:int"),
    "ptr.const_cfg": TypeModel("pointer", target="ref:cfg", is_const=True),
    "ptr.void": TypeModel("pointer", target="ref:void"),
    "ptr.opaque": TypeModel("pointer", target="ref:opaque"),
    "ptr.ptr": TypeModel("pointer", target="ref:ptr.int"),
    "IntPtr": TypeModel("typedef", "IntPtr", underlying_type="ref:ptr.int"),
    "open": TypeModel("array", element_type="ref:int"),
    "four": TypeModel("array", element_type="ref:int", size=4),
}


@pytest.mark.parametrize("ref, element, output", [
    ("ptr.int", "int", True), ("IntPtr", "int", True), ("open", "int", True), ("ptr.const_cfg", "struct", False),
])
def test_a_pointer_says_what_it_points_to(ref: str, element: str, output: bool) -> None:
    shape = parameter_shape(f"ref:{ref}", TYPES)
    assert (shape["kind"], shape["element"]["kind"], shape["output"]) == ("pointer", element, output)


@pytest.mark.parametrize("ref", ["ptr.void", "ptr.opaque", "ptr.ptr"])
def test_a_pointee_that_cannot_be_entered_leaves_an_expression(ref: str) -> None:
    shape = parameter_shape(f"ref:{ref}", TYPES)
    assert shape["kind"] == "pointer" and "element" not in shape and not shape["output"]


def test_a_sized_array_is_an_output_and_a_scalar_is_not() -> None:
    assert parameter_shape("ref:four", TYPES)["output"] is True
    assert parameter_shape("ref:int", TYPES)["output"] is False


@pytest.mark.parametrize("text, count", [
    ("[8]", 8), (" [ 1 ] ", 1), ("[0]", None), ("[x]", None), ("NULL", None), ("a[3]", None), ("[8]x", None), ("", None),
])
def test_a_count_is_told_from_an_expression(text: str, count: int | None) -> None:
    assert element_count(text) == count


def test_a_counted_pointer_is_an_array() -> None:
    shape = sized_shape(parameter_shape("ref:ptr.const_cfg", TYPES), 2)
    assert (shape["kind"], shape["length"], shape["element"]["members"][0]["name"]) == ("array", 2, "gain")
