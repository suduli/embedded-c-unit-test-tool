# implements: TOOL-HAR-010, TOOL-TCD-090
"""UUT call results: integer, _Bool, enum and floating types (WP-GEN-A4, #436).

Integer, ``_Bool`` and enum results, typedef names included, compare as
numbers and print with their sign. ``float``/``double``
results compare within an explicit tolerance; exact equality is never the
default, and NaN fails. Any other result type is refused by name. The
compiled and run results are recorded in
``docs/verification/WP-GEN-compile-check-analysis.md``.

Verifies: TOOL-HAR-010, TOOL-TCD-090.
"""

from __future__ import annotations

import pytest

from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    EnumeratorModel,
    FunctionModel,
    ProvenanceModel,
    SourceLocation,
    TypeModel,
)
from ectt.gen import (
    FunctionSignature,
    GenError,
    HarnessGenerator,
    StubbedCase,
    UutCall,
    render_uut_call_lines,
    scalar_kind,
)


def _sig(return_type: str) -> FunctionSignature:
    return FunctionSignature(name="uut_f", return_type=return_type, parameters=())


def test_a_bool_result_compares_as_a_signed_integer() -> None:
    """verifies: TOOL-HAR-010 - ``_Bool`` results compare 0/1 and print as numbers."""
    lines = render_uut_call_lines(UutCall("uut_f", (), "1"), _sig("_Bool"), case_id="uut.bool")
    assert lines[0] == "_Bool ectt_uut_result = uut_f();"
    assert "    long long ectt_actual_value = (long long)(ectt_uut_result);" in lines


def test_an_enum_result_compares_as_a_signed_integer() -> None:
    """verifies: TOOL-HAR-010 - a negative enumerator is printed faithfully, not wrapped."""
    lines = render_uut_call_lines(
        UutCall("uut_f", (), "-2"), _sig("enum level"), case_id="uut.enum"
    )
    assert lines[0] == "enum level ectt_uut_result = uut_f();"
    assert "    long long ectt_actual_value = (long long)(ectt_uut_result);" in lines
    assert any("ectt_value_token(" in line and "ectt_actual_value < 0" in line for line in lines)


def test_a_float_result_is_compared_within_its_tolerance() -> None:
    """verifies: TOOL-HAR-010 - a float result compares |delta| <= tolerance, printed %.17g."""
    lines = render_uut_call_lines(
        UutCall("uut_f", (), "0.5", tolerance="1e-6"), _sig("double"), case_id="uut.float"
    )
    assert lines[0] == "double ectt_uut_result = uut_f();"
    assert "    double ectt_delta = ectt_actual_value - (double)(0.5);" in lines
    assert "    if (!(ectt_delta <= (double)(1e-6))) {" in lines
    assert any('"%.17g"' in line for line in lines)


def test_a_float_result_without_tolerance_is_refused() -> None:
    """verifies: TOOL-HAR-010 - exact equality is never the default for floating results."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "0.5"), _sig("float"), case_id="uut.f")
    assert refused.value.reason == "float_tolerance_required"


@pytest.mark.parametrize("tolerance", ["abc", "1e-6; evil()", "-1", "", "1e999", "999e999"])
def test_a_non_literal_tolerance_is_refused(tolerance: str) -> None:
    """verifies: TOOL-HAR-010 - the tolerance is a numeric literal, never code."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "0.5", tolerance=tolerance), _sig("double"))
    assert refused.value.reason == "invalid_uut_tolerance"


def test_a_tolerance_on_an_integer_result_is_refused() -> None:
    """verifies: TOOL-HAR-010 - a tolerance means nothing for an exact integer compare."""
    sig = FunctionSignature(name="uut_f", return_type="int", parameters=())
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "5", tolerance="1"), sig)
    assert refused.value.reason == "tolerance_not_applicable"


def test_a_tolerance_without_an_expectation_is_refused() -> None:
    """verifies: TOOL-HAR-010 - a tolerance with nothing compared is a mistake, not a pass."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), None, tolerance="1e-6"), _sig("double"))
    assert refused.value.reason == "tolerance_without_expected"


@pytest.mark.parametrize("return_type", ["long double", "struct point", "char *", "int (*)(int)"])
def test_other_result_types_are_refused_by_name(return_type: str) -> None:
    """verifies: TOOL-HAR-010 - long double, aggregates and pointers stay refused."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "0"), _sig(return_type))
    assert refused.value.reason == "unsupported_uut_result_type"


