# implements: TOOL-ATG-010, TOOL-ATG-020, TOOL-ATG-100, DSN-ATG-020
"""CBMC adapter: a function and a coverage criterion in, input vectors out (WP-ATG-02).

Design: ``design/ATG-cbmc-adapter-proposal.md``. Three steps:

* :func:`build_driver` writes a C file that includes the unit, gives every input a
  non-deterministic value recorded with ``__CPROVER_input``, and calls the function once.
  Each external callee becomes a stub with a non-deterministic return value.
* :func:`run_cbmc` runs a separately installed ``cbmc`` on it.
* :func:`parse_cbmc_output` turns the test suite CBMC prints into ``GenerationCandidate``
  records. CBMC's values are inputs only: expected results come from running the case
  through the validation port (``ectt.atg.lifecycle``).

What the adapter cannot do is refused by name, never skipped silently.

Satisfies: TOOL-ATG-010, TOOL-ATG-020, TOOL-ATG-100.
"""

from __future__ import annotations

import json
import math
import re
import struct
import subprocess
import sys
import tempfile
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ectt.ana.model import AnalysisModel, AnalysisUnit, FunctionModel, TypeModel
from ectt.atg.capabilities import EngineCapabilities
from ectt.atg.errors import AtgError
from ectt.atg.lifecycle import GenerationCandidate
from ectt.core.determinism import stable_id
from ectt.tcm.datacases import StubSpec, TestCaseInputs

__all__ = [
    "CBMC_CRITERIA",
    "CbmcGoal",
    "CbmcResult",
    "Driver",
    "StubSignature",
    "build_driver",
    "cbmc_capabilities",
    "parse_cbmc_output",
    "run_cbmc",
]

CBMC_CRITERIA: tuple[str, ...] = ("branch", "condition", "decision", "location", "mcdc")
_ENTRY = "ectt_cbmc_driver"
_INTEGER = re.compile(r"^(-?\d+)[uUlL]*$")


def cbmc_capabilities() -> EngineCapabilities:
    """What this adapter declares it does not handle (no run has shown otherwise)."""
    return EngineCapabilities("cbmc", frozenset({"concurrency", "inline_assembly"}))


class StubSignature(Protocol):
    """The signature of one external function (``ectt.gen``'s record has this shape).

    Declared here because generation components do not import one another.
    """

    @property
    def name(self) -> str: ...

    @property
    def return_type(self) -> str: ...

    @property
    def parameters(self) -> tuple[tuple[str, str], ...]: ...  # (C type, name)


@dataclass(frozen=True)
class Driver:
    """The generated C file and what is needed to read CBMC's answer to it."""

    unit: str
    function: str
    text: str


@dataclass(frozen=True)
class CbmcGoal:
    """One coverage goal of the function under test.

    ``reached`` False means *not reached within the loop bound*, not unreachable.
    """

    goal_id: str
    description: str
    line: int
    reached: bool


@dataclass(frozen=True)
class CbmcResult:
    """The goals, the candidates, and the tests that could not become candidates."""

    version: str
    goals: tuple[CbmcGoal, ...]
    candidates: tuple[GenerationCandidate, ...]
    #: Goal ids per candidate id.
    covers: Mapping[str, tuple[str, ...]]
    unusable_tests: tuple[str, ...] = ()


def _refuse(message: str, reason: str) -> AtgError:
    return AtgError(message, reason=reason)


def _base_type(ref: str, types: Mapping[str, TypeModel]) -> TypeModel | None:
    """The type behind ``ref`` with typedefs followed."""
    seen: set[str] = set()
    key = ref.removeprefix("ref:")
    while key not in seen:
        seen.add(key)
        model = types.get(key)
        if model is None or model.kind != "typedef" or not model.underlying_type:
            return model
        key = model.underlying_type.removeprefix("ref:")
    return None


def _scalar_spelling(ref: str, types: Mapping[str, TypeModel]) -> str | None:
    """How to declare a local of an integer, floating or enum type; None for any other."""
    base = _base_type(ref, types)
    if base is None or base.kind not in ("builtin", "enum") or base.name == "void":
        return None
    declared = types[ref.removeprefix("ref:")]
    if declared.kind == "typedef":
        return declared.name
    if base.kind == "enum":
        return None if base.is_anonymous else f"enum {base.name}"
    return base.name


