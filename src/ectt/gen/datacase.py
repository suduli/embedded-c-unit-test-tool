# implements: TOOL-TCD-020, TOOL-TCD-040
"""Data-driven test cases (``.tests``) to the generator's ``StubbedCase`` (issue #434).

Only what the generated C can carry out is converted: the parameter values, a
scalar return expectation (with an absolute tolerance for a floating result)
and the stub specs. Anything else a case asks for is refused by name, so a
case never passes because part of it was dropped.

Satisfies: TOOL-TCD-020, TOOL-TCD-040.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ectt.gen.errors import GenError
from ectt.gen.harness import ExposedFunction
from ectt.gen.stubctl import _checked_value
from ectt.gen.testbody import StubbedCase, UutCall
from ectt.tcm.datacases import DataDrivenTestCase

__all__ = ["stubbed_cases"]


def _unsupported(case: DataDrivenTestCase) -> list[tuple[str, str]]:
    """(reason, what) for every field of the case that cannot be rendered."""
    found = [
        (reason, field)
        for reason, field, value in (
            ("unsupported_global_inits", "inputs.globals", case.inputs.global_inits),
            ("unsupported_global_expectations", "expected.globals", case.expected.global_finals),
            ("unsupported_out_parameters", "expected.out_parameters", case.expected.out_parameters),
        )
        if value
    ]
    if isinstance(case.expected.return_value, Mapping):
        found.append(("unsupported_composite_return", "a composite expected.return"))
    for target, spec in case.expected.comparison.items():
        if target != "return" or set(spec) != {"absolute"}:
            found.append(
                ("unsupported_comparison", f"expected.comparison.{target} (only return: absolute)")
            )
    return found


def _convert(case: DataDrivenTestCase, function: ExposedFunction) -> StubbedCase:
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
        expected = _checked_value(expected, f"case '{case.case_id}': expected.return")
        # The expectation is also written into a C string literal.
        if '"' in expected or "\\" in expected:
            raise GenError(
                f"case '{case.case_id}': expected.return contains a quote or backslash",
                reason="unsafe_value",
            )
    else:
        expected = None
    tolerance = case.expected.comparison.get("return", {}).get("absolute")
    return StubbedCase(
        case_id=case.case_id,
        stubs=case.stubs,
        call=UutCall(function.name, arguments, expected, tolerance),
        digest=case.content_digest,
    )


def stubbed_cases(
    cases: Sequence[DataDrivenTestCase],
    *,
    unit_path: str,
    functions: Sequence[ExposedFunction],
) -> tuple[StubbedCase, ...]:
    """Convert the cases of one unit; every unrenderable field is reported at once."""
    exposed = {function.name: function for function in functions}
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
            (reason, f"case '{case.case_id}' uses {what}") for reason, what in _unsupported(case)
        )
    if refusals:
        raise GenError(
            "cannot render the test cases: " + "; ".join(what for _reason, what in refusals),
            reason=refusals[0][0],
        )
    return tuple(_convert(case, exposed[case.function]) for case in cases)
