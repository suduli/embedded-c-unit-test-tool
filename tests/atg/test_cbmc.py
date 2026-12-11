# implements: TOOL-ATG-010, TOOL-ATG-020, TOOL-ATG-100
"""The CBMC adapter, against output recorded from CBMC 6.11.0."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ectt.ana import frontend, persist
from ectt.atg.cbmc import Driver, build_driver, parse_cbmc_output, run_cbmc
from ectt.atg.errors import AtgError
from ectt.core.determinism import FixedClock
from ectt.gen.stubs import FunctionSignature

FIXTURES = Path(__file__).parent / "fixtures" / "cbmc"
needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc is not installed")


def _recorder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cbmc_record", FIXTURES / "record.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _driver(function: str) -> Driver:
    return Driver("unit.c", function, (FIXTURES / f"{function}.driver.c").read_text(encoding="utf-8"))


def _recorded(function: str) -> str:
    return (FIXTURES / f"{function}.cbmc.json").read_text(encoding="utf-8")


@needs_gcc
def test_the_recordings_match_the_drivers_generated_now() -> None:
    """verifies: TOOL-ATG-020 - a generator change forces a new recording."""
    recorder = _recorder()
    model = recorder.sample_model()
    for name in recorder.FUNCTIONS:
        driver = build_driver(model, unit_path="unit.c", function=name, stubs=recorder.STUBS)
        assert driver.text == _driver(name).text, name


def test_goals_vectors_and_stub_returns_are_read() -> None:
    """verifies: TOOL-ATG-010, TOOL-ATG-020"""
    result = parse_cbmc_output(_recorded("classify"), _driver("classify"))
    assert result.version == "CBMC 6.11.0 (cbmc-6.11.0)"
    assert len(result.goals) == 29 and all(goal.reached for goal in result.goals)
    assert result.unusable_tests == ()
    first = result.candidates[0]
    assert set(first.inputs.parameters) == {"a", "armed", "m", "key"}
    assert {"cfg.low", "cfg.flags[1]", "table[1]", "total"} <= set(first.inputs.global_inits)
    (stub,) = first.stubs
    assert (stub.name, stub.mode, len(stub.returns)) == ("sensor_read", "sequence", 2)
    assert set().union(*result.covers.values()) == {goal.goal_id for goal in result.goals}


def test_a_goal_beyond_the_loop_bound_is_reported_as_not_reached() -> None:
    """verifies: TOOL-ATG-100"""
    result = parse_cbmc_output(_recorded("spin"), _driver("spin"))
    assert [goal.description for goal in result.goals if not goal.reached] == ["block 6 branch false"]


def test_floating_inputs_are_exact_literals() -> None:
    """verifies: TOOL-ATG-020"""
    result = parse_cbmc_output(_recorded("scale"), _driver("scale"))
    values = [float(candidate.inputs.parameters["x"]) for candidate in result.candidates]
    assert min(values) <= 1.25 < max(values)


@needs_gcc
def test_the_vectors_drive_the_real_code_down_every_path(tmp_path: Path) -> None:
    """verifies: TOOL-ATG-010 - replay: compile the sample and run each vector."""
    result = parse_cbmc_output(_recorded("classify"), _driver("classify"))
    cases = []
    for candidate in result.candidates:
        (stub,) = candidate.stubs
        returns = [*stub.returns, "0"]
        lines = [f"    next = 0; ret[0] = {returns[0]}; ret[1] = {returns[1]};"]
        lines += [f"    {name} = {value};" for name, value in candidate.inputs.global_inits.items()]
        given = candidate.inputs.parameters
        lines.append(f'    printf("%d\\n", classify({given["a"]}, {given["armed"]}, {given["m"]}, {given["key"]}));')
        cases.append("\n".join(lines))
    program = '#include <stdio.h>\n#include "unit.c"\nstatic int ret[2];\nstatic int next;\n'
    program += "int sensor_read(int channel) { (void)channel; return ret[next++]; }\n"
    program += "void log_value(int v) { (void)v; }\n"
    program += "int main(void)\n{\n" + "\n".join(cases) + "\n    return 0;\n}\n"
    (tmp_path / "replay.c").write_text(program, encoding="utf-8")
    shutil.copy(FIXTURES / "unit.c", tmp_path / "unit.c")
    binary = tmp_path / "replay.exe"
    subprocess.run(["gcc", "replay.c", "-o", str(binary)], cwd=tmp_path, check=True, capture_output=True)
    printed = subprocess.run([str(binary)], check=True, capture_output=True, text=True).stdout.split()
    assert len(printed) == len(result.candidates)
    assert set(printed) == {"0", "1", "2"}


def _value(**fields: Any) -> str:
    entries = [
        {"program": "CBMC x"},
        {
            "goals": [{"goal": "f.coverage.1", "description": "d", "status": "satisfied", "sourceLocation": {"function": "f", "line": "1"}}],
        },
        {"tests": [{"coveredGoals": ["f.coverage.1"], "inputs": [{"id": "param:v", "value": fields}]}]},
    ]
    return json.dumps(entries)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"name": "integer", "data": "4000000000u"}, "4000000000"),
        ({"name": "integer", "data": "-5l"}, "-5"),
        ({"name": "integer", "data": "TRUE"}, "1"),
        ({"name": "integer", "data": "'z'", "binary": "01111010"}, "122"),
        ({"name": "integer", "data": "/*enum*/OFF", "binary": "11111111"}, "-1"),
    ],
)
def test_scalar_spellings_become_plain_literals(value: dict[str, str], expected: str) -> None:
    """verifies: TOOL-ATG-020"""
    result = parse_cbmc_output(_value(**value), Driver("u.c", "f", ""))
    assert result.candidates[0].inputs.parameters == {"v": expected}


@pytest.mark.parametrize(
    "value", [{"name": "float", "binary": "0" + "1" * 8 + "0" * 23}, {"name": "pointer", "data": "p"}]
)
def test_a_value_without_a_literal_is_counted_not_invented(value: dict[str, str]) -> None:
    """verifies: TOOL-ATG-020"""
    result = parse_cbmc_output(_value(**value), Driver("u.c", "f", ""))
    assert result.candidates == () and len(result.unusable_tests) == 1


@pytest.mark.parametrize(
    ("source", "stubs", "reason"),
    [
        ("int f(int *p) { return *p; }", (), "unsupported_parameter"),
        ("struct s { int a; }; int f(struct s v) { return v.a; }", (), "unsupported_parameter"),
        ("int *g; int f(void) { return *g; }", (), "unsupported_global"),
        ("int ext(void); int f(void) { return ext(); }", (), "missing_stub"),
        ("int *ext(void); int f(void) { return *ext(); }", (FunctionSignature("ext", "int *"),), "unsupported_stub_return"),
        ("int f(int (*cb)(void)) { return cb(); }", (), "indirect_call"),
        ("int other(void) { return 0; }", (), "unknown_function"),
    ],
)
def test_what_it_cannot_set_up_is_refused_by_name(
    tmp_path: Path, source: str, stubs: tuple[FunctionSignature, ...], reason: str
) -> None:
    """verifies: TOOL-ATG-020"""
    (tmp_path / "u.c").write_text(source + "\n", encoding="utf-8")
    unit = frontend.parse("u.c", working_directory=tmp_path)
    model = persist.assemble_analysis_model([unit], clock=FixedClock("2026-12-11T00:00:00+00:00"), source_root=tmp_path)
    with pytest.raises(AtgError) as caught:
        build_driver(model, unit_path="u.c", function="f", stubs=stubs)
    assert caught.value.reason == reason


def test_the_command_line_and_limits_reach_the_process(tmp_path: Path) -> None:
    """verifies: TOOL-ATG-100"""
    seen: dict[str, Any] = {}

    def runner(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.update(argv=argv, **kwargs)
        return subprocess.CompletedProcess(argv, 0, _recorded("spin"), "")

    run_cbmc(
        _driver("spin"), source_root=tmp_path, criterion="branch", unwind=3,
        include_dirs=("inc",), defines=("A=1",), time_limit_s=9, runner=runner,
    )
    argv = seen["argv"]
    assert argv[argv.index("--cover") + 1] == "branch" and argv[argv.index("--unwind") + 1] == "3"
    assert "--show-test-suite" in argv and "--json-ui" in argv
    assert argv[-4:] == ["-I", "inc", "-D", "A=1"]
    assert (seen["timeout"], seen["cwd"]) == (9, str(tmp_path))


def _raising(error: Exception) -> Any:
    def runner(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise error

    return runner


def _printing(text: str) -> Any:
    return lambda argv, **kwargs: subprocess.CompletedProcess(argv, 6, text, "")


@pytest.mark.parametrize(
    ("runner", "reason"),
    [
        (_raising(FileNotFoundError("cbmc")), "engine_not_found"),
        (_raising(subprocess.TimeoutExpired("cbmc", 1)), "time_limit"),
        (_printing("Segmentation fault"), "engine_error"),
        (_printing('[{"messageType": "ERROR", "messageText": "PARSING ERROR"}]'), "engine_error"),
        (_printing("[{}]"), "unreadable_engine_output"),
    ],
)
def test_a_failed_run_is_named_and_yields_nothing(tmp_path: Path, runner: Any, reason: str) -> None:
    """verifies: TOOL-ATG-100"""
    with pytest.raises(AtgError) as caught:
        run_cbmc(_driver("spin"), source_root=tmp_path, runner=runner)
    assert caught.value.reason == reason


def test_an_unknown_criterion_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-ATG-010"""
    with pytest.raises(AtgError) as caught:
        run_cbmc(_driver("spin"), source_root=tmp_path, criterion="path-guess")
    assert caught.value.reason == "unknown_criterion"
