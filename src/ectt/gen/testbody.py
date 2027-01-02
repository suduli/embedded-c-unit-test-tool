# implements: TOOL-STB-040, TOOL-STB-050, TOOL-TCD-050, TOOL-TCD-090
"""Per-case test bodies: stub programming, expectation checks, protocol markers (A2).

Wires the WP-GEN-07 stub API (``render_stub_setup`` and
``render_stub_expectations``) into the per-case C a harness runs, and wires the
checks into the RESULT/FAILURE stream (``ectt.gen.protocol``):

* every case becomes one generated function that opens the test
  (``ectt_begin_test``), programs its stubs (the ``render_stub_setup`` lines),
  runs the case body (a caller slot — rendering the UUT call itself is
  CMP-GEN, not this module), evaluates its expectations (the
  ``render_stub_expectations`` expressions; a failed one is reported through
  ``ectt_fail`` with the expected and the *actual* call count, and so reaches
  the host runner as a FAILURE record) and closes the test
  (``ectt_end_test``);
* ``ectt_stub_reset_all`` is registered as a state reset exactly once through
  the protocol's ``ectt_register_state_reset``; the generated registration
  function guards itself, so a back-end may call it from a per-test setup
  without registering the same reset twice.

Unity runs the case functions directly from ``run_all_tests``; cmocka needs
``void **state`` wrappers, so the cmocka glue renders them. Everything here is
deterministic: identical inputs give byte-identical text. There is no C
compiler here: correctness is verified by parsing the composed C with libclang
and by string-level golden tests, and the expectation-failure line shape is
derived from the C and fed to the real host reader (``ectt.exh.runner``).

Satisfies: TOOL-STB-040, TOOL-STB-050, TOOL-TCD-090.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ectt.ana.model import TypeModel
from ectt.gen.errors import GenError
from ectt.gen.stubctl import (
    _checked_value,
    render_stub_expectations,
    render_stub_setup,
)
from ectt.gen.stubs import FunctionSignature
from ectt.tcm.datacases import StubSpec

__all__ = [
    "CASE_RUNNER_NAME",
    "GENERATED_FILE_TOKEN",
    "STATE_RESET_REGISTRATION_NAME",
    "CaseSections",
    "GlobalValue",
    "LocalArgument",
    "StubbedCase",
    "TestCaseRender",
    "UutCall",
    "argument_refusal",
    "case_render",
    "render_back_end_sections",
    "render_case_functions",
    "render_case_runner",
    "render_global_check_lines",
    "render_global_init_lines",
    "render_harness_interface_header",
    "render_local_argument_lines",
    "render_output_check_lines",
    "render_selectable_cases",
    "render_state_reset_registration",
    "render_uut_call_lines",
    "scalar_kind",
]

#: The file token reported for generated expectation failures: the check is
#: generated, not user-authored, so it names no user file.
GENERATED_FILE_TOKEN = "ectt-generated"

#: Name of the generated function that registers the stub state reset.
STATE_RESET_REGISTRATION_NAME = "ectt_register_generated_resets"

#: Name of the generated function that runs a harness's own cases.
CASE_RUNNER_NAME = "ectt_run_generated_cases"

_CALL_COUNT_RE = re.compile(r"^ectt_stub_(\w+)_call_count\(\) == (\d+)u$")
#: A case id may travel into a C string literal and a function name; keep the
#: character set closed so no escaping is ever needed.
_SAFE_CASE_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


@dataclass(frozen=True)
class UutCall:
    """The UUT call one case makes, with the result comparison to expect.

    ``argument_expressions`` are integer C expressions bound to the UUT's
    parameters in order; ``expected_result`` is the integer expression the
    result must equal (omitted = the call is made and its result is not
    compared — honest about checking nothing).
    """

    function: str
    argument_expressions: tuple[str, ...] = ()
    expected_result: str | None = None
    #: Floating results only: the absolute tolerance, a numeric C literal.
    #: Required for a float/double comparison; refused for any other type.
    tolerance: str | None = None


@dataclass(frozen=True)
class GlobalValue:
    """A scalar global with the value a case gives it or expects of it."""

    name: str
    c_type: str
    value: str
    #: Floating expectations only, as ``UutCall.tolerance``.
    tolerance: str | None = None


@dataclass(frozen=True)
class LocalArgument:
    """A struct, union, array or pointed-to argument built member by member before the call."""

    name: str  # the parameter's
    c_type: str
    suffix: str  # array bounds, which follow the name in a declaration
    #: ``name`` is the member or element of the local object, ``ectt_arg_<key>``.
    values: tuple[GlobalValue, ...]


@dataclass(frozen=True)
class StubbedCase:
    """One test case, the stub behaviour attached to it and its UUT call."""

    case_id: str
    stubs: tuple[StubSpec, ...] = ()
    call: UutCall | None = None
    #: Content digest of the authored case. A case that has one can be selected
    #: and run on its own (``render_selectable_cases``).
    digest: str | None = None
    #: Set before the call, and compared after it.
    global_inits: tuple[GlobalValue, ...] = ()
    global_expectations: tuple[GlobalValue, ...] = ()
    local_arguments: tuple[LocalArgument, ...] = ()
    #: What the call must have written: ``name`` is the path below a local argument (``out[0]``).
    output_expectations: tuple[GlobalValue, ...] = ()
    #: Every stub call of the case, in order; empty: not checked.
    call_order: tuple[str, ...] = ()


@dataclass(frozen=True)
class TestCaseRender:
    """The rendered pieces of one case, before they are shaped into C."""

    __test__ = False  # a render record, not a pytest test class

    case_id: str
    setup_lines: tuple[str, ...]
    expectation_expressions: tuple[str, ...]
    call_lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class CaseSections:
    """The two C texts a back-end template needs for a set of cases.

    ``case_section`` goes at file scope before the framework entry points;
    ``test_invocations`` fills the template's ``{test_invocations}`` slot.
    """

    case_section: str
    test_invocations: str


_INTEGER_WORDS = frozenset({"signed", "unsigned", "char", "short", "int", "long"})

_FLOAT_TYPES = ("float", "double")

_ENUM_TYPE = re.compile(r"^enum [A-Za-z_]\w*$")

_NUMERIC_LITERAL = re.compile(r"^(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")

#: A floating literal inside an expression (decimal or hexadecimal).
_FLOATING_LITERAL = re.compile(
    r"(?<![\w.])(\d+\.\d*|\.\d+|\d+[eE][+-]?\d+)|0[xX][0-9A-Fa-f]*(\.|[pP])"
)

_VALUE_TOKEN = "ectt_value_token"

#: Prints any integer with its sign. Needs neither <stdio.h> nor a wide ``long``.
_VALUE_TOKEN_DEFINITION = (
    f"static const char *{_VALUE_TOKEN}(unsigned long long value, int negative)",
    "{",
    "    static char ectt_text[24];",
    "    char *ectt_at = ectt_text + sizeof ectt_text - 1;",
    "    unsigned long long rest = negative ? 0ull - value : value;",
    "    *ectt_at = 0;",
    "    do {",
    "        *--ectt_at = (char)('0' + (int)(rest % 10ull));",
    "        rest /= 10ull;",
    "    } while (rest != 0ull);",
    "    if (negative) { *--ectt_at = '-'; }",
    "    return ectt_at;",
    "}",
)


def _builtin_kind(spelled: str) -> str | None:
    if spelled in _FLOAT_TYPES:
        return "float"
    if spelled in ("_Bool", "bool"):
        return "signed"
    words = spelled.split()
    if not words or not set(words) <= _INTEGER_WORDS:
        return None
    return "unsigned" if "unsigned" in words else "signed"


def scalar_kind(c_type: str, types: Mapping[str, TypeModel] | None = None) -> str | None:
    """How a spelled type is compared, or None when it cannot be.

    ``"unsigned"`` and ``"signed"`` cover every integer type, ``_Bool`` and
    enums; ``"float"`` covers float and double. A typedef name is followed
    through ``types`` to the type it names. Anything else (``long double``,
    pointers, arrays, aggregates, unknown names) is None.
    """
    spelled = " ".join(word for word in c_type.split() if word not in ("const", "volatile"))
    kind = _builtin_kind(spelled)
    if kind is not None:
        return kind
    if _ENUM_TYPE.match(spelled):
        return "signed"
    graph = types or {}
    model = graph.get(f"type.{spelled}")
    seen: set[str] = set()
    while model is not None and model.kind == "typedef" and model.underlying_type:
        key = model.underlying_type.removeprefix("ref:")
        if key in seen:
            return None
        seen.add(key)
        model = graph.get(key)
    if model is None:
        return None
    if model.kind == "enum":
        return "signed"
    return _builtin_kind(model.name or "") if model.kind == "builtin" else None


#: The types of the analysis are those of the project's own declarations, so a stubbed
#: function's ``uint8_t`` may not be among them.
_STANDARD_INTEGER = re.compile(r"(u?)int(8|16|32|64)_t|size_t")


def argument_refusal(c_type: str, types: Mapping[str, TypeModel] | None = None) -> tuple[str, str]:
    """``(how a stub's recorded argument is compared, "")``, or ``("", why it cannot be)``."""
    spelled = " ".join(word for word in c_type.split() if word not in ("const", "volatile"))
    kind = scalar_kind(spelled, types)
    if kind is None and _STANDARD_INTEGER.fullmatch(spelled):
        kind = "unsigned" if spelled.startswith(("u", "size")) else "signed"
    if kind == "float":
        return "", f"'{c_type}' is floating point, and an argument check has no tolerance"
    if kind is None:
        return "", (
            f"'{c_type}' cannot be compared by value (a pointer, a struct or union, "
            "or a type the analysis does not record as a scalar)"
        )
    return kind, ""


def _argument_check_lines(
    spec: StubSpec,
    signature: FunctionSignature,
    types: Mapping[str, TypeModel] | None,
    case_id: str,
) -> list[str]:
    """One block per checked argument of one call.

    ``call_order`` of the stub API is 0 for a call that was not made in this case and for one past
    the journal, and only then: the argument is read in neither, where the journal would answer
    with an earlier case's or the first call's value.
    """
    name = spec.name
    declared = {pname: c_type for c_type, pname in signature.parameters if c_type.strip() != "..."}
    lines: list[str] = []
    for pname, values in sorted(spec.expect_args.items()):
        where = f"case '{case_id}': stub '{name}'"
        if pname not in declared:
            raise GenError(f"{where} has no parameter '{pname}'", reason="unknown_argument")
        kind, why = argument_refusal(declared[pname], types)
        if why:
            raise GenError(f"{where} parameter '{pname}': {why}", reason="unsupported_argument_type")
        for index, value in enumerate(values):
            if not value.strip():
                continue
            call = index + 1
            what = f"parameter '{pname}' of call {call} of '{name}'"
            expected = _checked_value(value, f"case '{case_id}': {what}")
            assertion = f"{name}_call{call}_{pname}"
            compared = _comparison_lines(
                assertion=assertion,
                actual=f"ectt_stub_{name}_arg_{pname}({index}u)",
                expected=expected,
                kind=kind,
                tolerance=None,
                what=what,
                case_id=case_id,
            )
            lines += [
                f"if (ectt_stub_{name}_call_order({index}u) != 0ul) {{",
                *(f"    {line}" for line in compared),
                "} else {",
                f'    ectt_fail("{assertion}", "{expected}", '
                f'ectt_stub_{name}_call_count() < {call}u ? "not-called" : "not-recorded", '
                f'"{GENERATED_FILE_TOKEN}", 1u);',
                "}",
            ]
    return lines


def _call_order_lines(order: Sequence[str]) -> tuple[str, ...]:
    """The check that the stubs were called exactly in ``order``; the names are stub names."""
    count = len(order)
    names = ", ".join(f'"{name}"' for name in order)
    return (
        "{",
        f"    static const char *const ectt_order[] = {{{names}}};",
        f"    if (!ectt_stub_verify_order(ectt_order, {count}u)) {{",
        f'        ectt_fail("stub_call_order", "{",".join(order)}",',
        '            ectt_stub_order_overflowed() ? "not-recorded"',
        f"            : ectt_stub_global_call_count() != {count}u",
        "            ? ectt_number_token(ectt_stub_global_call_count())",
        '            : "other-order",',
        f'            "{GENERATED_FILE_TOKEN}", 1u);',
        "    }",
        "}",
    )


def _is_finite_number(literal: str) -> bool:
    """Whether a numeric literal is finite as a C double (hex floats are judged as C reads them)."""
    try:
        value = float.fromhex(literal) if literal.lower().lstrip("+-").startswith("0x") else float(literal.rstrip("fFlL"))
    except (ValueError, OverflowError):
        return False
    return math.isfinite(value)


def _comparison_lines(
    *,
    assertion: str,
    actual: str,
    expected: str,
    kind: str,
    tolerance: str | None,
    what: str,
    case_id: str,
) -> tuple[str, ...]:
    """The C block that compares ``actual`` with ``expected`` and reports a failure.

    Integers are compared as numbers: the expected value is never converted to
    the actual's type, so a value the type cannot hold, or one of the other
    sign, does not match. ``actual`` is read once.
    """
    if '"' in expected or "\\" in expected:
        raise GenError(
            f"case '{case_id}': the expected value of {what} contains a quote or "
            "backslash, which cannot travel into the generated string literal",
            reason="unsafe_uut_expected",
        )
    if kind != "float":
        if tolerance is not None:
            raise GenError(
                f"case '{case_id}': a tolerance applies only to float/double values, not to {what}",
                reason="tolerance_not_applicable",
            )
        if _FLOATING_LITERAL.search(expected):
            raise GenError(
                f"case '{case_id}': {what} is an integer, but '{expected}' is a floating value",
                reason="non_integer_expected",
            )
        if kind == "unsigned":
            declaration = f"unsigned long long ectt_actual_value = (unsigned long long)({actual});"
            negative = "0"
            same_sign = "!ectt_expected_negative"
        else:
            declaration = f"long long ectt_actual_value = (long long)({actual});"
            negative = "ectt_actual_value < 0"
            same_sign = "(ectt_actual_value < 0) == ectt_expected_negative"
        token = f"{_VALUE_TOKEN}((unsigned long long)ectt_actual_value, {negative})"
        return (
            "{",
            f"    {declaration}",
            f"    int ectt_expected_negative = !(({expected}) > 0 || ({expected}) == 0);",
            f"    if (!({same_sign} && "
            f"(unsigned long long)ectt_actual_value == (unsigned long long)({expected}))) {{",
            f'        ectt_fail("{assertion}", "{expected}", {token}, "{GENERATED_FILE_TOKEN}", 1u);',
            "    }",
            "}",
        )
    # float / double: explicit tolerance, never exact equality by default.
    if tolerance is None:
        raise GenError(
            f"case '{case_id}': {what} is float/double and needs an explicit tolerance "
            "(exact equality is never the default)",
            reason="float_tolerance_required",
        )
    if not _NUMERIC_LITERAL.match(tolerance):
        raise GenError(
            f"case '{case_id}': tolerance {tolerance!r} is not a numeric literal",
            reason="invalid_uut_tolerance",
        )
    # A tolerance that overflows double (1e999) is infinity in C, and every result is within it.
    if not _is_finite_number(tolerance):
        raise GenError(
            f"case '{case_id}': tolerance {tolerance!r} is not a finite number a double can hold",
            reason="invalid_uut_tolerance",
        )
    return (
        "{",
        f"    double ectt_actual_value = (double)({actual});",
        f"    double ectt_delta = ectt_actual_value - (double)({expected});",
        "    if (ectt_delta < 0) {",
        "        ectt_delta = -ectt_delta;",
        "    }",
        f"    if (!(ectt_delta <= (double)({tolerance}))) {{",
        "        char ectt_actual[40];",
        '        snprintf(ectt_actual, sizeof ectt_actual, "%.17g", ectt_actual_value);',
        f'        ectt_fail("{assertion}", "{expected}", ectt_actual, "{GENERATED_FILE_TOKEN}", 1u);',
        "    }",
        "}",
    )


def _global_kind(
    value: GlobalValue, types: Mapping[str, TypeModel] | None, case_id: str, what: str = "global"
) -> str:
    kind = scalar_kind(value.c_type, types)
    if kind is None:
        raise GenError(
            f"case '{case_id}': {what} '{value.name}' of type '{value.c_type}' is not a scalar",
            reason="unsupported_global_type",
        )
    return kind


def render_global_init_lines(
    values: Sequence[GlobalValue],
    types: Mapping[str, TypeModel] | None = None,
    *,
    case_id: str = "",
) -> tuple[str, ...]:
    """Assign each initial value, then check that an integer global holds it.

    A value the type cannot hold would otherwise be converted silently and the
    case would run with another input than the one it states.
    """
    lines: list[str] = []
    for value in values:
        kind = _global_kind(value, types, case_id)
        lines.append(f"{value.name} = ({value.value});")
        if kind != "float":
            lines.extend(
                _comparison_lines(
                    assertion=f"global_init.{value.name}",
                    actual=value.name,
                    expected=value.value,
                    kind=kind,
                    tolerance=None,
                    what=f"global '{value.name}'",
                    case_id=case_id,
                )
            )
    return tuple(lines)


def render_local_argument_lines(
    arguments: Sequence[LocalArgument],
    types: Mapping[str, TypeModel] | None = None,
    *,
    case_id: str = "",
) -> tuple[str, ...]:
    """Initialise each object, then check that every integer member holds its value.

    An initialiser, not assignments: what a case omits is zero, and a ``const``
    member can be given.
    """
    lines: list[str] = []
    for argument in arguments:
        prefix = len(f"ectt_arg_{argument.name}")
        given = ", ".join(f"{value.name[prefix:]} = ({value.value})" for value in argument.values)
        # ISO C has no empty initialiser; ``{0}`` zeroes an object of any type.
        lines.append(f"{argument.c_type} ectt_arg_{argument.name}{argument.suffix} = {{{given or '0'}}};")
        for value in argument.values:
            kind = scalar_kind(value.c_type, types)
            if kind in ("signed", "unsigned"):
                what = f"{argument.name}{value.name[prefix:]}"
                lines.extend(
                    _comparison_lines(
                        assertion=f"param_init.{what}",
                        actual=value.name,
                        expected=value.value,
                        kind=kind,
                        tolerance=None,
                        what=f"parameter '{what}'",
                        case_id=case_id,
                    )
                )
    return tuple(lines)


def render_global_check_lines(
    values: Sequence[GlobalValue],
    types: Mapping[str, TypeModel] | None = None,
    *,
    case_id: str = "",
) -> tuple[str, ...]:
    """Compare each global with its expected final value."""
    lines: list[str] = []
    for value in values:
        lines.extend(
            _comparison_lines(
                assertion=f"global.{value.name}",
                actual=value.name,
                expected=value.value,
                kind=_global_kind(value, types, case_id),
                tolerance=value.tolerance,
                what=f"global '{value.name}'",
                case_id=case_id,
            )
        )
    return tuple(lines)


def render_output_check_lines(
    values: Sequence[GlobalValue],
    types: Mapping[str, TypeModel] | None = None,
    *,
    case_id: str = "",
) -> tuple[str, ...]:
    """Compare what the call wrote into the local arguments with the expected values."""
    lines: list[str] = []
    for value in values:
        lines.extend(
            _comparison_lines(
                assertion=f"param.{value.name}",
                actual=f"ectt_arg_{value.name}",
                expected=value.value,
                kind=_global_kind(value, types, case_id, "parameter"),
                tolerance=value.tolerance,
                what=f"parameter '{value.name}'",
                case_id=case_id,
            )
        )
    return tuple(lines)


def render_uut_call_lines(
    call: UutCall,
    signature: FunctionSignature,
    *,
    case_id: str = "",
    types: Mapping[str, TypeModel] | None = None,
) -> tuple[str, ...]:
    """The C lines that call the unit under test and compare its result.

    ``signature`` is the spelled UUT signature (the harness resolves it from
    the model) and ``types`` is the model's type graph, through which a typedef
    result such as ``uint8_t`` is classified (``scalar_kind``). Integer results
    of every width and sign are compared and printed as numbers;
    ``float``/``double`` compare within ``tolerance`` (exact equality is never
    the default; NaN fails). Anything else is refused by name. A failed
    comparison is reported through ``ectt_fail`` with the expected and the
    actual value, so it reaches the host runner as a FAILURE record. Integer
    results print through ``ectt_value_token``, which the case section defines;
    a float result needs ``snprintf``, so ``<stdio.h>``, which the result
    protocol includes unless the ``ECTT_STREAM_WRITE`` transport is
    user-defined.
    """
    for argument in call.argument_expressions:
        if not isinstance(argument, str) or not argument.strip():
            raise GenError(
                f"case '{case_id}': UUT call argument for '{call.function}' is empty",
                reason="invalid_uut_argument",
            )
    if len(call.argument_expressions) != len(signature.parameters):
        raise GenError(
            f"case '{case_id}': the UUT call for '{call.function}' supplies "
            f"{len(call.argument_expressions)} argument(s) for "
            f"{len(signature.parameters)} parameter(s)",
            reason="uut_argument_count",
        )
    if call.expected_result is not None and (
        not isinstance(call.expected_result, str) or not call.expected_result.strip()
    ):
        raise GenError(
            f"case '{case_id}': the expected result for '{call.function}' is empty",
            reason="invalid_uut_expected",
        )
    arguments = ", ".join(call.argument_expressions)
    invocation = f"{call.function}({arguments});"
    returns_value = signature.return_type.strip() != "void"
    if call.expected_result is None:
        if call.tolerance is not None:
            raise GenError(
                f"case '{case_id}': a tolerance is given for '{call.function}' without an expected result",
                reason="tolerance_without_expected",
            )
        # Nothing reads the result, so no variable holds it: an unused variable is a
        # warning that -Werror turns into a failed build.
        return (f"(void){invocation}" if returns_value else invocation,)
    call_line = f"{signature.return_type} ectt_uut_result = {invocation}" if returns_value else invocation

    kind = scalar_kind(signature.return_type, types)
    if kind is None:
        raise GenError(
            f"case '{case_id}': the UUT call for '{call.function}' returns "
            f"'{signature.return_type}'; only integer, _Bool, enum and float/double "
            "results can be compared here",
            reason="unsupported_uut_result_type",
        )
    return (
        call_line,
        *_comparison_lines(
            assertion="result",
            actual="ectt_uut_result",
            expected=call.expected_result,
            kind=kind,
            tolerance=call.tolerance,
            what=f"the result of '{call.function}'",
            case_id=case_id,
        ),
    )


def _c_string_literal(text: str, what: str) -> str:
    if not _SAFE_CASE_ID.match(text):
        raise GenError(
            f"{what} {text!r} is not safe for generated C (allowed: letters, digits, '_', '.', '-'; max 64)",
            reason="unsafe_case_id",
        )
    return f'"{text}"'


def _assigned_names(renders: tuple[TestCaseRender, ...]) -> tuple[tuple[TestCaseRender, str], ...]:
    """The one deterministic case-id -> function-name mapping for all renderers.

    Every renderer must use this mapping so a case is named identically in its
    definition and in every invocation; two case ids that map to one name are
    refused instead of silently merged.
    """
    taken: set[str] = set()
    assigned: list[tuple[TestCaseRender, str]] = []
    for render in renders:
        if not _SAFE_CASE_ID.match(render.case_id):
            raise GenError(
                f"case id {render.case_id!r} is not safe for generated C "
                "(allowed: letters, digits, '_', '.', '-'; max 64)",
                reason="unsafe_case_id",
            )
        name = "ectt_case_" + re.sub(r"[^A-Za-z0-9_]", "_", render.case_id)
        if name in taken:
            raise GenError(
                f"two case ids map to the generated function name '{name}'",
                reason="duplicate_case_function",
            )
        taken.add(name)
        assigned.append((render, name))
    return tuple(assigned)


def case_render(
    case: StubbedCase,
    signatures: dict[str, FunctionSignature],
    *,
    types: dict[str, TypeModel] | None = None,
    call_lines: tuple[str, ...] = (),
) -> TestCaseRender:
    """Render one case's stub programming and expectation checks.

    ``signatures`` maps stub function names to their signatures; every stub
    spec must name one of them (the stub unit must be generated for the same
    set). Setup lines come from ``render_stub_setup`` and expectation
    expressions from ``render_stub_expectations`` — the WP-GEN-07 semantics,
    not a re-implementation.
    """
    setup: list[str] = []
    expressions: list[str] = []
    checks: list[str] = []
    for spec in case.stubs:
        signature = signatures.get(spec.name)
        if signature is None:
            raise GenError(
                f"case '{case.case_id}' programs stub '{spec.name}', which is not in the stub set",
                reason="unknown_stub",
            )
        try:
            setup.extend(render_stub_setup(signature, spec, types=types))
            expressions.extend(render_stub_expectations(signature, spec))
        except GenError as exc:
            raise GenError(f"case '{case.case_id}': {exc.message}", reason=exc.reason) from exc
        checks.extend(_argument_check_lines(spec, signature, types, case.case_id))
    if case.call_order:
        for name in case.call_order:
            signature = signatures.get(name)
            if signature is None:
                raise GenError(
                    f"case '{case.case_id}' has '{name}' in its call order, which is not in the stub set",
                    reason="unknown_stub",
                )
            try:
                render_stub_setup(signature, StubSpec(name, "default"), types=types)
            except GenError as exc:
                raise GenError(f"case '{case.case_id}': {exc.message}", reason=exc.reason) from exc
        # The state reset is registered after the first case's setup has run, so a hand-written
        # test's calls can still be in the order log. A clean log keeps what a setup hook programmed.
        setup.insert(0, "if (ectt_stub_global_call_count() != 0u) { ectt_stub_reset_all(); }")
        checks.extend(_call_order_lines(case.call_order))
    return TestCaseRender(
        case_id=case.case_id,
        setup_lines=tuple(setup),
        expectation_expressions=tuple(expressions),
        call_lines=(*call_lines, *checks),
    )


def render_state_reset_registration(stubbed: bool) -> tuple[str, ...]:
    """The generated function registering ``ectt_stub_reset_all`` as a state reset.

    Called once per suite by the back-ends; the guard makes it safe if a
    back-end calls it from a per-test setup instead. Without stubs there is
    nothing to register and nothing is emitted.
    """
    if not stubbed:
        return ()
    return (
        f"static void {STATE_RESET_REGISTRATION_NAME}(void)",
        "{",
        "    static unsigned ectt_generated_resets_done = 0;",
        "    if (ectt_generated_resets_done) { return; }",
        "    ectt_generated_resets_done = 1;",
        "    ectt_register_state_reset(ectt_stub_reset_all);",
        "}",
    )


def render_case_functions(
    renders: tuple[TestCaseRender, ...],
    *,
    stubbed: bool,
) -> str:
    """Shape the rendered cases into the per-case C section of a harness.

    Deterministic: cases keep input order, one ``static`` function per case
    plus (when stubs are generated) the state-reset registration function.
    A failed expectation is reported through ``ectt_fail`` with the expected
    and the actual call count; ``ectt_number_token`` (protocol block) renders
    the number as a protocol token, so the host reader gets a real FAILURE
    record, not a lost check.
    """
    lines: list[str] = ["/* ectt:generated-cases - one function per case; do not edit. */"]
    lines.extend(render_state_reset_registration(stubbed))
    if any(f"{_VALUE_TOKEN}(" in line for render in renders for line in render.call_lines):
        lines.extend(_VALUE_TOKEN_DEFINITION)
    for render, name in _assigned_names(renders):
        literal = _c_string_literal(render.case_id, "case id")
        lines.append("")
        lines.append(f"static void {name}(void)")
        lines.append("{")
        lines.append(f"    ectt_begin_test({literal});")
        lines.extend(f"    {line}" for line in render.setup_lines)
        lines.extend(f"    {line}" for line in render.call_lines)
        for expression in render.expectation_expressions:
            match = _CALL_COUNT_RE.match(expression)
            if match is None:
                raise GenError(
                    f"expectation expression is not a generated call-count check: {expression!r}",
                    reason="unexpected_expectation",
                )
            stub_name, expected = match.group(1), match.group(2)
            count_call = f"ectt_stub_{stub_name}_call_count()"
            lines.append(f"    if (!({expression})) {{")
            lines.append(
                f'        ectt_fail("{stub_name}_expect_calls", "{expected}", '
                f"ectt_number_token({count_call}), "
                f'"{GENERATED_FILE_TOKEN}", 1u);'
            )
            lines.append("    }")
        lines.append("    ectt_end_test();")
        lines.append("}")
    lines.append("")
    return "\n".join(lines)


def render_case_runner(renders: tuple[TestCaseRender, ...], *, stubbed: bool) -> str:
    """The function that runs the cases of a harness translation unit.

    The case functions are ``static``; without a caller in the same unit they
    are dead code (and ``-Werror=unused-function``). Each case runs between the
    harness setup and teardown, so no case sees what an earlier one recorded.
    """
    lines = [f"void {CASE_RUNNER_NAME}(void);", f"void {CASE_RUNNER_NAME}(void)", "{"]
    if stubbed:
        lines.append(f"    {STATE_RESET_REGISTRATION_NAME}();")
    for _render, name in _assigned_names(renders):
        lines += ["    ectt_run_setup();", f"    {name}();", "    ectt_run_teardown();"]
    lines += ["}", ""]
    return "\n".join(lines)


def render_selectable_cases(cases: Sequence[StubbedCase], *, stubbed: bool) -> str:
    """A marker and a callable entry point per case that carries a digest.

    The marker ``/* ectt:case <id> <function> <digest> */`` is what the host
    build reads to list the cases and bind their results (``ectt.bld``). The
    entry point opens and closes no test: the case function does that itself.
    """
    renders = tuple(TestCaseRender(case.case_id, (), ()) for case in cases)
    lines: list[str] = []
    for case, (_render, name) in zip(cases, _assigned_names(renders), strict=True):
        if case.digest is None:
            continue
        entry = name.replace("ectt_case_", "ectt_run_case_", 1)
        lines += [
            f"/* ectt:case {case.case_id} {entry} {case.digest} */",
            f"void {entry}(void);",
            f"void {entry}(void)",
            "{",
        ]
        if stubbed:
            lines.append(f"    {STATE_RESET_REGISTRATION_NAME}();")
        lines += [f"    {name}();", "}"]
    return "".join(f"{line}\n" for line in lines)


def render_harness_interface_header(stubbed: bool) -> str:
    """The ``ectt_harness.h`` the generated translation units share.

    The framework back-end file includes this header (the templates say so);
    it declares the protocol API the per-case functions call, the setup/teardown
    entry points the framework hooks call, and — when stubs are generated —
    the programmable-stub header. Without it the back-end output cannot parse
    or link against the harness translation unit.
    """
    lines = [
        "/* ectt_harness.h - shared interface of the generated harness units. */",
        "#ifndef ECTT_HARNESS_H",
        "#define ECTT_HARNESS_H",
        "",
    ]
    if stubbed:
        lines += ['#include "ectt_stubs.h"', ""]
    lines += [
        "void ectt_begin_test(const char *test_id);",
        "void ectt_fail(const char *assertion, const char *expected, const char *actual,",
        "               const char *file, unsigned line);",
        "void ectt_end_test(void);",
        "int ectt_register_state_reset(void (*fn)(void));",
        "const char *ectt_number_token(unsigned long value);",
        "void ectt_run_setup(void);",
        "void ectt_run_teardown(void);",
        "",
        "#endif",
        "",
    ]
    return "\n".join(lines)


def render_back_end_sections(
    renders: tuple[TestCaseRender, ...],
    *,
    backend_id: str,
    stubbed: bool,
) -> CaseSections:
    """The per-case C section and the ``{test_invocations}`` body for one back-end.

    Unity runs the case functions directly from ``run_all_tests``, after
    registering the state resets once. cmocka test functions take
    ``void **state``, so the glue renders one wrapper per case and lists them
    as ``cmocka_unit_test`` entries.
    """
    core = render_case_functions(renders, stubbed=stubbed)
    assigned = _assigned_names(renders)
    if not renders:
        return CaseSections(case_section="", test_invocations="")
    if backend_id == "unity":
        invocations = [f"    {STATE_RESET_REGISTRATION_NAME}();"]
        invocations.extend(f"    {name}();" for _render, name in assigned)
        return CaseSections(case_section=core, test_invocations="\n".join(invocations))
    if backend_id == "cmocka":
        wrappers: list[str] = []
        entries: list[str] = []
        for _render, name in assigned:
            wrapper = name.replace("ectt_case_", "ectt_cmocka_", 1)
            wrappers.append(f"static void {wrapper}(void **state)")
            wrappers.append("{")
            wrappers.append("    (void)state;")
            wrappers.append(f"    {name}();")
            wrappers.append("}")
            entries.append(f"    cmocka_unit_test({wrapper}),")
        return CaseSections(
            case_section=core + "\n" + "\n".join(wrappers) + "\n",
            test_invocations="\n".join(entries),
        )
    raise GenError(
        f"no per-case rendering is defined for back-end '{backend_id}'",
        reason="unsupported_backend_for_cases",
    )
