# implements: TOOL-HAR-010, TOOL-TCD-090
"""UUT call results of _Bool, enum and floating type (WP-GEN-A4).

Integer results keep their rendering (see ``test_uut_calls.py``). ``_Bool``
and enum results compare as ``long`` and print signed. ``float``/``double``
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
)


def _sig(return_type: str) -> FunctionSignature:
    return FunctionSignature(name="uut_f", return_type=return_type, parameters=())


def test_a_bool_result_compares_as_long_and_prints_signed() -> None:
    """verifies: TOOL-HAR-010 - ``_Bool`` results compare 0/1 and print with %ld."""
    lines = render_uut_call_lines(UutCall("uut_f", (), "1"), _sig("_Bool"), case_id="uut.bool")
    assert lines == (
        "_Bool ectt_uut_result = uut_f(void);",
        "{",
        "    long ectt_actual_value = (long)ectt_uut_result;",
        "    if (!(ectt_actual_value == (long)(1))) {",
        "        char ectt_actual[24];",
        '        snprintf(ectt_actual, sizeof ectt_actual, "%ld", ectt_actual_value);',
        '        ectt_fail("result", "1", ectt_actual, "ectt-generated", 1u);',
        "    }",
        "}",
    )


def test_an_enum_result_compares_as_long_and_prints_signed() -> None:
    """verifies: TOOL-HAR-010 - a negative enumerator is printed faithfully, not wrapped."""
    lines = render_uut_call_lines(
        UutCall("uut_f", (), "-2"), _sig("enum level"), case_id="uut.enum"
    )
    assert lines[0] == "enum level ectt_uut_result = uut_f(void);"
    assert "    if (!(ectt_actual_value == (long)(-2))) {" in lines
    assert '"%ld"' in lines[5]


def test_a_float_result_is_compared_within_its_tolerance() -> None:
    """verifies: TOOL-HAR-010 - a float result compares |delta| <= tolerance, printed %.17g."""
    lines = render_uut_call_lines(
        UutCall("uut_f", (), "0.5", tolerance="1e-6"), _sig("double"), case_id="uut.float"
    )
    assert lines[0] == "double ectt_uut_result = uut_f(void);"
    assert "    double ectt_delta = (double)ectt_uut_result - (double)(0.5);" in lines
    assert "    if (!(ectt_delta <= (double)(1e-6))) {" in lines
    assert any('"%.17g"' in line for line in lines)


def test_a_float_result_without_tolerance_is_refused() -> None:
    """verifies: TOOL-HAR-010 - exact equality is never the default for floating results."""
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("uut_f", (), "0.5"), _sig("float"), case_id="uut.f")
    assert refused.value.reason == "float_tolerance_required"


@pytest.mark.parametrize("tolerance", ["abc", "1e-6; evil()", "-1", ""])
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


def test_an_integer_result_keeps_its_existing_rendering() -> None:
    """verifies: TOOL-HAR-010 - the integer path is unchanged by this item."""
    sig = FunctionSignature(name="uut_f", return_type="int", parameters=())
    lines = render_uut_call_lines(UutCall("uut_f", (), "5"), sig)
    assert lines[1] == "if (!((long)ectt_uut_result == (long)(5))) {"
    assert "ectt_number_token((unsigned long)ectt_uut_result)" in lines[2]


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
    assert "enum level ectt_uut_result = uut_level(void);" in harness.source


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
        "double ectt_uut_result = uut_f(void);",
        "{",
        "    double ectt_delta = (double)ectt_uut_result - (double)(0.5);",
        "    if (ectt_delta < 0) {",
        "        ectt_delta = -ectt_delta;",
        "    }",
        "    if (!(ectt_delta <= (double)(1e-6))) {",
        "        char ectt_actual[40];",
        '        snprintf(ectt_actual, sizeof ectt_actual, "%.17g", (double)ectt_uut_result);',
        '        ectt_fail("result", "0.5", ectt_actual, "ectt-generated", 1u);',
        "    }",
        "}",
    )