def _is_void(ref: str, types: Mapping[str, TypeModel]) -> bool:
    model = _base_type(ref, types)
    return model is not None and model.kind == "builtin" and model.name == "void"


def _global_lvalues(expression: str, ref: str, types: Mapping[str, TypeModel], seen: frozenset[str]) -> list[str]:
    """The expressions to record for one global: arrays element by element."""
    model = _base_type(ref, types)
    if model is not None and model.kind == "array" and model.element_type and model.size:
        found: list[str] = []
        for index in range(model.size):
            found.extend(_global_lvalues(f"{expression}[{index}]", model.element_type, types, seen))
        return found
    _require_plain(ref, types, seen, expression)
    return [expression]


def _require_plain(ref: str, types: Mapping[str, TypeModel], seen: frozenset[str], where: str) -> None:
    """Refuse a value that holds a pointer or an unknown type."""
    model = _base_type(ref, types)
    if model is None or model.kind in ("pointer", "function_pointer") or (model.kind == "array" and not model.size):
        raise _refuse(f"'{where}' is a pointer or has no known type; CBMC inputs cannot set it", "unsupported_global")
    if model.kind == "array" and model.element_type:
        _require_plain(model.element_type, types, seen, where)
    if model.kind in ("struct", "union") and ref not in seen:
        for member in model.members:
            _require_plain(member.type, types, seen | {ref}, f"{where}.{member.name}")


def _reachable(unit: AnalysisUnit, function: str) -> tuple[FunctionModel, ...]:
    """The function and every function of the unit it calls, directly or not."""
    by_name = {item.name: item for item in unit.functions}
    if function not in by_name:
        raise _refuse(f"'{function}' is not defined in '{unit.path}'", "unknown_function")
    seen = {function}
    pending = [function]
    while pending:
        for call in by_name[pending.pop()].calls:
            if call.via != "direct":
                raise _refuse(f"'{function}' reaches an indirect call at line {call.line}", "indirect_call")
            if call.callee in by_name and call.callee not in seen:
                seen.add(call.callee)
                pending.append(call.callee)
    return tuple(by_name[name] for name in sorted(seen))


def build_driver(
    model: AnalysisModel,
    *,
    unit_path: str,
    function: str,
    stubs: Sequence[StubSignature] = (),
) -> Driver:
    """The driver for one function; refuses by name what it cannot set up."""
    unit = next((item for item in model.units if item.path == unit_path and item.status == "parsed"), None)
    if unit is None:
        raise _refuse(f"'{unit_path}' is not a parsed unit of the model", "unknown_unit")
    reached = _reachable(unit, function)
    target = next(item for item in reached if item.name == function)
    types = model.types

    signatures = {signature.name: signature for signature in stubs}
    external = sorted({c.callee for f in reached for c in f.calls if c.classification in ("external", "unresolved")})
    missing = [name for name in external if name not in signatures]
    if missing:
        raise _refuse(f"no stub signature for external function(s): {', '.join(missing)}", "missing_stub")

    lines = [f"/* Generated by ectt for CBMC: {function} in {unit_path}. */", f'#include "{unit_path}"']
    for name in external:
        signature = signatures[name]
        returns = signature.return_type.strip()
        if "*" in returns or "[" in returns:
            raise _refuse(f"stub '{name}' returns a pointer", "unsupported_stub_return")
        parameters = ", ".join(f"{kind} {label}" for kind, label in signature.parameters) or "void"
        lines += ["", f"{returns} {name}({parameters})", "{"]
        lines += [f"    (void){label};" for _, label in signature.parameters]
        if returns != "void":
            lines += [
                f"    {returns} ectt_return;",
                f'    __CPROVER_input("stub:{name}", ectt_return);',
                "    return ectt_return;",
            ]
        lines.append("}")

    lines += ["", f"void {_ENTRY}(void)", "{"]
    arguments: list[str] = []
    for index, parameter in enumerate(target.parameters):
        spelled = _scalar_spelling(parameter.type, types)
        if spelled is None:
            raise _refuse(
                f"parameter '{parameter.name}' of '{function}' is not an integer, floating or enum value",
                "unsupported_parameter",
            )
        argument = f"ectt_arg{index}"
        arguments.append(argument)
        lines += [f"    {spelled} {argument};", f'    __CPROVER_input("param:{parameter.name}", {argument});']

    declared = {variable.name: variable for variable in unit.global_variables}
    for name in sorted({access.name for item in reached for access in item.globals}):
        variable = declared.get(name)
        if variable is None:
            raise _refuse(f"global '{name}' is not defined in the unit", "unsupported_global")
        if variable.is_const:
            continue
        values = _global_lvalues(name, variable.type, types, frozenset())
        lines.append(f"    __CPROVER_havoc_object(&{name});")
        lines += [f'    __CPROVER_input("global:{value}", {value});' for value in values]

    call = f"{function}({', '.join(arguments)})"
    lines.append(f"    {call};" if _is_void(target.return_type, types) else f"    (void){call};")
    lines.append("}")
    return Driver(unit=unit_path, function=function, text="\n".join(lines) + "\n")


