# implements: TOOL-HAR-040
"""Pointer, array and function-pointer parameter spelling in the harness (A2).

Pointer-typed parameters used to render the unresolved marker. They are now
spelled from the type graph; an array parameter decays to a pointer; a raw
function-pointer type that the ``type name`` form cannot express is refused
by name. The compiled result is recorded in
``docs/verification/WP-GEN-compile-check-analysis.md``.

Verifies: TOOL-HAR-040.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.ana.frontend import ClangFrontend
from ectt.ana.interface import extract_interfaces
from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    FunctionModel,
    ParameterModel,
    ProvenanceModel,
    SourceLocation,
    TypeModel,
)
from ectt.ana.persist import assemble_analysis_model
from ectt.core.determinism import FixedClock
from ectt.gen import GenError, HarnessGenerator
from ectt.gen.harness import UNRESOLVED_TYPE_MARKER

TYPES = {
    "type.int": TypeModel(kind="builtin", name="int"),
    "type.char": TypeModel(kind="builtin", name="char"),
    "type.struct.point": TypeModel(kind="struct", name="point", members=()),
    "type.cmp_fn": TypeModel(kind="typedef", name="cmp_fn", underlying_type="ref:type.fn_raw"),
    "type.fn_raw": TypeModel(
        kind="function_pointer",
        return_type="ref:type.int",
        parameters=(ParameterModel(name="", type="ref:type.int"),),
    ),
    "type.ptr.int": TypeModel(kind="pointer", target="ref:type.int", is_const=False),
    "type.ptr.const_char": TypeModel(kind="pointer", target="ref:type.char", is_const=True),
    "type.ptr.char": TypeModel(kind="pointer", target="ref:type.char", is_const=False),
    "type.ptr.ptr.char": TypeModel(kind="pointer", target="ref:type.ptr.char", is_const=False),
    "type.ptr.struct.point": TypeModel(kind="pointer", target="ref:type.struct.point", is_const=False),
    "type.ptr.fn_raw": TypeModel(kind="pointer", target="ref:type.fn_raw", is_const=False),
    "type.ptr.ptr.fn_raw": TypeModel(kind="pointer", target="ref:type.ptr.fn_raw", is_const=False),
    "type.array.incomplete.int": TypeModel(kind="array", element_type="ref:type.int", size=None),
    "type.array.incomplete.fn_raw": TypeModel(kind="array", element_type="ref:type.fn_raw", size=None),
    "type.array.incomplete.ghost": TypeModel(kind="array", element_type="ref:type.ghost", size=None),
}


def _model(*functions: FunctionModel) -> AnalysisModel:
    unit = AnalysisUnit(path="uut.c", status="parsed", functions=functions)
    return AnalysisModel(
        provenance=ProvenanceModel("0.1.0", "fixture", "fixture"),
        units=(unit,),
        types=dict(TYPES),
    )


def _function(name: str, return_type: str, *parameters: ParameterModel) -> FunctionModel:
    return FunctionModel(name, "external", "none", SourceLocation("uut.c", 1), return_type, parameters=parameters)


def _spelled_parameters(model: AnalysisModel) -> dict[str, str]:
    """Map each exposed function to its ``exposes:`` comment body."""
    harness = HarnessGenerator(model, uut_path="uut.c").generate()
    lines = [line for line in harness.source.splitlines() if line.startswith("/* exposes: ")]
    return {line.split("(")[0].split()[-1]: line for line in lines}


def test_pointer_to_base_and_to_struct_are_spelled() -> None:
    """verifies: TOOL-HAR-040 - ``int *`` and ``struct point *`` are not the marker."""
    model = _model(
        _function("p_base", "ref:type.int", ParameterModel(name="v", type="ref:type.ptr.int")),
        _function("p_struct", "ref:type.int", ParameterModel(name="pt", type="ref:type.ptr.struct.point")),
    )
    text = _spelled_parameters(model)
    assert "int * v" in text["p_base"]
    assert "struct point * pt" in text["p_struct"]
    assert UNRESOLVED_TYPE_MARKER not in "".join(text.values())


def test_const_forms_keep_the_qualifier() -> None:
    """verifies: TOOL-HAR-040 - ``const char *`` and ``int *const`` keep their const."""
    model = _model(
        _function("p_const", "ref:type.int", ParameterModel(name="s", type="ref:type.ptr.const_char")),
        _function(
            "p_const_ptr",
            "ref:type.int",
            ParameterModel(name="q", type="ref:type.ptr.int", is_const=True),
        ),
    )
    text = _spelled_parameters(model)
    assert "const char * s" in text["p_const"]
    assert "int * const q" in text["p_const_ptr"]


def test_pointer_to_pointer_is_spelled_with_both_stars() -> None:
    """verifies: TOOL-HAR-040 - ``char **argv`` spells both levels."""
    model = _model(
        _function("p_ptrptr", "ref:type.int", ParameterModel(name="argv", type="ref:type.ptr.ptr.char")),
    )
    assert "char * * argv" in _spelled_parameters(model)["p_ptrptr"]


def test_array_parameter_decays_to_a_pointer_to_its_element() -> None:
    """verifies: TOOL-HAR-040 - ``int a[]`` is ``int *a``, as C adjusts the parameter."""
    model = _model(
        _function("p_array", "ref:type.int", ParameterModel(name="a", type="ref:type.array.incomplete.int")),
    )
    assert "int * a" in _spelled_parameters(model)["p_array"]


def test_typedef_of_a_function_pointer_is_spelled_by_name() -> None:
    """verifies: TOOL-HAR-040 - a typedef'd function pointer is not refused."""
    model = _model(
        _function("p_typedef_fn", "ref:type.int", ParameterModel(name="f", type="ref:type.cmp_fn")),
    )
    assert "cmp_fn f" in _spelled_parameters(model)["p_typedef_fn"]


