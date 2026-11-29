# implements: TOOL-HAR-040 (schema 1.7 qualifiers in generation)
"""Generation spells the model's top-level const/volatile on globals and parameters.

The WP-GEN compile-check finding: the harness declared ``extern int g_limit;``
for a ``const int g_limit;`` definition and GCC refused the conflicting
qualifiers. The extern declaration now spells the record's top-level
qualifiers; pointer bases take the qualifier after the star.
"""

from __future__ import annotations

from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    FunctionModel,
    GlobalVariableModel,
    ParameterModel,
    ProvenanceModel,
    SourceLocation,
    TypeModel,
)
from ectt.gen.globals import (
    MECHANISM_EXTERN_DECLARATION,
    apply_top_level_qualifiers,
    render_global_exposure_block,
    resolve_global_exposures,
)
from ectt.gen.harness import UNRESOLVED_TYPE_MARKER, HarnessGenerator

QUALIFIED = "extern const int g_limit;"
CONST_POINTER = "extern int * const g_lock;"
POINTER_TO_CONST = "extern const int * g_buf;"
BOTH = "extern const volatile u16 g_status;"


def _types() -> dict[str, TypeModel]:
    return {
        "type.builtin.int": TypeModel(kind="builtin", name="int"),
        "type.builtin.u16": TypeModel(kind="typedef", name="u16"),
    }


def _variable(name: str, type_ref: str, **flags: bool) -> GlobalVariableModel:
    return GlobalVariableModel(
        name=name, type=type_ref, has_initializer=False, storage_class="none", **flags
    )


def _unit(variables: tuple[GlobalVariableModel, ...]) -> AnalysisUnit:
    return AnalysisUnit(path="qualified.c", status="parsed", global_variables=variables)


def _expose(variables: tuple[GlobalVariableModel, ...]):
    return resolve_global_exposures(_unit(variables), _types())


def test_qualifier_spelling_rules() -> None:
    """verifies: TOOL-HAR-040"""
    assert apply_top_level_qualifiers("int", False, False) == "int"
    assert apply_top_level_qualifiers("int", True, False) == "const int"
    assert apply_top_level_qualifiers("u16", False, True) == "volatile u16"
    assert apply_top_level_qualifiers("u16", True, True) == "const volatile u16"
    assert apply_top_level_qualifiers("int *", True, False) == "int * const"
    assert apply_top_level_qualifiers("int *", True, True) == "int * const volatile"


def test_a_const_global_extern_declares_the_qualifier() -> None:
    """verifies: TOOL-HAR-040 — the WP-GEN finding, fixed."""
    exposures = _expose((_variable("g_limit", "ref:type.builtin.int", is_const=True),))
    assert exposures[0].declaration == QUALIFIED
    assert exposures[0].c_type == "const int"
    assert QUALIFIED in render_global_exposure_block(exposures)


def test_a_const_pointer_takes_its_qualifier_after_the_star() -> None:
    """verifies: TOOL-HAR-040 — ``const int *`` would change the meaning."""
    types = _types()
    types["type.ptr.builtin.int"] = TypeModel(
        kind="pointer", target="ref:type.builtin.int", underlying_type="int *"
    )
    exposures = resolve_global_exposures(
        _unit((_variable("g_lock", "ref:type.ptr.builtin.int", is_const=True),)), types
    )
    assert exposures[0].declaration == CONST_POINTER
    assert exposures[0].c_type == "int * const"


def test_a_pointer_to_const_spells_the_pointee_from_the_graph() -> None:
    """verifies: TOOL-HAR-040 — the graph's pointee const and no top-level flag."""
    types = _types()
    types["type.ptr.const_builtin.int"] = TypeModel(
        kind="pointer", target="ref:type.builtin.int", underlying_type="const int *", is_const=True
    )
    exposures = resolve_global_exposures(
        _unit((_variable("g_buf", "ref:type.ptr.const_builtin.int"),)), types
    )
    assert exposures[0].declaration == POINTER_TO_CONST


def test_a_const_volatile_typedef_global_spells_both() -> None:
    """verifies: TOOL-HAR-040"""
    exposures = _expose(
        (_variable("g_status", "ref:type.builtin.u16", is_const=True, is_volatile=True),)
    )
    assert exposures[0].declaration == BOTH
    assert exposures[0].mechanism == MECHANISM_EXTERN_DECLARATION


def test_a_static_variable_record_carries_the_qualified_type() -> None:
    """verifies: TOOL-HAR-040 — the source-inclusion record is truthful too."""
    exposures = resolve_global_exposures(
        _unit(
            (GlobalVariableModel(name="s_count", type="ref:type.builtin.int", has_initializer=False,
                                 storage_class="static", is_const=True),)
        ),
        _types(),
    )
    assert exposures[0].c_type == "const int"
    assert exposures[0].declaration is None


def test_a_const_parameter_is_spelled_in_the_harness() -> None:
    """verifies: TOOL-HAR-010 — the exposed signature keeps the qualifier.

    Pointer-typed parameters are out of scope here: pointer type-graph entries
    carry no spelling, so those parameters render the unresolved marker (a
    pre-existing generation gap recorded in the ledger, not a qualifier issue).
    """
    model = AnalysisModel(
        provenance=ProvenanceModel(tool_version="0.1.0", front_end="fixture", generated_at="2026-11-29T00:00:00Z"),
        units=(
            AnalysisUnit(
                path="qualified.c",
                status="parsed",
                functions=(
                    FunctionModel(
                        name="use",
                        linkage="external",
                        storage_class="none",
                        location=SourceLocation(file="qualified.c", line=1),
                        return_type="ref:type.builtin.int",
                        parameters=(
                            ParameterModel(name="a", type="ref:type.builtin.int", direction="in", is_const=True),
                            ParameterModel(name="b", type="ref:type.builtin.u16", direction="in", is_volatile=True),
                        ),
                    ),
                ),
            ),
        ),
        types={
            "type.builtin.int": TypeModel(kind="builtin", name="int"),
            "type.builtin.u16": TypeModel(kind="typedef", name="u16"),
        },
    )
    source = HarnessGenerator(model).generate().source
    assert "int use(const int a, volatile u16 b)" in source


def test_an_unresolved_parameter_keeps_the_marker_without_qualifiers() -> None:
    """verifies: TOOL-HAR-010 — never guessed onto an unresolvable type."""
    model = AnalysisModel(
        provenance=ProvenanceModel(tool_version="0.1.0", front_end="fixture", generated_at="2026-11-29T00:00:00Z"),
        units=(
            AnalysisUnit(
                path="qualified.c",
                status="parsed",
                functions=(
                    FunctionModel(
                        name="use",
                        linkage="external",
                        storage_class="none",
                        location=SourceLocation(file="qualified.c", line=1),
                        return_type="ref:type.builtin.int",
                        parameters=(
                            ParameterModel(name="a", type="ref:type.ghost", direction="in", is_const=True),
                        ),
                    ),
                ),
            ),
        ),
        types={"type.builtin.int": TypeModel(kind="builtin", name="int")},
    )
    source = HarnessGenerator(model).generate().source
    assert f"{UNRESOLVED_TYPE_MARKER}(ref:type.ghost) a" in source
    assert "const" not in source.split("use(")[1].split(")")[0]
