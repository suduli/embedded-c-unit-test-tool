"""Tests for the WP-BLD-03 cross-compiled target build planning.

Verifies: TOOL-TGT-010.
"""

from __future__ import annotations

import dataclasses

import pytest

from ectt.bld import ArtifactSpec, IncrementalPlanner
from ectt.bld.crossbuild import CrossBuildPlan, plan_cross_build
from ectt.bld.errors import McdcVersionRequiredError
from ectt.tch import (
    CompilerConfigRegistry,
    UnsupportedMetricError,
    register_cross_builtins,
    register_host_builtins,
)


def _arm_config():
    registry = CompilerConfigRegistry()
    register_cross_builtins(registry)
    return registry.lookup("arm-none-eabi-gcc")


def _host_config(name: str = "gcc"):
    registry = CompilerConfigRegistry()
    register_host_builtins(registry)
    return registry.lookup(name)


def _specs() -> tuple[ArtifactSpec, ...]:
    return (
        ArtifactSpec(
            output_path="obj/harness.o",
            source_path="gen/harness.c",
            source_digest="a" * 64,
            compiler="arm-none-eabi-gcc",
            flags=(),
        ),
        ArtifactSpec(
            output_path="obj/uut.o",
            source_path="src/uut.c",
            source_digest="b" * 64,
            compiler="arm-none-eabi-gcc",
            flags=(),
        ),
    )


def test_cross_commands_use_the_cross_executable() -> None:
    """verifies: TOOL-TGT-010"""
    plan = plan_cross_build(_specs(), _arm_config(), build_root="build/arm")
    assert isinstance(plan, CrossBuildPlan)
    assert plan.toolchain == "arm-none-eabi-gcc"
    assert all(command.command_line.startswith("arm-none-eabi-gcc ") for command in plan.commands)


def test_command_composition_is_exact_and_deterministic() -> None:
    """verifies: TOOL-TGT-010"""
    plan = plan_cross_build(_specs(), _arm_config(), build_root="build/arm")
    assert [c.output_path for c in plan.commands] == ["build/arm/obj/harness.o", "build/arm/obj/uut.o"]
    first_command = plan.commands[0].command_line
    assert first_command == (
        "arm-none-eabi-gcc -g -c -O0 -o build/arm/obj/harness.o gen/harness.c"
    )
    again = plan_cross_build(_specs(), _arm_config(), build_root="build/arm")
    assert again.to_dict() == plan.to_dict()


def test_coverage_flags_included_for_declared_kinds() -> None:
    """verifies: TOOL-TGT-010"""
    plan = plan_cross_build(_specs(), _arm_config(), coverage_kinds=("line",))
    assert "--coverage" in plan.commands[0].command_line.split()
    without = plan_cross_build(_specs(), _arm_config())
    assert "--coverage" not in without.commands[0].command_line


def test_undeclared_metric_refused() -> None:
    """verifies: TOOL-TGT-010"""
    with pytest.raises(UnsupportedMetricError) as excinfo:
        plan_cross_build(_specs(), _arm_config(), coverage_kinds=("mcdc",))
    assert "arm-none-eabi-gcc" in str(excinfo.value)


def test_up_to_date_artifacts_not_replanned() -> None:
    """verifies: TOOL-TGT-010"""
    specs = _specs()
    planner = IncrementalPlanner(
        {
            "obj/harness.o": type(
                "R",
                (),
                {
                    "source_digest": "a" * 64,
                    "compiler": "arm-none-eabi-gcc",
                    "flags": (),
                },
            )(),
        }
    )
    plan = plan_cross_build(specs, _arm_config(), build_root="build/arm", planner=planner)
    assert [c.output_path for c in plan.commands] == ["build/arm/obj/uut.o"]


def test_plan_is_frozen_and_serialisable() -> None:
    """verifies: TOOL-TGT-010"""
    plan = plan_cross_build(_specs(), _arm_config())
    assert plan.to_dict() == plan.to_dict()
    with pytest.raises(dataclasses.FrozenInstanceError):
        plan.toolchain = "x"  # type: ignore[misc]


