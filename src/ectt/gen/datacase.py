# implements: TOOL-TCD-020, TOOL-TCD-040
"""Data-driven test cases (``.tests``) to the generator's ``StubbedCase`` (issue #434).

Only what the generated C can carry out is converted: the parameter values, a
scalar return expectation, initial and expected values of the unit's scalar
non-static globals (with an absolute tolerance for a floating expectation) and
the stub specs. Anything else a case asks for is refused by name, so a case
never passes because part of it was dropped.

Satisfies: TOOL-TCD-020, TOOL-TCD-040.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from ectt.ana.model import TypeModel
from ectt.gen.errors import GenError
from ectt.gen.globals import MECHANISM_NOT_REACHABLE, GlobalExposure
from ectt.gen.harness import ExposedFunction
from ectt.gen.stubctl import _checked_value
from ectt.gen.testbody import GlobalValue, StubbedCase, UutCall, scalar_kind
from ectt.tcm.datacases import DataDrivenTestCase

__all__ = ["global_refusal", "stubbed_cases", "variables_by_name"]

_IDENTIFIER = re.compile(r"^[A-Za-z_]\w*$")


def _unsupported(case: DataDrivenTestCase) -> list[tuple[str, str]]:
    """(reason, what) for every field of the case that cannot be rendered."""
    found: list[tuple[str, str]] = []
    if case.expected.out_parameters:
        found.append(("unsupported_out_parameters", "expected.out_parameters"))
    if isinstance(case.expected.return_value, Mapping):
        found.append(("unsupported_composite_return", "a composite expected.return"))
    for target, spec in case.expected.comparison.items():
        compared = target == "return" or target in case.expected.global_finals
        if not compared or set(spec) != {"absolute"}:
            found.append(
                (
                    "unsupported_comparison",
                    f"expected.comparison.{target} "
                    "(only absolute, for the return or an expected global)",
                )
            )
    return found


def global_refusal(
    name: str,
    variable: GlobalExposure | None,
    types: Mapping[str, TypeModel],
    *,
    is_input: bool,
) -> tuple[str, str] | None:
    """(reason, why) when a case cannot set (``is_input``) or check the global, else None."""
    if not _IDENTIFIER.match(name):
        return "unsupported_global_path", "a member or element; only whole scalars"
    if variable is None:
        return "unknown_global", "which the unit does not define"
    if variable.storage_class == "static":
        return "static_global", "which is static, so the harness cannot reach it"
    if variable.mechanism == MECHANISM_NOT_REACHABLE:
        return "unsupported_global_type", "whose type the analysis did not record"
    if scalar_kind(variable.c_type, types) is None:
        return "unsupported_global_type", f"of type '{variable.c_type}', not a scalar"
    if is_input and "const" in variable.c_type.split():
        return "const_global", "which is const and cannot be set"
    return None


def variables_by_name(variables: Sequence[GlobalExposure]) -> dict[str, GlobalExposure]:
    """One exposure per name; an ``extern`` redeclaration of a static variable leaves it static."""
    known: dict[str, GlobalExposure] = {}
    for variable in variables:
        if variable.name not in known or variable.storage_class == "static":
            known[variable.name] = variable
    return known


def _unsupported_globals(
    case: DataDrivenTestCase,
    variables: Mapping[str, GlobalExposure],
    types: Mapping[str, TypeModel],
) -> list[tuple[str, str]]:
    """(reason, what) for every global of the case that the harness cannot use."""
    found: list[tuple[str, str]] = []
    for field, values in (
        ("inputs.globals", case.inputs.global_inits),
        ("expected.globals", case.expected.global_finals),
    ):
        for name in sorted(values):
            refusal = global_refusal(name, variables.get(name), types, is_input=field == "inputs.globals")
            if refusal is None:
                continue
            reason, why = refusal
            # "'name' of type ..." reads without a comma.
            joiner = " " if why.startswith("of ") else ", "
            found.append((reason, f"{field} '{name}'{joiner}{why}"))
    return found


def _expected_value(value: str, what: str) -> str:
    text = _checked_value(value, what)
    # The expectation is also written into a C string literal.
    if '"' in text or "\\" in text:
        raise GenError(f"{what} contains a quote or backslash", reason="unsafe_value")
    return text


def _convert(
    case: DataDrivenTestCase,
    function: ExposedFunction,
    variables: Mapping[str, GlobalExposure],
) -> StubbedCase:
    names = [name for _type, name in function.parameters]
    given = case.inputs.parameters
    missing = [name for name in names if name not in given]
    unknown = sorted(set(given) - set(names))
    if missing or unknown:
        raise GenError(
            f"case '{case.case_id}': inputs.parameters of '{function.name}' "
            f"missing {missing}, unknown {unknown}",
            reason="parameter_mismatch",
        )
    arguments = tuple(
        _checked_value(given[name], f"case '{case.case_id}': parameter '{name}'") for name in names
    )
    expected = case.expected.return_value
    if isinstance(expected, str):
        expected = _expected_value(expected, f"case '{case.case_id}': expected.return")
    else:
        expected = None

    def tolerance(target: str) -> str | None:
        return case.expected.comparison.get(target, {}).get("absolute")

    # Sorted: the digest ignores key order, so the generated C must too.
    inits = tuple(
        GlobalValue(
            name,
            variables[name].c_type,
            _checked_value(value, f"case '{case.case_id}': inputs.globals '{name}'"),
        )
        for name, value in sorted(case.inputs.global_inits.items())
    )
    finals = tuple(
        GlobalValue(
            name,
            variables[name].c_type,
            _expected_value(value, f"case '{case.case_id}': expected.globals '{name}'"),
            tolerance(name),
        )
        for name, value in sorted(case.expected.global_finals.items())
    )
    return StubbedCase(
        case_id=case.case_id,
        stubs=case.stubs,
        call=UutCall(function.name, arguments, expected, tolerance("return")),
        digest=case.content_digest,
        global_inits=inits,
        global_expectations=finals,
    )


def stubbed_cases(
    cases: Sequence[DataDrivenTestCase],
    *,
    unit_path: str,
    functions: Sequence[ExposedFunction],
    variables: Sequence[GlobalExposure] = (),
    types: Mapping[str, TypeModel] | None = None,
) -> tuple[StubbedCase, ...]:
    """Convert the cases of one unit; every unrenderable field is reported at once."""
    exposed = {function.name: function for function in functions}
    known = variables_by_name(variables)
    refusals: list[tuple[str, str]] = []
    for case in cases:
        if case.unit != unit_path:
            refusals.append(("unit_mismatch", f"case '{case.case_id}' is for unit '{case.unit}'"))
        elif case.function not in exposed:
            refusals.append(
                (
                    "unknown_uut_function",
                    f"case '{case.case_id}' calls '{case.function}', which the unit does not expose",
                )
            )
        refusals.extend(
            (reason, f"case '{case.case_id}' uses {what}")
            for reason, what in (*_unsupported(case), *_unsupported_globals(case, known, types or {}))
        )
    if refusals:
        raise GenError(
            "cannot render the test cases: " + "; ".join(what for _reason, what in refusals),
            reason=refusals[0][0],
        )
    return tuple(_convert(case, exposed[case.function], known) for case in cases)