def test_an_expected_value_with_a_quote_cannot_break_the_string_literal() -> None:
    """verifies: TOOL-HAR-010 - a quote in an expected float expression is refused."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), '"x"', tolerance="1"), _sig("double"))
    assert refused.value.reason == "unsafe_uut_expected"


@pytest.mark.parametrize(
    ("spelled", "kind"),
    [
        ("char", "signed"),
        ("signed char", "signed"),
        ("short", "signed"),
        ("long long", "signed"),
        ("unsigned char", "unsigned"),
        ("unsigned long long", "unsigned"),
        ("long unsigned int", "unsigned"),
        ("const volatile unsigned short", "unsigned"),
        ("float", "float"),
        ("long double", None),
        ("__int128", None),
        ("int *", None),
        ("int[4]", None),
        ("struct pair", None),
        ("unknown_t", None),
    ],
)
def test_scalar_kind_of_a_spelled_type(spelled: str, kind: str | None) -> None:
    """verifies: TOOL-HAR-010"""
    assert scalar_kind(spelled) == kind


#: ``uint8_t`` as glibc declares it: two typedefs before the builtin.
_TYPEDEFS = {
    "type.uint8_t": TypeModel(kind="typedef", name="uint8_t", underlying_type="ref:type.__uint8_t"),
    "type.__uint8_t": TypeModel(kind="typedef", name="__uint8_t", underlying_type="ref:type.unsigned_char"),
    "type.unsigned_char": TypeModel(kind="builtin", name="unsigned char"),
    "type.state_t": TypeModel(kind="typedef", name="state_t", underlying_type="ref:type.anon"),
    "type.anon": TypeModel(kind="enum"),
    "type.pair_t": TypeModel(kind="typedef", name="pair_t", underlying_type="ref:type.pair"),
    "type.pair": TypeModel(kind="struct", name="pair"),
    "type.loop_t": TypeModel(kind="typedef", name="loop_t", underlying_type="ref:type.loop_t"),
}


@pytest.mark.parametrize(
    ("spelled", "kind"),
    [("uint8_t", "unsigned"), ("state_t", "signed"), ("pair_t", None), ("loop_t", None)],
)
def test_a_typedef_name_is_followed_to_the_type_it_names(spelled: str, kind: str | None) -> None:
    """verifies: TOOL-HAR-010"""
    assert scalar_kind(spelled, _TYPEDEFS) == kind


def test_a_typedef_result_is_compared_as_the_type_it_names() -> None:
    """verifies: TOOL-HAR-010"""
    lines = render_uut_call_lines(UutCall("uut_f", (), "200"), _sig("uint8_t"), types=_TYPEDEFS)
    assert lines[0] == "uint8_t ectt_uut_result = uut_f();"
    assert "    unsigned long long ectt_actual_value = (unsigned long long)(ectt_uut_result);" in lines


@pytest.mark.parametrize("expected", ["5.5", "1e3", ".5", "2 + 0.5", "0x1p4"])
def test_a_floating_expectation_for_an_integer_is_refused(expected: str) -> None:
    """verifies: TOOL-HAR-010 - converting it would compare another value."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), expected), _sig("int"))
    assert refused.value.reason == "non_integer_expected"


@pytest.mark.parametrize("expected", ["0x1E5", "'.'", "10u", "sizeof(x.e1)"])
def test_integer_text_is_not_mistaken_for_a_floating_literal(expected: str) -> None:
    """verifies: TOOL-HAR-010"""
    assert render_uut_call_lines(UutCall("uut_f", (), expected), _sig("int"))


def _model_with_enum_and_struct() -> AnalysisModel:
    function = FunctionModel(
        name="uut_level",
        linkage="external",
        storage_class="none",
        location=SourceLocation(file="uut.c", line=1),
        return_type="ref:type.enum.level",
    )
    types = {
        "type.enum.level": TypeModel(
            kind="enum",
            name="level",
            enumerators=(EnumeratorModel(name="LEVEL_LOW", value=-1), EnumeratorModel(name="LEVEL_HIGH", value=1)),
            underlying_type="ref:type.int",
        ),
        "type.int": TypeModel(kind="builtin", name="int"),
    }
    return AnalysisModel(
        provenance=ProvenanceModel(tool_version="0.1.0", front_end="fixture", generated_at="2026-12-05T00:00:00Z"),
        units=(AnalysisUnit(path="uut.c", status="parsed", functions=(function,)),),
        types=types,
    )


def test_the_harness_spells_an_enum_return_with_its_keyword() -> None:
    """verifies: TOOL-HAR-010 - ``enum level``, not the bare tag, which is not a C type."""
    cases = (StubbedCase("uut.level", call=UutCall("uut_level", (), "-1")),)
    harness = HarnessGenerator(_model_with_enum_and_struct(), uut_path="uut.c", cases=cases).generate()
    assert "/* exposes: enum level uut_level(void) */" in harness.source
    assert "enum level ectt_uut_result = uut_level();" in harness.source


def test_a_backslash_in_the_expected_value_is_refused() -> None:
    """verifies: TOOL-HAR-010 - a backslash would escape the generated string literal."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "0\\1", tolerance="1"), _sig("double"))
    assert refused.value.reason == "unsafe_uut_expected"


def test_the_float_compare_takes_the_absolute_difference() -> None:
    """verifies: TOOL-HAR-010 - a result below the expectation is compared by magnitude, not sign."""
    lines = render_uut_call_lines(
        UutCall("uut_f", (), "0.5", tolerance="1e-6"), _sig("double"), case_id="uut.float"
    )
    assert lines == (
        "double ectt_uut_result = uut_f();",
        "{",
        "    double ectt_actual_value = (double)(ectt_uut_result);",
        "    double ectt_delta = ectt_actual_value - (double)(0.5);",
        "    if (ectt_delta < 0) {",
        "        ectt_delta = -ectt_delta;",
        "    }",
        "    if (!(ectt_delta <= (double)(1e-6))) {",
        "        char ectt_actual[40];",
        '        snprintf(ectt_actual, sizeof ectt_actual, "%.17g", ectt_actual_value);',
        '        ectt_fail("result", "0.5", ectt_actual, "ectt-generated", 1u);',
        "    }",
        "}",
    )


def test_the_largest_finite_tolerances_are_still_accepted() -> None:
    """verifies: TOOL-HAR-010 - only a value a double cannot hold is refused."""
    for tolerance in ("1e308", "0", "1e-999", "0.5"):
        lines = render_uut_call_lines(UutCall("uut_f", (), "0.5", tolerance=tolerance), _sig("double"))
        assert any(tolerance in line for line in lines)
