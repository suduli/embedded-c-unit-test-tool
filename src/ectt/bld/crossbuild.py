"""Cross-compiled target build planning (WP-BLD-03).

Composes the exact cross-compile command lines for harness artifacts from a
cross compiler configuration (WP-TCH-03 roster), gating coverage kinds through
the WP-TCH-04 metric gate and reusing the WP-BLD-01 staleness planner.

When MC/DC is among the requested coverage kinds, the request goes through
``ectt.tch.mcdc.plan_mcdc`` (the 2026-11-27 owner decisions: masking MC/DC,
GCC only, a GCC older than 14 is "not available"): on an available plan the
MC/DC compile flags are added and the plan — with the probed condition limit
and the gcov flags — is carried on the result; when MC/DC is not available the
other coverage still runs and the stable reason is carried into the result
instead. Planning without compiler-version evidence is refused fail-closed
(``McdcVersionRequiredError``): never a guessed verdict.

Satisfies: TOOL-TGT-010.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from ectt.bld.errors import McdcVersionRequiredError
from ectt.bld.plan import ArtifactSpec, IncrementalPlanner
from ectt.tch.config import CompilerConfig
from ectt.tch.mcdc import ConditionLimitProbe, McdcPlan, plan_mcdc

__all__ = [
    "CrossBuildCommand",
    "CrossBuildPlan",
    "plan_cross_build",
]


@dataclass(frozen=True)
class CrossBuildCommand:
    """One composed cross-compile command."""

    output_path: str
    command_line: str

    def to_dict(self) -> dict[str, str]:
        """Canonical, JSON-safe mapping (deterministic key order)."""
        return {"command_line": self.command_line, "output_path": self.output_path}


@dataclass(frozen=True)
class CrossBuildPlan:
    """The full cross-build plan for one toolchain."""

    toolchain: str
    commands: tuple[CrossBuildCommand, ...]
    #: The MC/DC plan when MC/DC was requested: available (with the probed
    #: limit and the gcov flags) or unavailable with its stable reason; None
    #: when MC/DC was not requested at all.
    mcdc: McdcPlan | None = None

    def to_dict(self) -> dict[str, object]:
        """Canonical, JSON-safe mapping (deterministic key order)."""
        result: dict[str, object] = {
            "commands": [command.to_dict() for command in self.commands],
            "toolchain": self.toolchain,
        }
        if self.mcdc is not None:
            result["mcdc"] = self.mcdc.to_dict()
        return result


def plan_cross_build(
    specs: tuple[ArtifactSpec, ...],
    config: CompilerConfig,
    *,
    build_root: str = "build",
    coverage_kinds: tuple[str, ...] = (),
    planner: IncrementalPlanner | None = None,
    compiler_version_text: str | None = None,
    mcdc_probe: ConditionLimitProbe | None = None,
) -> CrossBuildPlan:
    """Plan the cross-compile commands for the requested artifacts.

    Commands compose deterministically from the configuration: executable,
    debug flags, coverage flags of the requested kinds (refused when the
    configuration does not declare them), compile-only and output flags, and
    the source path. Artifacts that the WP-BLD-01 planner marks up to date are
    not re-planned.

    ``compiler_version_text`` is the captured compiler-version output and
    ``mcdc_probe`` the recorded condition-limit probe; both are required
    evidence for an MC/DC request and are passed to ``plan_mcdc`` unchanged.
    """
    from ectt.tch.gating import gate_metrics

    gate = gate_metrics(config, coverage_kinds) if coverage_kinds else None
    mcdc: McdcPlan | None = None
    if gate is not None and "mcdc" in gate.granted:
        if compiler_version_text is None:
            raise McdcVersionRequiredError(
                f"coverage kind 'mcdc' was requested for configuration "
                f"'{config.name}' without compiler-version evidence; "
                "availability is never guessed — pass the captured version "
                "output (an empty string records it as unknown)"
            )
        mcdc = plan_mcdc(config, compiler_version_text, mcdc_probe)

    def flags_for(kind: str) -> tuple[str, ...]:
        if kind == "mcdc":
            # Available: the plan's own flags; unavailable: the other coverage
            # still runs and the reason rides on the result.
            return mcdc.compile_flags if (mcdc is not None and mcdc.available) else ()
        return config.coverage_flags.get(kind, ())

    coverage_flags = tuple(
        flag for kind in (gate.granted if gate is not None else ()) for flag in flags_for(kind)
    )

    if planner is not None:
        specs = tuple(
            decision.spec for decision in planner.plan(specs) if decision.rebuild
        )
    commands: list[CrossBuildCommand] = []
    for spec in sorted(specs, key=lambda item: item.output_path):
        output = str(PurePosixPath(build_root) / spec.output_path)
        tokens: list[str] = [config.invocation.executable]
        tokens.extend(config.debug_flags)
        tokens.extend(coverage_flags)
        if config.invocation.compile_only_flag:
            tokens.append(config.invocation.compile_only_flag)
        tokens.extend(config.optimization_flags.get("none", ()))
        tokens.append(config.invocation.output_flag)
        tokens.append(output)
        tokens.append(spec.source_path)
        commands.append(
            CrossBuildCommand(
                output_path=output,
                command_line=" ".join(tokens),
            )
        )
    return CrossBuildPlan(toolchain=config.name, commands=tuple(commands), mcdc=mcdc)
