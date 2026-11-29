# implements: TOOL-COV-050, TOOL-COV-190 (the run-path application wiring)
"""The ``coverage-run`` CLI command: MC/DC-aware coverage for one unit.

Composes the run path over the engine pieces, exactly once each:

- the compile plan comes from ``ectt.bld.plan_cross_build`` with the requested
  coverage kinds; an MC/DC request goes through ``ectt.tch.mcdc.plan_mcdc``
  (owner decisions of 2026-11-27, quoted there: MC/DC is masking with the gap
  documented; GCC only; a GCC older than 14 is "not available" — the other
  coverage runs and MC/DC is reported unmeasured with the reason);
- the unit's gcov ``file`` name is mapped from the analysis-model unit path by
  ``ectt.bld.coverage_map.map_unit_path_to_gcov_file`` — ambiguous is
  refused, never guessed;
- the measurement itself is ``ectt.cov.measure_mcdc`` over the captured gcov
  document (or unmeasured ``no_coverage_data`` when there is none), with the
  probed condition limit and the unavailability reason passed on;
- rendering MC/DC detail into reports is WP-REP-04 and stays out of this
  command: the measurement is carried as ``ectt.cov``'s own canonical dict.

Evidence comes from the caller and is never invented: the compiler version
text is captured ``<compiler> --version`` output (``--version-text``; omitted
evidence records availability as ``mcdc_version_unknown``, the other coverage
still planned), and the condition-limit probe is a recorded
``ConditionLimitProbe`` document (``--probe-evidence``). No compiler is
invoked here and there is no network.

Every output is one deterministic JSON document (sorted keys, fixed indent);
the exit codes follow the stable table (``ectt.cli.exit_codes``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from ectt.bld.coverage_map import map_unit_path_to_gcov_file
from ectt.bld.crossbuild import plan_cross_build
from ectt.bld.plan import ArtifactSpec
from ectt.cli.exit_codes import exit_code_for_category
from ectt.core.errors import EcttError
from ectt.cov import measure_mcdc, read_gcov_document
from ectt.tch.builtin import register_host_builtins
from ectt.tch.config import CompilerConfigRegistry
from ectt.tch.mcdc import ConditionLimitProbe

__all__ = [
    "COVERAGE_RUN_COMMAND",
    "build_coverage_parser",
    "coverage_catalogue_extensions",
    "run_coverage_commands",
]

COVERAGE_RUN_COMMAND = "coverage-run"

#: The coverage kinds one unit run requests: the two base metrics plus MC/DC;
#: an unavailable MC/DC plan drops only its own flags and carries the reason.
REQUESTED_KINDS: tuple[str, ...] = ("line", "branch", "mcdc")


def _print_json(view: dict[str, Any], stdout: TextIO) -> None:
    """One deterministic JSON document: sorted keys, fixed indent."""
    print(json.dumps(view, sort_keys=True, indent=1), file=stdout)


def _load_probe_evidence(path: Path) -> ConditionLimitProbe:
    """Load a recorded condition-limit probe; malformed evidence is a usage error."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"--probe-evidence is not readable JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("--probe-evidence must be a JSON object (ConditionLimitProbe)")
    try:
        return ConditionLimitProbe.from_dict(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"--probe-evidence is malformed: {exc}") from exc


def _unit_decisions(analysis_path: Path, unit_path: str) -> tuple[Any, ...] | None:
    """The unit's decisions from an analysis model (None when not extracted)."""
    from ectt.ana.persist import _normalize_unit_path, read_analysis_model

    model = read_analysis_model(analysis_path)
    wanted = _normalize_unit_path(unit_path)
    for unit in model.units:
        # The model's own normalization decides what "the same path" means.
        if _normalize_unit_path(unit.path) == wanted:
            return unit.decisions
    raise ValueError(
        f"no unit '{unit_path}' in the analysis model at '{analysis_path}'"
    )


def run_coverage_run_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """``coverage-run``: plan, map and measure one unit's MC/DC-aware coverage."""
    registry = CompilerConfigRegistry()
    register_host_builtins(registry)
    try:
        config = registry.lookup(args.config)
    except EcttError as exc:
        raise ValueError(f"unknown toolchain configuration: {args.config}") from exc

    source_path = Path(args.source)
    if not source_path.is_file():
        raise ValueError(f"--source does not name an existing file: {args.source}")
    spec = ArtifactSpec(
        output_path=f"obj/{source_path.stem}.o",
        source_path=args.source,
        source_digest=hashlib.sha256(source_path.read_bytes()).hexdigest(),
        compiler=config.name,
        flags=(),
    )

    probe = _load_probe_evidence(Path(args.probe_evidence)) if args.probe_evidence else None
    # Omitted version evidence is recorded as unknown (""), never guessed;
    # plan_mcdc then reports MC/DC unavailable as mcdc_version_unknown.
    version_text = args.version_text if args.version_text is not None else ""
    build_plan = plan_cross_build(
        (spec,),
        config,
        coverage_kinds=REQUESTED_KINDS,
        compiler_version_text=version_text,
        mcdc_probe=probe,
    )
    mcdc_plan = build_plan.mcdc
    assert mcdc_plan is not None  # REQUESTED_KINDS always asks for MC/DC

    document = read_gcov_document(Path(args.gcov).read_text(encoding="utf-8")) if args.gcov else None
    file_name = (
        map_unit_path_to_gcov_file(args.source, document) if document is not None else args.source
    )
    decisions = _unit_decisions(Path(args.analysis), args.source) if args.analysis else None
    measurement = measure_mcdc(
        document,
        file_name,
        decisions=decisions,
        unavailable_reason=None if mcdc_plan.available else mcdc_plan.reason,
        max_conditions=mcdc_plan.max_conditions,
    )

    view = {
        "config": config.name,
        "coverage_kinds_requested": list(REQUESTED_KINDS),
        # The kinds whose flags are actually in the compile plan.
        "coverage_kinds_planned": [
            kind for kind in REQUESTED_KINDS if kind != "mcdc" or mcdc_plan.available
        ],
        "mcdc": mcdc_plan.to_dict(),
        "compile": [command.to_dict() for command in build_plan.commands],
        "gcov_flags": list(mcdc_plan.gcov_flags) if mcdc_plan.available else [],
        "measurement": measurement.to_dict(),
    }
    _print_json(view, stdout)
    return 0


def build_coverage_parser() -> argparse.ArgumentParser:
    """The parser for the coverage-run command, mirroring the generator's conventions."""
    parser = argparse.ArgumentParser(
        prog="ectt",
        description=(
            "Non-interactive CLI of the ectt engine. Commands are generated "
            "from the engine operation catalogue (SDD-002 §9.3, DSN-CLI-010)."
        ),
    )
    parser.add_argument(
        "--list-commands",
        action="store_true",
        help="print the catalogue operation names and exit",
    )
    subparsers = parser.add_subparsers(dest="operation", metavar="OPERATION")

    run = subparsers.add_parser(
        COVERAGE_RUN_COMMAND,
        help="plan and measure MC/DC-aware coverage for one unit",
    )
    run.add_argument("--config", required=True, help="built-in toolchain configuration name (gcc, clang)")
    run.add_argument("--source", required=True, help="the unit's path as the analysis model records it")
    run.add_argument("--gcov", help="path to a captured gcov JSON document (default: none)")
    run.add_argument("--analysis", help="path to the analysis model JSON with the unit's decisions")
    run.add_argument("--version-text", help="captured '<compiler> --version' output (default: unknown)")
    run.add_argument("--probe-evidence", help="path to a recorded ConditionLimitProbe JSON")
    return parser


def coverage_catalogue_extensions(catalogue=None):
    """The catalogue with coverage-run's ``Operation`` metadata added.

    A fresh catalogue carrying ``default_catalogue``'s operations plus the
    coverage-run command, so front-ends see one capability list. Folding the
    operation into ``default_catalogue`` itself is an API-surface change
    (recorded in the lane's second-pass file), not this command module's.
    """
    from ectt.api.catalogue import Catalogue, Operation, default_catalogue

    merged = Catalogue()
    source = catalogue or default_catalogue()
    for name in source.names():
        merged.register(source.get(name))
    merged.register(
        Operation(
            name=COVERAGE_RUN_COMMAND,
            summary="plan and measure MC/DC-aware coverage for one unit",
            cli_equivalent=f"ectt {COVERAGE_RUN_COMMAND}",
        )
    )
    return merged


def run_coverage_commands(
    argv: list[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Parse and run one coverage-run command; stable exit codes, deterministic output.

    Usage errors (missing or malformed input) exit with argparse's
    conventional usage code; refused operations map their exception category
    onto the documented table (TOOL-CIC-030) and never fake success.
    """
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_coverage_parser()
    try:
        namespace = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return int(exc.code or 0)
    if namespace.operation is None:
        parser.print_usage(file=err)
        return 2
    try:
        return run_coverage_run_command(namespace, out)
    except EcttError as exc:
        print(f"ectt: error: {exc}", file=err)
        return exit_code_for_category(exc.category)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        print(f"ectt: error: {exc}", file=err)
        return exit_code_for_category("api")
