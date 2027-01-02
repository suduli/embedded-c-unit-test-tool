# implements: TOOL-PAR-050 (top-level qualifiers, schema 1.7)
"""Top-level const/volatile for globals and parameters (schema 1.7).

The WP-GEN compile-check finding: ``const int g_limit;`` collapsed to ``int``
in the model, so the harness emitted ``extern int g_limit;`` and GCC refused
it. The declaration's own top-level qualifiers now ride on the model records
(the type builder strips qualifiers from shared type-graph nodes, so the
declaration owns them); a pointer-to-const keeps none — its pointee const
stays in the type graph.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ectt.ana.errors import AnalysisModelError
from ectt.ana.frontend import parse
from ectt.ana.interface import extract
from ectt.ana.persist import SCHEMA_VERSION_CURRENT, read_analysis_model

SOURCE = """\
typedef unsigned short u16;
const int g_limit;
volatile u16 g_status;
const volatile int g_both;
const int *g_ptr_to_const;
int * const g_const_ptr;
const unsigned char g_buf[8];
int use(const int a, volatile u16 b, const int *p, int * const q) {
    return a + (int)b + *p + *q;
}
"""


@pytest.fixture()
def unit(tmp_path: Path):
    source = tmp_path / "qualified.c"
    source.write_text(SOURCE, encoding="utf-8")
    return extract(parse(source, args=["-std=c11"]), working_directory=tmp_path)


def _by_name(unit) -> dict[str, Any]:
    return {variable.name: variable for variable in unit.global_variables}


def test_a_const_global_records_is_const(unit) -> None:
    """verifies: TOOL-PAR-050"""
    g = _by_name(unit)["g_limit"]
    assert g.is_const and not g.is_volatile


def test_a_volatile_global_records_is_volatile(unit) -> None:
    """verifies: TOOL-PAR-050"""
    g = _by_name(unit)["g_status"]
    assert g.is_volatile and not g.is_const


def test_a_const_volatile_global_records_both(unit) -> None:
    """verifies: TOOL-PAR-050"""
    g = _by_name(unit)["g_both"]
    assert g.is_const and g.is_volatile


def test_pointer_to_const_is_not_top_level_const_the_pointee_is(unit) -> None:
    """verifies: TOOL-PAR-050 — the graph carries the pointee const, the record none."""
    g = _by_name(unit)["g_ptr_to_const"]
    assert not g.is_const and not g.is_volatile
    pointee = unit.types[g.type.removeprefix("ref:")]
    assert pointee.kind == "pointer" and pointee.is_const


def test_a_const_pointer_records_top_level_const(unit) -> None:
    """verifies: TOOL-PAR-050"""
    g = _by_name(unit)["g_const_ptr"]
    assert g.is_const and not g.is_volatile


def test_an_array_of_const_records_the_element_qualifier(unit) -> None:
    """verifies: TOOL-PAR-050 — a qualifier in an array declarator qualifies the
    elements, and the record carries it so the extern spelling matches."""
    g = _by_name(unit)["g_buf"]
    assert g.is_const and not g.is_volatile


def test_the_type_graph_holds_qualifier_free_nodes(unit) -> None:
    """verifies: TOOL-PAR-040 — shared graph nodes never carry declaration qualifiers.

    The builder strips top-level const AND volatile from builtin spellings;
    a `const volatile int` declaration resolves to the plain `int` node with
    the qualifiers on the record. (GCC caught the residue as a duplicate
    specifier when both spellings met in one translation unit.)
    """
    builtins = [model.name for model in unit.types.values() if model.kind == "builtin"]
    assert builtins, "the unit's builtin nodes exist"
    assert "int" in builtins
    assert not any(
        "const" in name or "volatile" in name for name in builtins
    )


def test_parameters_record_their_declared_qualifiers(unit) -> None:
    """verifies: TOOL-PAR-050 — const by value, volatile, pointer-to-const, const pointer."""
    fn = next(f for f in unit.functions if f.name == "use")
    by_name = {p.name: p for p in fn.parameters}
    assert by_name["a"].is_const and not by_name["a"].is_volatile
    assert by_name["b"].is_volatile and not by_name["b"].is_const
    assert not by_name["p"].is_const and not by_name["p"].is_volatile
    assert by_name["q"].is_const and not by_name["q"].is_volatile


def test_the_model_round_trips_the_qualifiers(tmp_path: Path, unit) -> None:
    """verifies: TOOL-PAR-110"""
    from dataclasses import replace

    from ectt.ana.persist import assemble_analysis_model
    from ectt.core.determinism import FixedClock

    model = assemble_analysis_model(
        [replace(unit, path="qualified.c")],
        source_root=tmp_path,
        clock=FixedClock("2026-11-29T00:00:00Z"),
    )
    assert model.schema_version == SCHEMA_VERSION_CURRENT == "1.10"
    reloaded = read_analysis_model(json.loads(model.to_json()))
    limits = {g.name: g for g in reloaded.units[0].global_variables}
    assert limits["g_limit"].is_const and limits["g_both"].is_volatile
    fn = next(f for f in reloaded.units[0].functions if f.name == "use")
    assert {p.name for p in fn.parameters if p.is_const} == {"a", "q"}


def _base_doc(schema_version: str = "1.7") -> dict[str, Any]:
    return {
        "schema_version": schema_version,
        "provenance": {"tool_version": "0.1.0", "front_end": "libclang 18.1.8", "generated_at": "...", "inputs": []},
        "units": [
            {
                "path": "src/adc.c",
                "status": "parsed",
                "diagnostics": [],
                "functions": [
                    {
                        "name": "adc",
                        "linkage": "external",
                        "storage_class": "none",
                        "location": {"file": "src/adc.c", "line": 1},
                        "return_type": "ref:type.builtin.int",
                        "parameters": [
                            {"name": "a", "type": "ref:type.builtin.int", "direction": "in", "is_const": True},
                        ],
                        "globals": [],
                        "calls": [],
                    }
                ],
                "cfg": None,
                "unsupported_constructs": [],
                "global_variables": [
                    {
                        "name": "g_limit",
                        "type": "ref:type.builtin.int",
                        "has_initializer": False,
                        "storage_class": "none",
                        "is_const": True,
                    }
                ],
            }
        ],
        "types": {"type.builtin.int": {"kind": "builtin", "name": "int"}},
        "capabilities": {"cfg": False},
        "decision_inventory": {"status": "not_extracted"},
    }


def test_a_1_6_document_without_the_fields_still_reads() -> None:
    """verifies: TOOL-PAR-110 — older documents keep their defaults."""
    doc = _base_doc("1.6")
    for variable in doc["units"][0]["global_variables"]:
        variable.pop("is_const", None)
        for parameter in doc["units"][0]["functions"][0]["parameters"]:
            parameter.pop("is_const", None)
    model = read_analysis_model(doc)
    assert model.units[0].global_variables[0].is_const is False
    assert model.units[0].functions[0].parameters[0].is_const is False


def test_a_1_7_document_may_omit_the_fields() -> None:
    """verifies: TOOL-PAR-110 — the qualifiers are optional, not required."""
    doc = _base_doc("1.7")
    doc["units"][0]["global_variables"][0].pop("is_const")
    doc["units"][0]["functions"][0]["parameters"][0].pop("is_const")
    model = read_analysis_model(doc)
    assert model.units[0].global_variables[0].is_const is False


def test_a_non_boolean_global_qualifier_is_refused() -> None:
    """verifies: TOOL-PAR-110 — fail-closed, never interpreted."""
    doc = _base_doc("1.7")
    doc["units"][0]["global_variables"][0]["is_const"] = "yes"
    with pytest.raises(AnalysisModelError) as refused:
        read_analysis_model(doc)
    assert refused.value.reason == "invalid_qualifier_field"


def test_a_non_boolean_parameter_qualifier_is_refused() -> None:
    """verifies: TOOL-PAR-110 — fail-closed, never interpreted."""
    doc = _base_doc("1.7")
    doc["units"][0]["functions"][0]["parameters"][0]["is_volatile"] = 5
    with pytest.raises(AnalysisModelError) as refused:
        read_analysis_model(doc)
    assert refused.value.reason == "invalid_qualifier_field"


def test_the_qualifier_gate_applies_only_from_1_7() -> None:
    """verifies: TOOL-PAR-110 — a 1.6 document with unknown fields ignores them."""
    doc = _base_doc("1.6")
    doc["units"][0]["global_variables"][0]["is_const"] = "yes"
    model = read_analysis_model(doc)
    # The documented minor-bump rule: a newer minor is read ignoring unknown
    # fields; from_dict's documented bool coercion applies.
    assert model.units[0].global_variables[0].is_const is True