def test_host_config_also_plans() -> None:
    """verifies: TOOL-TGT-010"""
    registry = CompilerConfigRegistry()
    register_host_builtins(registry)
    plan = plan_cross_build(_specs(), registry.lookup("gcc"), build_root="build/host")
    assert plan.commands[0].command_line.startswith("gcc ")


# --- MC/DC through plan_mcdc (owner decisions of 2026-11-27) ------------------


def _probe(limit: int):
    """A recorded probe standing in for ``probe_condition_limit`` evidence."""
    from ectt.tch.mcdc import ConditionLimitProbe

    return ConditionLimitProbe(limit, ((2, True), (limit, True), (limit + 1, False)), "recorded")


def test_mcdc_available_adds_the_flags_and_carries_the_plan() -> None:
    """verifies: TOOL-TGT-010"""
    plan = plan_cross_build(
        _specs(),
        _host_config(),
        coverage_kinds=("line", "mcdc"),
        compiler_version_text="gcc (GCC) 14.4.0",
        mcdc_probe=_probe(64),
    )
    flags = plan.commands[0].command_line.split()
    assert "-fcondition-coverage" in flags and "--coverage" in flags
    assert plan.mcdc is not None and plan.mcdc.available
    assert plan.mcdc.max_conditions == 64
    assert plan.mcdc.gcov_flags == ("--conditions",)
    assert plan.to_dict()["mcdc"]["max_conditions"] == 64


def test_mcdc_on_gcc_13_runs_the_other_coverage_and_carries_the_reason() -> None:
    """verifies: TOOL-TGT-010 — a GCC older than 14 is "not available"."""
    plan = plan_cross_build(
        _specs(),
        _host_config(),
        coverage_kinds=("line", "branch", "mcdc"),
        compiler_version_text="gcc (GCC) 13.3.0",
    )
    flags = plan.commands[0].command_line.split()
    assert "-fcondition-coverage" not in flags and "--coverage" in flags
    assert plan.mcdc is not None and not plan.mcdc.available
    assert plan.mcdc.reason == "mcdc_not_available"
    assert plan.mcdc.compile_flags == () and plan.mcdc.gcov_flags == ()


def test_mcdc_without_version_evidence_is_refused_never_guessed() -> None:
    """verifies: TOOL-TGT-010"""
    with pytest.raises(McdcVersionRequiredError) as refused:
        plan_cross_build(_specs(), _host_config(), coverage_kinds=("mcdc",))
    assert refused.value.reason == "mcdc_version_required"


def test_mcdc_on_a_family_other_than_gcc_is_named_unavailable() -> None:
    """A gcc-family config that declares mcdc but reports an old version is unavailable;
    the undeclared clang case is refused by the metric gate as before."""
    with pytest.raises(UnsupportedMetricError):
        plan_cross_build(
            _specs(),
            _host_config("clang"),
            coverage_kinds=("mcdc",),
            compiler_version_text="clang version 18.1.8",
        )


def test_no_mcdc_request_leaves_the_plan_untouched() -> None:
    """verifies: TOOL-TGT-010 — the result carries no MC/DC plan when none requested."""
    plan = plan_cross_build(_specs(), _arm_config(), coverage_kinds=("line",))
    assert plan.mcdc is None
    assert "mcdc" not in plan.to_dict()
    assert "-fcondition-coverage" not in plan.commands[0].command_line


def test_the_mcdc_plan_is_part_of_the_deterministic_output() -> None:
    """verifies: TOOL-TGT-010"""
    arguments: dict = {
        "specs": _specs(),
        "config": _host_config(),
        "coverage_kinds": ("mcdc",),
        "compiler_version_text": "gcc (GCC) 14.4.0",
        "mcdc_probe": _probe(64),
    }
    first = plan_cross_build(**arguments)
    second = plan_cross_build(**arguments)
    assert first.to_dict() == second.to_dict()