def _scalar_text(value: Mapping[str, Any]) -> str | None:
    """One CBMC scalar as a C literal; None when it has none (infinity, NaN)."""
    bits = str(value.get("binary", ""))
    if value.get("name") == "float":
        width = len(bits)
        if width not in (32, 64):
            return None
        raw = int(bits, 2).to_bytes(width // 8, "big")
        number = struct.unpack(">f" if width == 32 else ">d", raw)[0]
        return repr(number) if math.isfinite(number) else None
    data = str(value.get("data", ""))
    if data in ("TRUE", "FALSE"):
        return "1" if data == "TRUE" else "0"
    match = _INTEGER.match(data)
    if match:
        return match.group(1)
    if not bits:
        return None
    # A character ('z') or an enumerator (/*enum*/ON): read the bits, signed.
    number = int(bits, 2)
    return str(number - (1 << len(bits)) if bits[0] == "1" else number)


def _flatten(path: str, value: Mapping[str, Any], out: dict[str, str]) -> bool:
    """Add the leaves of one CBMC value under ``path``; False when one is unusable."""
    if "members" in value:
        return all(
            _flatten(f"{path}.{member['name']}", member["value"], out)
            for member in value["members"]
            if not str(member["name"]).startswith("$")
        )
    if "member" in value:
        return _flatten(f"{path}.{value['member']['name']}", value["member"]["value"], out)
    if "elements" in value:
        return all(_flatten(f"{path}[{item['index']}]", item["value"], out) for item in value["elements"])
    if value.get("name") in ("pointer", "unknown"):
        return False
    text = _scalar_text(value)
    if text is None:
        return False
    out[path] = text
    return True


def _candidate(driver: Driver, inputs: Sequence[Mapping[str, Any]]) -> GenerationCandidate | None:
    parameters: dict[str, str] = {}
    global_inits: dict[str, str] = {}
    returns: dict[str, list[str]] = {}
    for item in inputs:
        kind, _, name = str(item["id"]).partition(":")
        if kind == "stub":
            text = _scalar_text(item["value"])
            if text is None:
                return None
            returns.setdefault(name, []).append(text)
        elif kind in ("param", "global") and not _flatten(
            name, item["value"], parameters if kind == "param" else global_inits
        ):
            return None
    stubs = tuple(
        StubSpec(name=name, mode="sequence" if len(values) > 1 else "fixed", returns=tuple(values))
        for name, values in sorted(returns.items())
    )
    stub_view = [[stub.name, list(stub.returns)] for stub in stubs]
    return GenerationCandidate(
        candidate_id=stable_id("cbmc", driver.unit, driver.function, parameters, global_inits, stub_view),
        unit=driver.unit,
        function=driver.function,
        inputs=TestCaseInputs(parameters=parameters, global_inits=global_inits),
        stubs=stubs,
    )


def parse_cbmc_output(text: str, driver: Driver) -> CbmcResult:
    """Read ``cbmc --cover ... --show-test-suite --json-ui`` output."""
    try:
        entries = json.loads(text)
        errors = [e["messageText"] for e in entries if e.get("messageType") == "ERROR"]
        if errors:
            raise _refuse(f"CBMC reported: {'; '.join(errors)}", "engine_error")
        version = next(e["program"] for e in entries if "program" in e)
        suite = next(e for e in entries if "tests" in e)
        listing = next((e for e in entries if "goals" in e), suite)
        goals = tuple(
            CbmcGoal(
                goal_id=goal["goal"],
                description=goal["description"],
                line=int(goal["sourceLocation"]["line"]),
                reached=goal["status"] == "satisfied",
            )
            for goal in listing["goals"]
            if goal["sourceLocation"].get("function") == driver.function
        )
        own = {goal.goal_id for goal in goals}
        candidates: dict[str, GenerationCandidate] = {}
        covers: dict[str, set[str]] = {}
        unusable: list[str] = []
        for number, test in enumerate(suite["tests"], start=1):
            candidate = _candidate(driver, test["inputs"])
            covered = own.intersection(test["coveredGoals"])
            if candidate is None:
                unusable.append(f"test {number}: a value has no C literal (goals {', '.join(sorted(covered))})")
                continue
            candidates.setdefault(candidate.candidate_id, candidate)
            covers.setdefault(candidate.candidate_id, set()).update(covered)
    except (ValueError, KeyError, TypeError, StopIteration) as exc:
        raise _refuse(f"CBMC output was not understood: {type(exc).__name__}", "unreadable_engine_output") from exc
    return CbmcResult(
        version=str(version),
        goals=goals,
        candidates=tuple(candidates.values()),
        covers={key: tuple(sorted(value)) for key, value in covers.items()},
        unusable_tests=tuple(unusable),
    )


# implements: TOOL-ATG-090
def candidates_for_lines(
    result: CbmcResult, lines: Collection[int]
) -> tuple[tuple[GenerationCandidate, ...], tuple[int, ...]]:
    """The candidates that reach uncovered ``lines``, and the lines none reaches.

    ``lines`` are the decision lines a coverage run left uncovered. A candidate is
    kept only if it adds a goal on one of them that no earlier one had. A missed
    line has no goal reached within the loop bound; that does not prove it unreachable.
    """
    wanted = {goal.goal_id: goal.line for goal in result.goals if goal.line in lines}
    chosen: list[GenerationCandidate] = []
    done: set[str] = set()
    for candidate in result.candidates:
        new = wanted.keys() & set(result.covers.get(candidate.candidate_id, ())) - done
        if new:
            chosen.append(candidate)
            done |= new
    reached = {wanted[goal_id] for goal_id in done}
    return tuple(chosen), tuple(sorted(set(lines) - reached))


def _memory_limiter(limit_mb: int) -> Callable[[], None]:
    def apply() -> None:
        if sys.platform != "win32":
            import resource

            size = limit_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (size, size))

    return apply


