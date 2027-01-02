"""Tests for the WP-GEN-06 stub generation core.

Verifies: TOOL-STB-010, TOOL-STB-020, TOOL-STB-030.
"""

from __future__ import annotations

import pytest

from ectt.ana.model import EnumeratorModel, StructMemberModel, TypeModel
from ectt.gen import (
    STUB_MARKER,
    DuplicateStubError,
    FunctionSignature,
    GenError,
    UnsupportedByValueTypeError,
    generate_stubs,
)


def _sig(
    name: str,
    *,
    return_type: str = "int",
    parameters: tuple[tuple[str, str], ...] = (),
) -> FunctionSignature:
    return FunctionSignature(name=name, return_type=return_type, parameters=parameters)


def test_stub_for_every_external_function() -> None:
    """verifies: TOOL-STB-010"""
    unit = generate_stubs((_sig("memset"), _sig("driver_write")))
    assert [stub.signature.name for stub in unit.stubs] == ["driver_write", "memset"]
    assert len(unit.stubs) == 2


def test_empty_external_list_yields_empty_unit() -> None:
    """verifies: TOOL-STB-010"""
    unit = generate_stubs(())
    assert unit.stubs == ()
    assert unit.source  # header still emitted


def test_duplicate_stub_name_is_named_error() -> None:
    """verifies: TOOL-STB-010"""
    with pytest.raises(DuplicateStubError):
        generate_stubs((_sig("memset"), _sig("memset")))


def test_stub_signature_identical_to_replaced_function() -> None:
    """verifies: TOOL-STB-020"""
    signature = _sig(
        "hal_transfer",
        return_type="unsigned",
        parameters=(("const char *", "buffer"), ("unsigned", "length")),
    )
    unit = generate_stubs((signature,))
    assert unit.signature_texts() == ("unsigned hal_transfer(const char * buffer, unsigned length)",)
    assert "unsigned hal_transfer(const char * buffer, unsigned length)" in unit.stubs[0].c_text
    assert "void hal_transfer(void)" not in unit.source


def test_void_stub_renders_void_parameter_list() -> None:
    """verifies: TOOL-STB-020"""
    unit = generate_stubs((_sig("kick_watchdog", return_type="void"),))
    assert "void kick_watchdog(void)" in unit.source


def test_stub_bodies_carry_marker_and_default_return() -> None:
    """verifies: TOOL-STB-010"""
    unit = generate_stubs(
        (
            _sig("read_reg", return_type="int", parameters=(("unsigned", "addr"),)),
            _sig("kick", return_type="void"),
        )
    )
    assert unit.source.count(STUB_MARKER) == 2
    by_name = {stub.signature.name: stub.c_text for stub in unit.stubs}
    assert "return 0;" in by_name["read_reg"]
    assert "return;" in by_name["kick"]


def test_pointer_and_float_returns_get_cast_defaults() -> None:
    """verifies: TOOL-STB-030"""
    unit = generate_stubs(
        (
            _sig("get_buffer", return_type="void *"),
            _sig("get_ratio", return_type="float"),
        )
    )
    assert "return (void *)0;" in unit.source
    assert "return 0.0f;" in unit.source


def test_struct_type_declarations_collected() -> None:
    """verifies: TOOL-STB-030 — by-value uses get definitions, pointer uses the tag."""
    types = {
        "type.builtin.int": TypeModel(kind="builtin", name="int"),
        "type.struct.Frame": TypeModel(
            kind="struct",
            name="Frame",
            members=(StructMemberModel(name="depth", type="ref:type.builtin.int"),),
        ),
        "type.enum.State": TypeModel(
            kind="enum",
            name="State",
            enumerators=(EnumeratorModel(name="STATE_IDLE", value=0), EnumeratorModel(name="STATE_RUN", value=1)),
        ),
    }
    unit = generate_stubs(
        (
            _sig(
                "push_frame",
                return_type="void",
                parameters=(("struct Frame", "frame"),),
            ),
            _sig("get_state", return_type="enum State"),
            _sig("len_of", return_type="unsigned", parameters=(("const char *", "s"),)),
        ),
        types=types,
    )
    assert "typedef struct Frame Frame;" in unit.type_declarations
    # By-value uses are backed by the definitions recorded in the model, in
    # dependency order (definition before its typedef tag).
    assert "struct Frame {\n  int depth;\n};" in unit.type_declarations
    assert "enum State {\n  STATE_IDLE = 0,\n  STATE_RUN = 1\n};" in unit.type_declarations
    definition_index = next(
        i for i, text in enumerate(unit.type_declarations) if text.startswith("struct Frame {")
    )
    typedef_index = unit.type_declarations.index("typedef struct Frame Frame;")
    assert definition_index < typedef_index
    # enum return handled via cast default; enum typedef emitted only when
    # the ref resolves through the type graph.
    assert "return (enum State)0;" in unit.source


def test_a_pointer_use_of_an_incomplete_struct_stays_a_forward_tag() -> None:
    """verifies: TOOL-STB-030 — incomplete types compile through pointers."""
    types = {"type.struct.Frame": TypeModel(kind="struct", name="Frame")}
    unit = generate_stubs(
        (_sig("hold", return_type="void", parameters=(("struct Frame *", "frame"),)),),
        types=types,
    )
    assert unit.type_declarations == ("typedef struct Frame Frame;",)


