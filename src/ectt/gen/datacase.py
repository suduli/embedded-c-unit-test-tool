# implements: TOOL-TCD-020, TOOL-TCD-040, TOOL-UIX-160
"""Data-driven test cases (``.tests``) to the generator's ``StubbedCase`` (issue #434).

Only what the generated C can carry out is converted: the parameter values (a
struct, union or array parameter may be given member by member, ``p.x``,
``a[0]``), a scalar return expectation, initial and expected values of the
scalar members and elements of the unit's non-static globals (with an absolute
tolerance for a floating expectation) and the stub specs. Anything else a case asks for is refused by name, so a case
never passes because part of it was dropped.

Satisfies: TOOL-TCD-020, TOOL-TCD-040.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from ectt.ana.model import TypeModel
from ectt.gen.errors import GenError
from ectt.gen.globals import MECHANISM_NOT_REACHABLE, GlobalExposure, spell_type_parts
from ectt.gen.harness import ExposedFunction
from ectt.gen.stubctl import _checked_value
from ectt.gen.testbody import (
    GlobalValue,
    LocalArgument,
    StubbedCase,
    UutCall,
    scalar_kind,
)
from ectt.tcm.datacases import DataDrivenTestCase
from ectt.tcm.errors import ValueParseError
from ectt.tcm.nested import ExpectedPath, parse_expected_path
from ectt.tcm.valueshape import COMPOSITE, Shape, leaf_shape, shape_of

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


def _path(name: str) -> ExpectedPath | None:
    try:
        return parse_expected_path(name)
    except ValueParseError:
        return None


def global_refusal(
    name: str,
    variable: GlobalExposure | None,
    types: Mapping[str, TypeModel],
    *,
    is_input: bool,
    type_ref: str = "",
    whole: bool = False,
) -> tuple[str, str] | None:
    """(reason, why) when a case cannot set (``is_input``) or check the global, else None.

    ``name`` may be a path into a structured global, followed through ``type_ref``.
    ``whole`` asks about the variable as a whole, to be given member by member.
    """
    path = _path(name)
    if path is None or not _IDENTIFIER.match(path.root):
        return "unsupported_global_path", "not a name, member or element"
    if variable is None:
        return "unknown_global", "which the unit does not define"
    if variable.storage_class == "static":
        return "static_global", "which is static, so the harness cannot reach it"
    if variable.mechanism == MECHANISM_NOT_REACHABLE:
        return "unsupported_global_type", "whose type the analysis did not record"
    spelled = variable.c_type
    shape = shape_of(type_ref, types) if type_ref else None
    if path.steps:
        leaf = None if shape is None else leaf_shape(shape, path.steps)
        if leaf is None:
            return "unsupported_global_path", "which is no member or element of its type"
        spelled = leaf["type"]
    composite = whole and not path.steps and shape is not None and shape["kind"] in COMPOSITE
    if not composite and scalar_kind(spelled, types) is None:
        return "unsupported_global_type", f"of type '{spelled}', not a scalar"
    if is_input and "const" in variable.c_type.split():
        return "const_global", "which is const and cannot be set"
    return None


def _one_member(shape: Shape, keys: Sequence[str], what: str) -> None:
    """Refuse two members of one union: C would keep only one of them."""
    chosen: dict[str, str | int] = {}
    for key in keys:
        steps = parse_expected_path(key).steps
        walked = parse_expected_path(key).root
        for depth, step in enumerate(steps):
            node = leaf_shape(shape, steps[:depth])
            if node is not None and node["kind"] == "union" and chosen.setdefault(walked, step) != step:
                raise GenError(f"{what} gives two members of the union '{walked}'", reason="ambiguous_union")
            walked += f"[{step}]" if isinstance(step, int) else f".{step}"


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
    type_refs: Mapping[str, str],
) -> list[tuple[str, str]]:
    """(reason, what) for every global of the case that the harness cannot use."""
    found: list[tuple[str, str]] = []
    for field, values in (
        ("inputs.globals", case.inputs.global_inits),
        ("expected.globals", case.expected.global_finals),
    ):
        for name in sorted(values):
            path = _path(name)
            root = path.root if path else name
            refusal = global_refusal(
                name, variables.get(root), types, is_input=field == "inputs.globals", type_ref=type_refs.get(root, "")
            )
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
    types: Mapping[str, TypeModel],
    parameter_types: Mapping[str, str],
    global_types: Mapping[str, str],
) -> StubbedCase:
    names = [name for _type, name in function.parameters]
    given = case.inputs.parameters
    members: dict[str, list[str]] = {}
    unknown = []
    for key in sorted(given):
        path = _path(key)
        if key in names:
            continue
        if path is not None and path.steps and path.root in names:
            members.setdefault(path.root, []).append(key)
        else:
            unknown.append(key)
    missing = [name for name in names if name not in given and name not in members]
    unknown += [key for name, keys in members.items() if name in given for key in keys]
    if missing or unknown:
        raise GenError(
            f"case '{case.case_id}': inputs.parameters of '{function.name}' "
            f"missing {missing}, unknown {unknown}",
            reason="parameter_mismatch",
        )
    local_arguments = tuple(
        _local_argument(case, name, members[name], types, parameter_types.get(name, ""))
        for name in names
        if name in members
    )
    arguments = tuple(
        f"ectt_arg_{name}" if name in members
        else _checked_value(given[name], f"case '{case.case_id}': parameter '{name}'")
        for name in names
    )
    expected = case.expected.return_value
    if isinstance(expected, str):
        expected = _expected_value(expected, f"case '{case.case_id}': expected.return")
    else:
        expected = None

    def tolerance(target: str) -> str | None:
        return case.expected.comparison.get(target, {}).get("absolute")

    def global_type(name: str) -> str:
        path = parse_expected_path(name)
        if not path.steps:
            return variables[name].c_type
        leaf = leaf_shape(shape_of(global_types[path.root], types), path.steps)
        assert leaf is not None  # global_refusal checked the path
        return str(leaf["type"])

    for values in (case.inputs.global_inits, case.expected.global_finals):
        for root, type_ref in global_types.items():
            paths = [key for key in values if key.startswith((f"{root}.", f"{root}["))]
            if paths:
                _one_member(shape_of(type_ref, types), paths, f"case '{case.case_id}'")

    # Sorted: the digest ignores key order, so the generated C must too.
    inits = tuple(
        GlobalValue(
            name,
            global_type(name),
            _checked_value(value, f"case '{case.case_id}': inputs.globals '{name}'"),
        )
        for name, value in sorted(case.inputs.global_inits.items())
    )
    finals = tuple(
        GlobalValue(
            name,
            global_type(name),
            _expected_value(value, f"case '{case.case_id}': expected.globals '{name}'"),
            tolerance(name),
        )
        for name, value in sorted(case.expected.global_finals.items())
    )
    return StubbedCase(
        case_id=case.case_id,
        stubs=case.stubs,
        # A blank float return keeps its tolerance for the value given later; nothing to compare yet.
        call=UutCall(
            function.name,
            arguments,
            expected,
            None
            if expected is None and scalar_kind(function.return_type, types) == "float"
            else tolerance("return"),
        ),
        digest=case.content_digest,
        global_inits=inits,
        global_expectations=finals,
        local_arguments=local_arguments,
        call_order=case.expected.call_order,
    )


def _local_argument(
    case: DataDrivenTestCase,
    name: str,
    keys: Sequence[str],
    types: Mapping[str, TypeModel],
    type_ref: str,
) -> LocalArgument:
    """The object a member-by-member parameter is built in."""
    what = f"case '{case.case_id}': parameter '{name}'"
    shape = shape_of(type_ref, types)
    parts = spell_type_parts(type_ref, types) if type_ref else None
    values = []
    for key in keys:
        leaf = leaf_shape(shape, parse_expected_path(key).steps)
        if parts is None or leaf is None or leaf["kind"] in COMPOSITE:
            raise GenError(f"{what}: '{key}' is no member or element of its type", reason="unsupported_parameter_path")
        value = _checked_value(case.inputs.parameters[key], f"{what} '{key}'")
        values.append(GlobalValue(f"ectt_arg_{key}", str(leaf["type"]), value))
    _one_member(shape, keys, what)
    assert parts is not None  # at least one key, so the loop checked it
    return LocalArgument(name, f"{parts[0]} ectt_arg_{name}{parts[1]}", tuple(values))


def stubbed_cases(
    cases: Sequence[DataDrivenTestCase],
    *,
    unit_path: str,
    functions: Sequence[ExposedFunction],
    variables: Sequence[GlobalExposure] = (),
    types: Mapping[str, TypeModel] | None = None,
    parameter_types: Mapping[str, Mapping[str, str]] | None = None,
    global_types: Mapping[str, str] | None = None,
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
            for reason, what in (*_unsupported(case), *_unsupported_globals(case, known, types or {}, global_types or {}))
        )
    if refusals:
        raise GenError(
            "cannot render the test cases: " + "; ".join(what for _reason, what in refusals),
            reason=refusals[0][0],
        )
    return tuple(
        _convert(
            case, exposed[case.function], known, types or {},
            (parameter_types or {}).get(case.function, {}), global_types or {},
        )
        for case in cases
    )
