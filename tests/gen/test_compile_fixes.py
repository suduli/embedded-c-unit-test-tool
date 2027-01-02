"""Golden text for the generator bugs a real GCC 14 compile exposed (item A3).

The commands, the compiler output and the run results are recorded in
``docs/verification/WP-GEN-compile-check-analysis.md``. These tests pin the
corrected C text; they need no compiler.

Satisfies: TOOL-STB-020, TOOL-STB-030, TOOL-HAR-040, TOOL-HAR-060, TOOL-TCD-090.
"""

from __future__ import annotations

import pytest

from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    ParameterModel,
    ProvenanceModel,
    StructMemberModel,
    TypeModel,
)
from ectt.gen import (
    BackendRegistry,
    FunctionSignature,
    GenError,
    HarnessGenerator,
    StubbedCase,
    generate_programmable_stubs,
    generate_stubs,
    register_framework_builtins,
    render_framework_test,
    render_stub_output,
    spell_type,
    stub_with_user_region,
)
from ectt.tcm.datacases import StubSpec

TYPES = {
    "type.int": TypeModel(kind="builtin", name="int"),
    "type.char": TypeModel(kind="builtin", name="char"),
    "type.unsigned_short": TypeModel(kind="builtin", name="unsigned short"),
    "type.u16": TypeModel(kind="typedef", name="u16", underlying_type="ref:type.unsigned_short"),
    "type.a_id": TypeModel(kind="typedef", name="a_id", underlying_type="ref:type.u16"),
    "type.fn_ptr_1": TypeModel(
        kind="function_pointer",
        return_type="ref:type.int",
        parameters=(ParameterModel(name="", type="ref:type.int"), ParameterModel(name="", type="ref:type.int")),
    ),
    "type.compare_fn": TypeModel(kind="typedef", name="compare_fn", underlying_type="ref:type.fn_ptr_1"),
    "type.struct.point": TypeModel(
        kind="struct",
        name="point",
        members=(StructMemberModel(name="x", type="ref:type.int"), StructMemberModel(name="y", type="ref:type.int")),
    ),
    "type.union.raw": TypeModel(kind="union", name="raw", members=(StructMemberModel(name="word", type="ref:type.int"),)),
    "type.anon.struct.pair": TypeModel(
        kind="struct",
        members=(StructMemberModel(name="first", type="ref:type.int"), StructMemberModel(name="second", type="ref:type.int")),
    ),
    "type.pair_t": TypeModel(kind="typedef", name="pair_t", underlying_type="ref:type.anon.struct.pair"),
    "type.ptr.const_char": TypeModel(kind="pointer", target="ref:type.char", is_const=True),
    "type.ptr.ptr.const_char": TypeModel(kind="pointer", target="ref:type.ptr.const_char", is_const=True),
    "type.array.3.int": TypeModel(kind="array", element_type="ref:type.int", size=3),
    "type.array.2.array.3.int": TypeModel(kind="array", element_type="ref:type.array.3.int", size=2),
}


def _sig(name: str, return_type: str, *parameters: tuple[str, str]) -> FunctionSignature:
    return FunctionSignature(name, return_type, tuple(parameters))


# --- type spelling ----------------------------------------------------------------------


def test_nested_array_dimensions_keep_their_declared_order() -> None:
    """verifies: TOOL-HAR-040 - ``int g[2][3]`` is not redeclared as ``int g[3][2]``."""
    assert spell_type("ref:type.array.2.array.3.int", TYPES) == "int[2][3]"


def test_a_pointer_to_const_keeps_the_const() -> None:
    """verifies: TOOL-HAR-040 - ``const char *`` is not redeclared as ``char *``."""
    assert spell_type("ref:type.ptr.const_char", TYPES) == "const char *"
    assert spell_type("ref:type.ptr.ptr.const_char", TYPES) == "const char * const *"


def test_typedefs_are_spelled_in_c_in_dependency_order() -> None:
    """verifies: TOOL-STB-030 - no ``ref:`` id reaches the C text."""
    unit = generate_stubs(
        (_sig("f", "a_id", ("compare_fn", "compare")),),
        types=TYPES,
    )
    assert unit.type_declarations == (
        "typedef int (*compare_fn)(int, int);",
        "typedef unsigned short u16;",
        "typedef u16 a_id;",
    )
    assert "ref:" not in unit.source


def test_a_type_behind_a_pointer_is_declared() -> None:
    """verifies: TOOL-STB-030."""
    unit = generate_stubs((_sig("f", "void", ("const struct point *", "p"), ("u16 *", "out")),), types=TYPES)
    assert unit.type_declarations == (
        "typedef struct point point;",
        "typedef unsigned short u16;",
    )


# --- headers ----------------------------------------------------------------------------


