# implements: TOOL-STB-030 (by-value aggregate definitions without headers=)
"""By-value struct/union/enum and anonymous types are emitted or refused by name.

WP-GEN compile-check open finding 3: without ``headers=`` a by-value
aggregate had only a forward tag, and GCC refused the stub
(``conversion to incomplete type``). The stub generator now emits the full
definitions the model records — members, enumerators, anonymous aggregates
behind a typedef, in dependency order — and refuses by name what it cannot
define, never emitting C that does not compile.
"""

from __future__ import annotations

import pytest

from ectt.ana.model import EnumeratorModel, StructMemberModel, TypeModel
from ectt.gen import (
    FunctionSignature,
    UnsupportedByValueTypeError,
    generate_stubs,
)


def _sig(name: str, return_type: str, *parameters: tuple[str, str]) -> FunctionSignature:
    return FunctionSignature(name=name, return_type=return_type, parameters=parameters)


def _types() -> dict[str, TypeModel]:
    return {
        "type.builtin.int": TypeModel(kind="builtin", name="int"),
        "type.builtin.char": TypeModel(kind="builtin", name="char"),
        "type.struct.point": TypeModel(
            kind="struct",
            name="point",
            members=(StructMemberModel(name="x", type="ref:type.builtin.int"),),
        ),
        "type.struct.segment": TypeModel(
            kind="struct",
            name="segment",
            members=(
                StructMemberModel(name="a", type="ref:type.struct.point"),
                StructMemberModel(name="b", type="ref:type.struct.point"),
            ),
        ),
        "type.enum.mode": TypeModel(
            kind="enum",
            name="mode",
            enumerators=(EnumeratorModel(name="MODE_OFF", value=0), EnumeratorModel(name="MODE_ON", value=3)),
        ),
        "type.anon.label": TypeModel(
            kind="struct",
            members=(StructMemberModel(name="weight", type="ref:type.builtin.int"),),
        ),
        "type.label_t": TypeModel(kind="typedef", name="label_t", underlying_type="ref:type.anon.label"),
        "type.union.raw": TypeModel(
            kind="union",
            name="raw",
            members=(
                StructMemberModel(name="full", type="ref:type.builtin.int"),
                StructMemberModel(name="bytes", type="ref:type.array.4.char"),
            ),
        ),
        "type.array.4.char": TypeModel(kind="array", element_type="ref:type.builtin.char", size=4),
    }


def test_a_nested_by_value_struct_emits_definitions_inner_first() -> None:
    """verifies: TOOL-STB-030 — segment by value compiles, so point is defined first."""
    unit = generate_stubs(
        (_sig("measure", "int", ("struct segment", "s")),),
        types=_types(),
    )
    texts = list(unit.type_declarations)
    inner = next(i for i, t in enumerate(texts) if t.startswith("struct point {"))
    outer = next(i for i, t in enumerate(texts) if t.startswith("struct segment {"))
    assert inner < outer
    assert "struct point {\n  int x;\n};" in texts
    assert "struct segment {\n  struct point a;\n  struct point b;\n};" in texts


def test_a_union_and_an_enum_by_value_emit_their_definitions() -> None:
    """verifies: TOOL-STB-030"""
    unit = generate_stubs(
        (_sig("decode", "union raw", ("enum mode", "m")),),
        types=_types(),
    )
    assert "union raw {\n  int full;\n  char bytes[4];\n};" in unit.type_declarations
    assert "enum mode {\n  MODE_OFF = 0,\n  MODE_ON = 3\n};" in unit.type_declarations


def test_an_anonymous_aggregate_behind_a_typedef_gets_a_body() -> None:
    """verifies: TOOL-STB-030 — the typedef name binds the spelled body."""
    unit = generate_stubs(
        (_sig("weigh", "int", ("label_t", "tag")),),
        types=_types(),
    )
    assert "typedef struct {\n  int weight;\n} label_t;" in unit.type_declarations


def test_a_pointer_member_of_a_by_value_struct_stays_a_forward_tag() -> None:
    """verifies: TOOL-STB-030 — indirection never needs the definition."""
    types = _types()
    types["type.struct.config"] = TypeModel(
        kind="struct",
        name="config",
        members=(
            StructMemberModel(name="name", type="ref:type.ptr.const_char"),
            StructMemberModel(name="origin", type="ref:type.struct.point"),
        ),
    )
    types["type.ptr.const_char"] = TypeModel(kind="pointer", target="ref:type.builtin.char", is_const=True)
    unit = generate_stubs(
        (_sig("load", "int", ("struct config", "c")),),
        types=types,
    )
    texts = list(unit.type_declarations)
    assert "struct config {\n  const char * name;\n  struct point origin;\n};" in texts
    # The pointer member spelled from the graph; point char needs no tag.


def test_a_direct_anonymous_by_value_use_is_refused_by_name() -> None:
    """verifies: TOOL-STB-030 — a signature cannot spell an anonymous aggregate.

    A C spelling cannot name an anonymous type, so the realistic form is the
    model reference itself arriving as the signature's type string.
    """
    types = _types()
    types["type.anon.ghost"] = TypeModel(
        kind="struct", members=(StructMemberModel(name="x", type="ref:type.builtin.int"),)
    )
    with pytest.raises(UnsupportedByValueTypeError) as refused:
        generate_stubs(
            (_sig("take", "int", ("ref:type.anon.ghost", "g")),),
            types=types,
        )
    assert "anonymous struct" in str(refused.value)


def test_a_member_the_model_cannot_spell_refuses_the_outer_type() -> None:
    """verifies: TOOL-STB-030 — the outer type is named, nothing is emitted."""
    types = _types()
    types["type.anon.inner"] = TypeModel(
        kind="struct", members=(StructMemberModel(name="x", type="ref:type.builtin.int"),)
    )
    types["type.struct.outer"] = TypeModel(
        kind="struct",
        name="outer",
        members=(StructMemberModel(name="in", type="ref:type.anon.inner"),),
    )
    with pytest.raises(UnsupportedByValueTypeError) as refused:
        generate_stubs(
            (_sig("take", "int", ("struct outer", "o")),),
            types=types,
        )
    assert "struct outer" in str(refused.value)


def test_a_refusal_emits_nothing() -> None:
    """verifies: TOOL-STB-030 — the refusal happens before any text is built."""
    with pytest.raises(UnsupportedByValueTypeError):
        generate_stubs(
            (_sig("measure", "int", ("struct segment", "s")),),
            types={"type.struct.segment": TypeModel(kind="struct", name="segment")},
        )
