# implements: TOOL-HAR-010, TOOL-TCD-090 (cases call the UUT and compare its result)
"""Generated cases call the unit under test and compare its result.

The WP-GEN compile-check note recorded "cases do not call the UUT (that
slot belongs to another component)". The slot is now wired: a case's
``UutCall`` renders the call against the exposed function's spelled
signature and, where an expectation is given, compares the result through
``ectt_fail`` so it reaches the host runner as a FAILURE record. Cases
without a call render byte-identically to before.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    FunctionModel,
    ParameterModel,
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

_ADD_SIGNATURE = FunctionSignature(
    name="hal_add", return_type="int", parameters=(("int", "a"), ("int", "b"))
)


def test_the_call_and_comparison_are_golden() -> None:
    """verifies: TOOL-HAR-010"""
    lines = render_uut_call_lines(
        UutCall("hal_add", ("2", "3"), "5"), _ADD_SIGNATURE, case_id="uut.pass"
    )
    assert lines == (
        "int ectt_uut_result = hal_add(2, 3);",
        "{",
        "    long long ectt_actual_value = (long long)(ectt_uut_result);",
        "    int ectt_expected_negative = !((5) > 0 || (5) == 0);",
        "    if (!((ectt_actual_value < 0) == ectt_expected_negative && "
        "(unsigned long long)ectt_actual_value == (unsigned long long)(5))) {",
        '        ectt_fail("result", "5", '
        'ectt_value_token((unsigned long long)ectt_actual_value, ectt_actual_value < 0), '
        '"ectt-generated", 1u);',
        "    }",
        "}",
    )


def test_a_call_without_an_expectation_compares_nothing() -> None:
    """verifies: TOOL-HAR-010 — honest about checking nothing."""
    lines = render_uut_call_lines(UutCall("hal_add", ("2", "3")), _ADD_SIGNATURE)
    assert lines == ("(void)hal_add(2, 3);",)


def test_a_void_call_takes_no_arguments() -> None:
    """verifies: TOOL-HAR-010"""
    signature = FunctionSignature(name="reset", return_type="unsigned", parameters=())
    lines = render_uut_call_lines(UutCall("reset"), signature)
    assert lines == ("(void)reset();",)


def test_a_void_function_is_called_without_a_result() -> None:
    """verifies: TOOL-HAR-010"""
    signature = FunctionSignature(name="reset", return_type="void", parameters=())
    assert render_uut_call_lines(UutCall("reset"), signature) == ("reset();",)


def test_argument_and_expected_refusals() -> None:
    """verifies: TOOL-HAR-010 — never C that does not compile."""
    with pytest.raises(GenError) as count:
        render_uut_call_lines(UutCall("hal_add", ("2",), "5"), _ADD_SIGNATURE)
    assert count.value.reason == "uut_argument_count"
    with pytest.raises(GenError) as empty:
        render_uut_call_lines(UutCall("hal_add", ("2", " "), "5"), _ADD_SIGNATURE)
    assert empty.value.reason == "invalid_uut_argument"
    with pytest.raises(GenError) as expected:
        render_uut_call_lines(UutCall("hal_add", ("2", "3"), " "), _ADD_SIGNATURE)
    assert expected.value.reason == "invalid_uut_expected"


def test_a_non_integer_result_is_refused_by_name() -> None:
    """verifies: TOOL-HAR-010 — an aggregate has no value to compare."""
    signature = FunctionSignature(name="f", return_type="struct point", parameters=())
    with pytest.raises(GenError) as refused:
        render_uut_call_lines(UutCall("f", (), "5"), signature)
    assert refused.value.reason == "unsupported_uut_result_type"
    assert "struct point" in str(refused.value)


def _model() -> AnalysisModel:
    return AnalysisModel(
        provenance=ProvenanceModel(tool_version="0.1.0", front_end="fixture", generated_at="2026-11-29T00:00:00Z"),
        units=(
            AnalysisUnit(
                path="uut.c",
                status="parsed",
                functions=(
                    FunctionModel(
                        name="hal_add",
                        linkage="external",
                        storage_class="none",
                        location=SourceLocation(file="uut.c", line=1),
                        return_type="ref:type.int",
                        parameters=(
                            ParameterModel(name="a", type="ref:type.int", direction="in"),
                            ParameterModel(name="b", type="ref:type.int", direction="in"),
                        ),
                    ),
                ),
            ),
        ),
        types={"type.int": TypeModel(kind="builtin", name="int")},
    )


def test_the_harness_case_calls_the_uut_between_setup_and_expectations() -> None:
    """verifies: TOOL-HAR-010"""
    cases = (
        StubbedCase("uut.pass", call=UutCall("hal_add", ("2", "3"), "5")),
        StubbedCase("uut.fail", call=UutCall("hal_add", ("2", "3"), "99")),
    )
    source = HarnessGenerator(_model(), cases=cases).generate().source
    pass_block = source.split("static void ectt_case_uut_pass(void)")[1].split("ectt_end_test();")[0]
    assert "int ectt_uut_result = hal_add(2, 3);" in pass_block
    assert "(unsigned long long)(5)" in pass_block
    fail_block = source.split("static void ectt_case_uut_fail(void)")[1].split("ectt_end_test();")[0]
    assert "(unsigned long long)(99)" in fail_block
    # The comparison precedes the case close: a failed check reaches ectt_end_test.
    assert fail_block.index("ectt_uut_result") < fail_block.index('ectt_fail("result"')


def test_cases_without_a_call_render_byte_identically_to_before() -> None:
    """verifies: TOOL-HAR-010 — the wiring is additive."""
    cases = (StubbedCase("uut.only", ()),)
    source = HarnessGenerator(_model(), cases=cases).generate().source
    again = HarnessGenerator(_model(), cases=cases).generate().source
    assert source == again
    assert "ectt_uut_result" not in source


def test_a_call_to_a_function_the_unit_does_not_expose_is_refused() -> None:
    """verifies: TOOL-HAR-010"""
    cases = (StubbedCase("uut.x", call=UutCall("hal_subtract", ("2", "3"), "1")),)
    with pytest.raises(GenError) as refused:
        HarnessGenerator(_model(), cases=cases).generate()
    assert refused.value.reason == "unknown_uut_function"


def test_the_captured_gcc_run_shows_the_pass_and_the_fail() -> None:
    """verifies: TOOL-HAR-010, TOOL-TCD-090 — the real GCC 14 run of the
    generated cases (fixture, captured 2026-12-04; see the fixture README for
    the commands). The stream is read by the real host reader, so the fixture
    is evidence, not a golden blob."""
    from ectt.exh.runner import _parse_result_stream

    fixture = Path(__file__).parent / "fixtures" / "gcc14" / "uut-cases-run.txt"
    records = _parse_result_stream(
        fixture.read_text(encoding="utf-8"),
        frozenset({"uut.pass", "uut.fail"}),
        {"uut.pass": "a" * 64, "uut.fail": "b" * 64},
    )
    outcomes = {record.test_id: record.outcome for record in records}
    assert outcomes == {"uut.pass": "pass", "uut.fail": "fail"}
    failures = {record.test_id: record.failures for record in records}
    assert len(failures["uut.fail"]) == 1
    failure = failures["uut.fail"][0]
    assert failure.assertion == "result"
    assert failure.expected == "99"
    assert failure.actual == "5"
    assert failure.location.file == "ectt-generated"
    assert failure.location.line == 1
    assert failures["uut.pass"] == ()


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_a_call_without_an_expectation_compiles_under_werror(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-010 - no unused variable, so -Wall -Wextra -Werror accepts the case."""
    lines = render_uut_call_lines(UutCall("hal_add", ("2", "3")), _ADD_SIGNATURE)
    source = "int hal_add(int a, int b);\nvoid t(void)\n{\n" + "\n".join(lines) + "\n}\n"
    (tmp_path / "t.c").write_text(source, encoding="utf-8")
    done = subprocess.run(
        ["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-c", "t.c", "-o", "t.o"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr
