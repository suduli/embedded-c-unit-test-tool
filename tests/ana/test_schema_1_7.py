# verifies: TOOL-PAR-050, TOOL-PAR-100, TOOL-PAR-110, DSN-ANA-070
"""Schema 1.7: top-level ``const``/``volatile`` of global and file-static variables.

The two flags record the qualifiers written on the variable's own declaration
(on the elements, for an array). A qualifier carried by a typedef stays with the
typedef name, and a pointee's qualifier is part of the pointer type, so neither
sets a flag. Additive: a pre-1.7 document reads with both flags False.
"""

from __future__ import annotations

import copy
import json
from importlib import resources
from typing import Any

import jsonschema
import pytest

from ectt.ana.errors import AnalysisModelError
from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.model import GlobalVariableModel
from ectt.ana.persist import (
    SCHEMA_VERSION_CURRENT,
    assemble_analysis_model,
    read_analysis_model,
)
from ectt.core.determinism import FixedClock

TYPEDEFS = (
    "typedef unsigned short u16;\n"
    "typedef const int cint_t;\n"
    "typedef volatile u16 vu16;\n"
    "typedef char *str_t;\n"
    "typedef int arr3[3];\n"
    "struct s { int v; };\n"
)

# declaration, name, is_const, is_volatile
CASES = (
    ("int g_plain;", "g_plain", False, False),
    ("const int g_ci = 1;", "g_ci", True, False),
    ("volatile int g_vi;", "g_vi", False, True),
    ("volatile u16 g_vu;", "g_vu", False, True),
    ("const volatile unsigned int g_cvu;", "g_cvu", True, True),
    ("const int g_ca[2][3] = {{0}};", "g_ca", True, False),
    ("volatile u16 g_va[4];", "g_va", False, True),
    ("const struct s g_cs = {1};", "g_cs", True, False),
    ("int * const g_pc = 0;", "g_pc", True, False),
    ("int * volatile g_pv;", "g_pv", False, True),
    ("const char * const g_cpc = 0;", "g_cpc", True, False),
    ("volatile int *g_ptv;", "g_ptv", False, False),
    ("const char *g_ptc;", "g_ptc", False, False),
    ("int * const g_parr[2] = {0, 0};", "g_parr", True, False),
    ("cint_t g_td = 1;", "g_td", False, False),
    ("vu16 g_tdv;", "g_tdv", False, False),
    ("volatile cint_t g_vtd = 2;", "g_vtd", False, True),
    ("const arr3 g_carr = {0};", "g_carr", True, False),
    ("const str_t g_cstr = 0;", "g_cstr", True, False),
    ("static const int s_ci = 1;", "s_ci", True, False),
    ("extern volatile int e_vi;", "e_vi", False, True),
)


def _source(*declarations: str) -> bytes:
    return (TYPEDEFS + "\n".join(declarations) + "\n").encode()


def _parsed(code: bytes) -> Any:
    return parse("probe.c", args=["-std=c11"], unsaved_files=[("probe.c", code)])


def _doc(*declarations: str) -> dict[str, Any]:
    model = assemble_analysis_model(
        [_parsed(_source(*declarations))],
        clock=FixedClock("2026-11-29T00:00:00Z"),
        tool_version="test",
        input_digests={"probe.c": "0" * 64},
    )
    return model.to_dict()


def _schema(version: str) -> dict[str, Any]:
    name = f"analysis-model-{version}.schema.json"
    return json.loads(resources.files("ectt.ana.schema").joinpath(name).read_text(encoding="utf-8"))


def _errors(schema: dict[str, Any], doc: dict[str, Any]) -> list[str]:
    return [error.message for error in jsonschema.Draft202012Validator(schema).iter_errors(doc)]


def _globals_by_name(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["name"]: entry for entry in doc["units"][0]["global_variables"]}


@pytest.fixture(scope="module")
def recorded() -> dict[str, GlobalVariableModel]:
    unit = extract_interfaces(_parsed(_source(*(case[0] for case in CASES))))
    return {variable.name: variable for variable in unit.global_variables}


@pytest.mark.parametrize(("declaration", "name", "is_const", "is_volatile"), CASES, ids=[c[1] for c in CASES])
def test_extraction_records_the_declared_qualifiers(
    recorded: dict[str, GlobalVariableModel],
    declaration: str,
    name: str,
    is_const: bool,
    is_volatile: bool,
) -> None:
    variable = recorded[name]
    assert (variable.is_const, variable.is_volatile) == (is_const, is_volatile), declaration


def test_unqualified_variables_omit_both_keys() -> None:
    entry = _globals_by_name(_doc("int g_plain;"))["g_plain"]
    assert "is_const" not in entry and "is_volatile" not in entry


def test_flags_survive_a_round_trip() -> None:
    doc = _doc("const volatile int g_cv;")
    assert doc["schema_version"] == SCHEMA_VERSION_CURRENT == "1.7"
    (variable,) = read_analysis_model(doc).units[0].global_variables
    assert (variable.is_const, variable.is_volatile) == (True, True)
    assert _globals_by_name(read_analysis_model(doc).to_dict())["g_cv"] == _globals_by_name(doc)["g_cv"]


def test_a_1_6_document_reads_with_both_flags_false() -> None:
    doc = _doc("int g_plain;")
    doc["schema_version"] = "1.6"
    (variable,) = read_analysis_model(doc).units[0].global_variables
    assert (variable.is_const, variable.is_volatile) == (False, False)


@pytest.mark.parametrize("key", ["is_const", "is_volatile"])
@pytest.mark.parametrize("value", ["yes", 1, None])
def test_reader_rejects_a_non_boolean_qualifier(key: str, value: object) -> None:
    doc = _doc("int g_plain;")
    doc["units"][0]["global_variables"][0][key] = value
    with pytest.raises(AnalysisModelError) as caught:
        read_analysis_model(doc)
    assert caught.value.reason == "invalid_global_variable_record"


def test_a_qualified_model_validates_against_the_1_7_schema() -> None:
    doc = _doc("const int g_ci = 1;", "volatile u16 g_vu;")
    schema = _schema("1.7")
    assert schema["$id"] == "urn:ectt:schema:analysis-model:1.7"
    assert not _errors(schema, doc)
    properties = schema["properties"]["units"]["items"]["properties"]["global_variables"]["items"]["properties"]
    assert properties["is_const"]["type"] == "boolean"
    assert properties["is_volatile"]["type"] == "boolean"
    broken = copy.deepcopy(doc)
    broken["units"][0]["global_variables"][0]["is_const"] = "yes"
    assert _errors(schema, broken)


def test_the_bump_is_additive_over_1_6() -> None:
    doc = _doc("const int g_ci = 1;", "volatile u16 g_vu;")
    for entry in doc["units"][0]["global_variables"]:
        entry.pop("is_const", None)
        entry.pop("is_volatile", None)
    assert not _errors(_schema("1.6"), doc)