def test_a_by_value_use_of_an_incomplete_type_is_refused_by_name() -> None:
    """verifies: TOOL-STB-030 — never C that does not compile."""
    types = {"type.struct.Frame": TypeModel(kind="struct", name="Frame")}
    with pytest.raises(UnsupportedByValueTypeError) as refused:
        generate_stubs(
            (_sig("push_frame", return_type="void", parameters=(("struct Frame", "frame"),)),),
            types=types,
        )
    assert "struct Frame" in str(refused.value)
    assert refused.value.reason == "unsupported_by_value_type"


def test_every_unsupported_type_is_named_once_sorted() -> None:
    """verifies: TOOL-STB-030 — fail closed, report every reason, each once."""
    types = {
        "type.struct.Frame": TypeModel(kind="struct", name="Frame"),
        "type.struct.Point": TypeModel(kind="struct", name="Point"),
    }
    with pytest.raises(UnsupportedByValueTypeError) as refused:
        generate_stubs(
            (
                _sig("a", return_type="void", parameters=(("struct Frame", "f"), ("struct Point", "p"))),
                _sig("b", return_type="void", parameters=(("struct Frame", "f"),)),
            ),
            types=types,
        )
    message = str(refused.value)
    assert "struct Frame" in message and "struct Point" in message
    assert message.index("struct Frame") < message.index("struct Point")


def test_builtin_and_pointer_types_need_no_declarations() -> None:
    """verifies: TOOL-STB-030"""
    unit = generate_stubs(
        (
            _sig("f", return_type="int", parameters=(("const char *", "s"),)),
        ),
        types={"type.int": TypeModel(kind="builtin", name="int")},
    )
    assert unit.type_declarations == ()


def test_output_is_deterministic() -> None:
    """verifies: TOOL-STB-010"""
    signatures = (_sig("memset"), _sig("alpha"), _sig("zulu"))
    first = generate_stubs(signatures)
    second = generate_stubs(signatures)
    assert first.source == second.source
    assert [s.signature.name for s in first.stubs] == ["alpha", "memset", "zulu"]


def test_malformed_signature_is_named_error() -> None:
    """verifies: TOOL-STB-020"""
    with pytest.raises(GenError):
        FunctionSignature(name="", return_type="int")
    with pytest.raises(GenError):
        FunctionSignature(name="x", return_type="int", parameters=(("int", "  "),))


def test_only_a_member_that_needs_a_typedef_adds_a_declaration() -> None:
    """A struct-pointer member keeps the output as it was; a ``uint8_t *`` one declares ``uint8_t``."""
    types = {
        "type.builtin.unsigned char": TypeModel(kind="builtin", name="unsigned char"),
        "type.uint8_t": TypeModel(kind="typedef", name="uint8_t", underlying_type="ref:type.builtin.unsigned char"),
        "type.pointer.uint8_t": TypeModel(kind="pointer", target="ref:type.uint8_t"),
        "type.struct.other": TypeModel(kind="struct", name="other"),
        "type.pointer.other": TypeModel(kind="pointer", target="ref:type.struct.other"),
        "type.struct.node": TypeModel(
            kind="struct", name="node", members=(StructMemberModel(name="next", type="ref:type.pointer.other"),)
        ),
        "type.struct.buffer": TypeModel(
            kind="struct", name="buffer", members=(StructMemberModel(name="data", type="ref:type.pointer.uint8_t"),)
        ),
    }

    def declarations(by_value: str) -> tuple[str, ...]:
        signature = FunctionSignature(name="hal", return_type="void", parameters=((by_value, "value"),))
        return generate_stubs((signature,), types=types).type_declarations

    assert not [line for line in declarations("struct node") if "other other" in line]
    assert "typedef unsigned char uint8_t;" in declarations("struct buffer")


@pytest.mark.parametrize("c_type", ["cfg_t", "const cfg_t *", "bool", "struct Frame", "enum State"])
def test_a_type_the_model_does_not_record_is_refused_by_name(c_type: str) -> None:
    """verifies: TOOL-STB-030 — a typedef name is unknown to C even behind a pointer (#583)."""
    with pytest.raises(UnsupportedByValueTypeError, match="not in the analysis model"):
        generate_stubs((_sig("f", return_type="void", parameters=((c_type, "p"),)),), types={})


@pytest.mark.parametrize(
    "c_type",
    [
        "unsigned char", "unsigned long long", "long double", "void *", "const char *const",
        "struct Frame *", "const union U *const", "enum State *", "register int",
        "unsigned __int128", "_Complex double", "_Float16", "int (*)(int)", "...",
    ],
)
def test_a_type_c_knows_without_a_declaration_is_not_refused(c_type: str) -> None:
    """verifies: TOOL-STB-030 — builtins and pointers to a tag need nothing from the model (#583)."""
    generate_stubs((_sig("f", return_type="void", parameters=((c_type, "p"),)),), types={})