def test_raw_function_pointer_parameter_is_refused_by_name() -> None:
    """verifies: TOOL-HAR-040 - ``int (*cb)(int)`` cannot be spelled; refused, not guessed."""
    model = _model(
        _function("p_fnptr", "ref:type.int", ParameterModel(name="cb", type="ref:type.fn_raw")),
    )
    with pytest.raises(GenError) as info:
        HarnessGenerator(model, uut_path="uut.c").generate()
    assert info.value.reason == "unspellable_function_pointer"
    assert "cb" in str(info.value)


def test_pointer_to_raw_function_pointer_is_refused_by_name() -> None:
    """verifies: TOOL-HAR-040 - ``int (**pp)(int)`` is refused the same way."""
    model = _model(
        _function("p_fnptr_ptr", "ref:type.int", ParameterModel(name="pp", type="ref:type.ptr.ptr.fn_raw")),
    )
    with pytest.raises(GenError) as info:
        HarnessGenerator(model, uut_path="uut.c").generate()
    assert info.value.reason == "unspellable_function_pointer"


def test_array_of_raw_function_pointers_is_refused_by_name() -> None:
    """verifies: TOOL-HAR-040 - an array of raw function pointers decays to one; refused."""
    model = _model(
        _function(
            "p_fnarr",
            "ref:type.int",
            ParameterModel(name="tbl", type="ref:type.array.incomplete.fn_raw"),
        ),
    )
    with pytest.raises(GenError) as info:
        HarnessGenerator(model, uut_path="uut.c").generate()
    assert info.value.reason == "unspellable_function_pointer"


def test_unrecorded_element_type_keeps_the_marker_not_a_guess() -> None:
    """verifies: TOOL-HAR-040 - an array of an unknown type is the marker, never a guessed spelling."""
    model = _model(
        _function("p_ghost", "ref:type.int", ParameterModel(name="g", type="ref:type.array.incomplete.ghost")),
    )
    harness = HarnessGenerator(model, uut_path="uut.c").generate()
    assert f"{UNRESOLVED_TYPE_MARKER}(ref:type.array.incomplete.ghost) g" in harness.source


def test_real_extraction_spells_pointer_parameters(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - libclang output for real pointer parameters is spelled."""
    src = tmp_path / "uut.c"
    src.write_text(
        "struct point { int x; int y; };\n"
        "int p_base(int *v) { return v ? *v : 0; }\n"
        "int p_struct(struct point *pt) { return pt ? pt->x : 0; }\n"
        "int p_const(const char *s) { return s ? s[0] : 0; }\n"
        "int p_ptrptr(char **argv) { return argv ? 1 : 0; }\n"
        "int p_array(int a[]) { return a ? a[0] : 0; }\n",
        encoding="utf-8",
    )
    tu = ClangFrontend().parse(src, args=["-std=c99"], working_directory=tmp_path)
    assert tu.status == "parsed"
    unit = extract_interfaces(tu, working_directory=tmp_path)
    model = assemble_analysis_model([unit], clock=FixedClock("2026-12-05T00:00:00Z"), source_root=tmp_path)
    text = _spelled_parameters(model)
    assert "int * v" in text["p_base"]
    assert "struct point * pt" in text["p_struct"]
    assert "const char * s" in text["p_const"]
    assert "char * * argv" in text["p_ptrptr"]
    assert "int * a" in text["p_array"]
    assert UNRESOLVED_TYPE_MARKER not in "".join(text.values())


def test_a_two_dimensional_array_parameter_is_the_marker_not_a_guess() -> None:
    """verifies: TOOL-HAR-040 - ``int a[][3]`` decays to ``int (*)[3]``, which is not spelled."""
    types = dict(TYPES)
    types["type.array.3.int"] = TypeModel(kind="array", element_type="ref:type.int", size=3)
    types["type.array.incomplete.array.3.int"] = TypeModel(
        kind="array", element_type="ref:type.array.3.int", size=None
    )
    unit = AnalysisUnit(
        path="uut.c",
        status="parsed",
        functions=(
            _function(
                "p_2d", "ref:type.int", ParameterModel(name="a", type="ref:type.array.incomplete.array.3.int")
            ),
        ),
    )
    model = AnalysisModel(
        provenance=ProvenanceModel("0.1.0", "fixture", "fixture"),
        units=(unit,),
        types=types,
    )
    text = _spelled_parameters(model)["p_2d"]
    assert f"{UNRESOLVED_TYPE_MARKER}(ref:type.array.incomplete.array.3.int) a" in text


def test_a_function_returning_a_raw_function_pointer_is_refused() -> None:
    """verifies: TOOL-HAR-040 - a raw function-pointer return type is refused by name too."""
    model = _model(_function("p_ret_fn", "ref:type.fn_raw"))
    with pytest.raises(GenError) as info:
        HarnessGenerator(model, uut_path="uut.c").generate()
    assert info.value.reason == "unspellable_function_pointer"
    assert "p_ret_fn" in str(info.value)
