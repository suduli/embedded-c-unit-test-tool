"""The examples in docs/user/generation.md print what the page says (B4)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.ana.persist import read_analysis_model
from ectt.gen.callwrap import (
    CallWrapSourceError,
    NotInternalCalleeError,
    plan_call_wraps,
    render_call_wrap_seam,
)
from ectt.gen.harness import HarnessGenerator
from ectt.gen.stubctl import generate_programmable_stubs
from ectt.gen.stubs import FunctionSignature

REPO_ROOT = Path(__file__).parents[2]
PAGE = REPO_ROOT / "docs" / "user" / "generation.md"
ANALYSIS = REPO_ROOT / "tests" / "e2e" / "expected" / "analysis.json"


def test_page_is_a_draft_and_says_generation_does_not_compile() -> None:
    text = PAGE.read_text(encoding="utf-8")
    assert "# DRAFT:" in text
    assert "Generation does not compile anything" in text


def test_harness_example_exposes_the_sample_functions_and_global() -> None:
    harness = HarnessGenerator(read_analysis_model(ANALYSIS), uut_path="unit.c").generate()
    assert harness.uut_header == "unit.h"
    assert [f.name for f in harness.functions] == ["classify", "scale"]
    assert [v.name for v in harness.variables] == ["limit"]


def test_stub_example_is_programmable_and_variadic_is_marked_unsupported() -> None:
    ok = generate_programmable_stubs(
        [FunctionSignature(name="clamp_step", return_type="int", parameters=(("int", "value"),))]
    )
    assert ok.stub_names == ("clamp_step",) and ok.unsupported == ()
    variadic = generate_programmable_stubs(
        [FunctionSignature(name="log_it", return_type="int", parameters=(("const char *", "fmt"), ("...", "")))]
    )
    assert variadic.unsupported == (("log_it", "variadic parameter list"),)


def test_call_wrap_example_names_the_modified_copy() -> None:
    src = "static int scale_raw(int x) { return x * 2; }\nint scale(int x) { return scale_raw(x); }\n"
    plan = plan_call_wraps(("scale_raw",), ("scale_raw",), static_functions=("scale_raw",))
    seam = render_call_wrap_seam(plan, "src/adc.c", source_text=src)
    assert seam.copy_name == "adc_ectt_wrap.c"
    assert "modified copy of src/adc.c (removed: static)" in seam.copy_text


def test_refusals_named_on_the_page_are_raised() -> None:
    with pytest.raises(NotInternalCalleeError) as not_internal:
        plan_call_wraps(("other",), ("missing",), static_functions=())
    assert not_internal.value.reason == "not_internal_callee"
    plan = plan_call_wraps(("f",), ("f",), static_functions=())
    with pytest.raises(CallWrapSourceError) as inline:
        render_call_wrap_seam(plan, "src/x.c", source_text="inline int f(int x) { return x; }\n")
    assert inline.value.reason == "external_inline"
