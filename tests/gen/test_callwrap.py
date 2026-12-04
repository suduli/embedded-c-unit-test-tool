"""Tests for the WP-GEN-11 call wrapping of intra-unit calls.

Verifies: TOOL-STB-090.
"""

from __future__ import annotations

import dataclasses

import pytest

from ectt.gen import (
    CallWrapPlan,
    CallWrapSeam,
    CallWrapSourceError,
    GenError,
    NotInternalCalleeError,
    plan_call_wraps,
    render_call_wrap_seam,
)

SOURCE = """\
#include "uut.h"

static int limit(int v); /* static in a comment: static int limit(int) */
static const char *note = "static int limit(int)";
#define LIMIT_CALL(x) limit(x)

int clamp(int v)
{
    return v < 0 ? 0 : v;
}

static
inline int
limit(int v)
{
    static int calls;
    calls++;
    return v > 10 ? 10 : v;
}

int process(int v) { return limit(clamp(v)); }
"""


def _plan(*wrapped: str, static: tuple[str, ...] = ("limit",)) -> CallWrapPlan:
    return plan_call_wraps(("clamp", "limit"), wrapped, static_functions=static)


def test_wrap_plan_records_which_callees_are_static() -> None:
    """verifies: TOOL-STB-090"""
    plan = plan_call_wraps(
        ("limit", "clamp"), ("limit",), static_functions=("limit", "unrelated")
    )
    assert isinstance(plan, CallWrapPlan)
    assert plan.wrapped == ("limit",)
    assert plan.internal_callees == ("clamp", "limit")
    assert plan.static_wrapped == ("limit",)
    assert plan.to_dict()["static_wrapped"] == ["limit"]


def test_wrap_request_for_external_callee_is_named_error() -> None:
    """verifies: TOOL-STB-090"""
    with pytest.raises(NotInternalCalleeError) as excinfo:
        plan_call_wraps(("helper",), ("memset",), static_functions=())
    assert "intra-unit" in str(excinfo.value)


def test_external_callee_is_made_weak_without_copying_the_source() -> None:
    """verifies: TOOL-STB-090"""
    seam = render_call_wrap_seam(_plan("clamp"), "uut.c", source_text=SOURCE)
    assert isinstance(seam, CallWrapSeam)
    assert seam.copy_name is None
    assert seam.copy_text is None
    assert seam.source == (
        "/* ectt:call-wrap: intra-unit call wrapping (generated seam). */\n"
        "/* A strong definition of a wrapped function in another translation unit\n"
        "   replaces it; user source is never modified. */\n"
        "#pragma weak clamp\n"
        '#include "uut.c"\n'
        "/* Compile error here means the calls would not be intercepted. */\n"
        "__typeof__(clamp) clamp __attribute__((__weak__));\n"
    )
    # A macro rename would move the definition together with its calls.
    assert "#define" not in seam.source


def test_static_callee_gets_a_copy_with_storage_keywords_blanked() -> None:
    """verifies: TOOL-STB-090"""
    seam = render_call_wrap_seam(_plan("limit"), "uut.c", source_text=SOURCE)
    assert seam.copy_name == "uut_ectt_wrap.c"
    assert '#include "uut_ectt_wrap.c"' in seam.source
    assert '#include "uut.c"' not in seam.source
    assert "#pragma weak limit" in seam.source
    expected = SOURCE.replace(
        "static int limit(int v);", "       int limit(int v);"
    ).replace("static\ninline int\nlimit(", "      \n       int\nlimit(")
    # Comments, strings, macros and the function-local static are untouched.
    marker = (
        "/* ectt:call-wrap-copy: limit is tested from uut_ectt_wrap.c, a modified "
        "copy of uut.c (removed: inline, static) */\n"
    )
    assert seam.copy_text == marker + '#line 1 "uut.c"\n' + expected
    assert marker in seam.source


def test_each_copied_function_is_named_and_external_ones_are_not() -> None:
    """verifies: TOOL-STB-090"""
    source = (
        "static int a(void) { return 0; }\n"
        "static int b(void) { return 0; }\n"
        "int c(void) { return a() + b(); }\n"
    )
    plan = plan_call_wraps(("a", "b", "c"), ("a", "b", "c"), static_functions=("a", "b"))
    seam = render_call_wrap_seam(plan, "src/uut.c", source_text=source)
    assert seam.copy_text is not None
    for text in (seam.source, seam.copy_text):
        named = [
            line.split()[2] for line in text.splitlines() if "ectt:call-wrap-copy:" in line
        ]
        assert named == ["a", "b"]
        assert "a modified copy of src/uut.c (removed: static)" in text


