# verifies: TOOL-HAR-040
"""``const``/``volatile`` globals are declared with their qualifiers.

GCC refuses ``extern int g_limit;`` beside ``const int g_limit;``. The golden
lines below follow the model of a real parse; the compiler run behind them is
recorded in docs/verification/WP-GEN-compile-check-analysis.md.
"""

from __future__ import annotations

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.model import AnalysisModel, ProvenanceModel
from ectt.gen import HarnessGenerator, resolve_global_exposures

TYPEDEFS = (
    "typedef unsigned short u16;\n"
    "typedef char *str_t;\n"
    "typedef const int cint_t;\n"
    "struct s { int v; };\n"
)

# source declaration, name, expected harness declaration
CASES = (
    ("int g_plain;", "g_plain", "extern int g_plain;"),
    ("const int g_limit = 8;", "g_limit", "extern const int g_limit;"),
    ("volatile u16 g_status;", "g_status", "extern volatile u16 g_status;"),
    ("const int g_table[2][3] = {{0}};", "g_table", "extern const int g_table[2][3];"),
    ("const struct s g_box = {1};", "g_box", "extern const struct s g_box;"),
    ("const str_t g_name = 0;", "g_name", "extern const str_t g_name;"),
    ("int * const g_fixed = 0;", "g_fixed", "extern int * const g_fixed;"),
    ("int * const volatile g_both = 0;", "g_both", "extern int * const volatile g_both;"),
    ("const char * const g_label = 0;", "g_label", "extern const char * const g_label;"),
    ("int * const g_slots[2] = {0, 0};", "g_slots", "extern int * const g_slots[2];"),
    ("volatile int *g_register;", "g_register", "extern volatile int * g_register;"),
    ("cint_t g_typed = 1;", "g_typed", "extern cint_t g_typed;"),
    # The builtin spelling already carries ``volatile``: it must not repeat
    # (-Wduplicate-decl-specifier is on under -Wall).
    ("volatile int g_tick;", "g_tick", "extern volatile int g_tick;"),
    ("const volatile unsigned int g_rom;", "g_rom", "extern const volatile unsigned int g_rom;"),
    ("volatile int g_ring[4];", "g_ring", "extern volatile int g_ring[4];"),
)


def _model(*declarations: str) -> AnalysisModel:
    code = (TYPEDEFS + "\n".join(declarations) + "\nint use(void) { return 0; }\n").encode()
    parsed = parse("uut.c", args=["-std=c11"], unsaved_files=[("uut.c", code)])
    unit = extract_interfaces(parsed)
    return AnalysisModel(
        provenance=ProvenanceModel("0.1.0", "fixture", "fixture"),
        units=(unit,),
        types=dict(unit.types),
    )


@pytest.mark.parametrize(("source", "name", "expected"), CASES, ids=[c[1] for c in CASES])
def test_the_extern_declaration_spells_the_qualifiers(source: str, name: str, expected: str) -> None:
    model = _model(source)
    (exposure,) = resolve_global_exposures(model.units[0], model.types)
    assert exposure.name == name
    assert exposure.declaration == expected


def test_a_generated_harness_carries_the_qualified_declarations() -> None:
    source = HarnessGenerator(_model("const int g_limit = 8;", "volatile u16 g_status;")).generate().source
    assert "\nextern const int g_limit;\n" in source
    assert "\nextern volatile u16 g_status;\n" in source


def test_a_static_record_names_the_qualified_type() -> None:
    model = _model("static const int s_gain = 3;")
    (exposure,) = resolve_global_exposures(model.units[0], model.types)
    assert exposure.c_type == "const int"
    assert exposure.declaration is None