def test_headers_replace_the_synthesised_declarations() -> None:
    """verifies: TOOL-STB-030 - by-value aggregates need the real declarations."""
    signatures = (_sig("f", "struct point", ("pair_t", "pair")),)
    plain = generate_stubs(signatures, types=TYPES, headers=("uut.h",))
    programmable = generate_programmable_stubs(signatures, types=TYPES, headers=("uut.h",))
    for text in (plain.source, programmable.source, programmable.header):
        assert '#include "uut.h"' in text
        assert "typedef struct point point;" not in text
    assert plain.type_declarations == programmable.type_declarations == ()
    assert '#include "uut.h"' in render_stub_output(signatures, types=TYPES, headers=("uut.h",))


@pytest.mark.parametrize("header", ['a"b.h', "a\nb.h", ""])
def test_a_header_name_that_would_break_the_include_is_refused(header: str) -> None:
    with pytest.raises(GenError) as caught:
        generate_stubs((_sig("f", "void"),), headers=(header,))
    assert caught.value.reason == "invalid_header"


# --- default returns and unused parameters ------------------------------------------------


def test_an_aggregate_default_return_is_a_compound_literal() -> None:
    """verifies: TOOL-STB-020 - ``(struct point)0`` is not C."""
    signatures = (
        _sig("by_tag", "struct point"),
        _sig("by_typedef", "pair_t"),
        _sig("by_union", "union raw"),
        _sig("pointer", "struct point *"),
        _sig("scalar", "u16"),
    )
    source = generate_stubs(signatures, types=TYPES).source
    assert "return (struct point){0};" in source
    assert "return (pair_t){0};" in source
    assert "return (union raw){0};" in source
    assert "return (struct point *)0;" in source
    assert "return (u16)0;" in source
    programmable = generate_programmable_stubs(signatures, types=TYPES).source
    assert "return (pair_t){0};" in programmable


def test_every_default_stub_form_marks_its_parameters_used() -> None:
    """verifies: TOOL-STB-010 - -Wunused-parameter is part of -Wextra."""
    signature = _sig("f", "void", ("int", "a"), ("int *", "b"))
    marks = "    (void)a;\n    (void)b;\n"
    assert marks in generate_stubs((signature,)).source
    assert marks in render_stub_output((signature,))
    region = stub_with_user_region(signature, "    *b = a;\n")
    assert marks + "/* ectt:stub-body: f begin */\n    *b = a;\n" in region
    fallback = generate_programmable_stubs((_sig("g", "void", ("int", "a"), ("...", "")),)).source
    assert "void g(int a, ...) {\n    (void)a;\n" in fallback


def test_a_non_void_user_region_stub_returns_a_default_after_the_region() -> None:
    """verifies: TOOL-STB-110 - an empty body is not ``-Werror=return-type``."""
    text = stub_with_user_region(_sig("f", "int"))
    assert "/* ectt:stub-body: f end */\n    return 0; /* ectt:stub: default value */\n}\n" in text
    assert "return" not in stub_with_user_region(_sig("g", "void"))


def test_stubs_with_no_programmable_function_leave_no_unused_helper() -> None:
    source = generate_programmable_stubs((_sig("g", "void", ("int", "a"), ("...", "")),)).source
    assert "ectt_stub_next_sequence" not in source


# --- harness and back-ends ----------------------------------------------------------------


def _model() -> AnalysisModel:
    return AnalysisModel(
        schema_version="1.6",
        provenance=ProvenanceModel(
            tool_version="test",
            front_end="libclang",
            generated_at="2026-11-29T00:00:00Z",
            inputs=(),
        ),
        units=(AnalysisUnit(path="uut.c", status="parsed", diagnostics=(), functions=(), types={}),),
        types={},
        capabilities={"cfg": False},
    )


def test_the_cmocka_hooks_mark_state_used() -> None:
    """verifies: TOOL-HAR-060."""
    registry = BackendRegistry()
    register_framework_builtins(registry)
    rendered = render_framework_test("cmocka", HarnessGenerator(_model()).generate(), registry)
    assert rendered.count("    (void)state;\n") == 2


def test_a_harness_with_cases_includes_the_stub_header_and_runs_them() -> None:
    """verifies: TOOL-TCD-090 - the case functions have a declared stub API and a caller."""
    signature = _sig("hal_tick", "void")
    cases = (StubbedCase("tc.one", (StubSpec(name="hal_tick", mode="default", expect_calls="1"),)),)
    source = HarnessGenerator(_model(), cases=cases, stub_signatures={"hal_tick": signature}).generate().source
    assert '/* ectt:uut-header end */\n#include "ectt_stubs.h"\n' in source
    assert (
        "void ectt_run_generated_cases(void);\n"
        "void ectt_run_generated_cases(void)\n"
        "{\n"
        "    ectt_register_generated_resets();\n"
        "    ectt_run_setup();\n"
        "    ectt_case_tc_one();\n"
        "    ectt_run_teardown();\n"
        "}\n"
    ) in source


def test_a_harness_without_cases_is_unchanged() -> None:
    source = HarnessGenerator(_model()).generate().source
    assert "ectt_stubs.h" not in source and "ectt_run_generated_cases" not in source