def test_line_directive_and_include_use_forward_slashes() -> None:
    """verifies: TOOL-STB-090"""
    seam = render_call_wrap_seam(_plan("limit"), "src\\app\\uut.c", source_text=SOURCE)
    assert seam.copy_name == "uut_ectt_wrap.c"
    assert seam.copy_text is not None
    assert '\n#line 1 "src/app/uut.c"\n' in seam.copy_text


def test_aggregate_and_initializer_braces_do_not_hide_a_declaration() -> None:
    """verifies: TOOL-STB-090"""
    source = (
        "struct pair { int a; int b; };\n"
        "static struct pair table[] = { { 1, 2 } };\n"
        "static struct pair make(void) { return table[0]; }\n"
    )
    plan = plan_call_wraps(("make",), ("make",), static_functions=("make",))
    seam = render_call_wrap_seam(plan, "uut.c", source_text=source)
    assert seam.copy_text is not None
    assert "       struct pair make(void)" in seam.copy_text
    assert "static struct pair table[]" in seam.copy_text


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        # Storage class hidden behind a macro: nothing to blank.
        (
            "#define STATIC static\nSTATIC int limit(int v) { return v; }\n",
            "static_not_located",
        ),
        # Defined elsewhere (for example a header).
        (
            '#include "limit.h"\nint process(void) { return limit(1); }\n',
            "static_not_located",
        ),
        # Only a prototype is spelled out; the definition is macro-generated.
        (
            "static int limit(int);\nDEFINE_LIMIT(limit)\n",
            "static_not_located",
        ),
        # Blanking the keyword would also change the neighbouring declarator.
        (
            "static int other(int), limit(int);\nstatic int limit(int v) { return v; }\n",
            "shared_declaration",
        ),
        (
            "#ifdef A\nstatic int limit(int v) {\n#else\nstatic int limit(void) {\n"
            "#endif\n return 0; }\n",
            "unbalanced_source",
        ),
    ],
)
def test_static_callee_that_cannot_be_located_is_refused(source: str, reason: str) -> None:
    """verifies: TOOL-STB-090"""
    with pytest.raises(CallWrapSourceError) as excinfo:
        render_call_wrap_seam(_plan("limit"), "uut.c", source_text=source)
    assert excinfo.value.reason == reason


def test_external_inline_callee_is_refused() -> None:
    """GCC keeps calling the original body of an inline function (verified).

    verifies: TOOL-STB-090
    """
    source = "extern inline int clamp(int v) { return v; }\n"
    with pytest.raises(CallWrapSourceError) as excinfo:
        render_call_wrap_seam(_plan("clamp"), "uut.c", source_text=source)
    assert excinfo.value.reason == "external_inline"
    assert "clamp" in str(excinfo.value)


def test_empty_wrap_plan_renders_empty_seam() -> None:
    """verifies: TOOL-STB-090"""
    plan = plan_call_wraps(("helper",), (), static_functions=())
    assert render_call_wrap_seam(plan, "uut.c", source_text="") == CallWrapSeam("")
    assert plan.wrapped == ()


def test_duplicate_requests_deduplicated() -> None:
    """verifies: TOOL-STB-090"""
    plan = plan_call_wraps(("helper",), ("helper", "helper"), static_functions=())
    assert plan.wrapped == ("helper",)


def test_plan_is_frozen_and_deterministic() -> None:
    """verifies: TOOL-STB-090"""
    first = plan_call_wraps(("b", "a"), ("a",), static_functions=("a",))
    second = plan_call_wraps(("a", "b"), ("a",), static_functions=("a",))
    assert first.to_dict() == second.to_dict()
    with pytest.raises(dataclasses.FrozenInstanceError):
        first.wrapped = ()  # type: ignore[misc]


def test_errors_derive_from_gen_error() -> None:
    """verifies: TOOL-STB-090"""
    assert issubclass(NotInternalCalleeError, GenError)
    assert issubclass(CallWrapSourceError, GenError)