def run_cbmc(
    driver: Driver,
    *,
    source_root: Path,
    criterion: str = "mcdc",
    unwind: int = 8,
    include_dirs: Sequence[str] = (),
    defines: Sequence[str] = (),
    time_limit_s: float = 60.0,
    memory_limit_mb: int | None = None,
    executable: str = "cbmc",
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> CbmcResult:
    """Run CBMC on the driver and read the result.

    On Windows CBMC needs Visual Studio's ``cl.exe`` as preprocessor, and a memory
    limit is not available. A run that exceeds a limit yields no vectors.
    """
    if criterion not in CBMC_CRITERIA:
        raise _refuse(f"unknown coverage criterion '{criterion}'", "unknown_criterion")
    if memory_limit_mb is not None and sys.platform == "win32":
        raise _refuse("a memory limit is not available on Windows", "memory_limit_unavailable")
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "ectt_cbmc_driver.c"
        path.write_text(driver.text, encoding="utf-8")
        argv = [executable, str(path), "--function", _ENTRY, "--cover", criterion, "--show-test-suite"]
        argv += ["--unwind", str(unwind), "--json-ui", "-I", str(source_root.resolve())]
        for folder in include_dirs:
            argv += ["-I", folder]
        for definition in defines:
            argv += ["-D", definition]
        limits: dict[str, Any] = {}
        if memory_limit_mb is not None:
            limits["preexec_fn"] = _memory_limiter(memory_limit_mb)
        try:
            completed = runner(
                argv,
                cwd=str(source_root),
                capture_output=True,
                text=True,
                timeout=time_limit_s,
                check=False,
                **limits,
            )
        except FileNotFoundError as exc:
            raise _refuse(
                f"'{executable}' was not found; CBMC is installed separately", "engine_not_found"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise _refuse(f"CBMC exceeded the {time_limit_s} s time limit", "time_limit") from exc
    if not completed.stdout.lstrip().startswith("["):
        raise _refuse(f"CBMC exited {completed.returncode} without a report", "engine_error")
    return parse_cbmc_output(completed.stdout, driver)
