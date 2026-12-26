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
from dataclasses import replace
from pathlib import Path
from typing import Any, TextIO

from ectt.api.catalogue import default_catalogue
from ectt.bld.coverage_map import map_unit_path_to_gcov_file
from ectt.bld.crossbuild import plan_cross_build
from ectt.bld.plan import ArtifactSpec
from ectt.cli.errors import print_error
from ectt.cli.exit_codes import exit_code_for_category
from ectt.cli.generator import add_operation_arguments
from ectt.core.errors import EcttError
from ectt.core.text import message as text_for
from ectt.cov import measure_mcdc, read_gcov_document
from ectt.cov.justification import Justification
from ectt.cov.justification_store import STORE, load_justifications
from ectt.cov.mcdc import McdcResult
from ectt.cov.metrics import branch_coverage, function_coverage, statement_coverage
from ectt.cov.model import GcovDocument
from ectt.prj.project import Project
from ectt.rep.tree import build_digest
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
        raise ValueError(text_for("cli.coverage_run.probe_evidence_is_not_readable", exc=exc)) from exc
    if not isinstance(data, dict):
        raise ValueError(text_for("cli.coverage_run.probe_evidence_must_be_a"))
    try:
        return ConditionLimitProbe.from_dict(data)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(text_for("cli.coverage_run.probe_evidence_is_malformed", exc=exc)) from exc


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
        text_for("cli.coverage_run.no_unit_in_the_analysis", unit_path=unit_path, analysis_path=analysis_path)
    )


def run_coverage_run_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """``coverage-run``: plan, map and measure one unit's MC/DC-aware coverage."""
    registry = CompilerConfigRegistry()
    register_host_builtins(registry)
    try:
        config = registry.lookup(args.config)
    except EcttError as exc:
        raise ValueError(text_for("cli.coverage_run.unknown_toolchain_configuration", config=args.config)) from exc

    # A relative --source is under --root; the report still names it as it was given.
    source_path = Path(args.root or "") / args.source
    if not source_path.is_file():
        raise ValueError(text_for("cli.coverage_run.source_does_not_name_an", source=args.source))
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

    document = read_gcov_document(Path(args.gcov).read_bytes()) if args.gcov else None
    file_name = (
        map_unit_path_to_gcov_file(args.source, document, root=args.root) if document is not None else args.source
    )
    decisions = _unit_decisions(Path(args.analysis), args.source) if args.analysis else None
    measurement = measure_mcdc(
        document,
        file_name,
        decisions=decisions,
        unavailable_reason=None if mcdc_plan.available else mcdc_plan.reason,
        max_conditions=mcdc_plan.max_conditions,
    )

    records = _justifications(args)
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
    if records:  # absent otherwise, so a project without justifications reads as before
        view["justifications"] = [{**record.to_dict(), "state": state} for record, state in records]
    if args.html:
        view["html_report"] = str(
            _write_html_report(
                Path(args.html),
                measurement=measurement,
                document=document,
                source_path=source_path,
                file_name=file_name,
                shown=args.source,
                records=records,
            )
        )
    _print_json(view, stdout)
    return 0


def _justifications(args: argparse.Namespace) -> tuple[tuple[Justification, str], ...]:
    """The unit's recorded justifications with their state (TOOL-COV-150).

    ``valid``, ``invalidated``, or ``unverifiable`` when the run behind ``--gcov`` cannot say what it compiled.
    Empty without ``--gcov``: there is nothing to judge them against.
    """
    root = Path(args.root or ".")
    if not args.gcov or not (root / STORE).exists():
        return ()
    project = Project.open(root)
    source = root / args.source
    try:
        unit = source.resolve().relative_to(project.root).as_posix()
    except ValueError:
        return ()  # a source outside the project has no justifications in it
    digest = build_digest(project, unit, (Path(args.gcov),))
    return tuple(
        (record, ("valid" if record.source_digest == digest else "invalidated") if digest else "unverifiable")
        for record in load_justifications(project)
        if record.file == unit
    )


def _write_html_report(
    path: Path,
    *,
    measurement: McdcResult,
    document: Any,
    source_path: Path,
    file_name: str,
    shown: str,
    records: tuple[tuple[Justification, str], ...] = (),
) -> Path:
    """Write the HTML report with the per-decision MC/DC detail (TOOL-REP-050).

    The report is the HTML one only. The text, JSON and PDF renderers accept the
    result too and state its form and mechanism on one line (owner decision,
    2026-12-11); this command does not write those formats. The report model
    carries the coverage figure of the unit and the MC/DC result the
    measurement produced — measured with its per-decision tables, unmeasured
    with its reason — so a command-line run can publish the detail that
    ``render_html`` already renders.
    """
    from ectt.cov.justification import AnnotatedCoverage, annotate_coverage
    from ectt.rep.html import render_html
    from ectt.rep.model import CoverageEntry, make_report_model

    files = tuple(file for file in document.files if file.file == file_name) if document is not None else ()
    # The report names the unit as it was given, not by the document's absolute local path.
    label = shown.replace("\\", "/")
    files = tuple(replace(file, file=label) for file in files)
    # Only the lines of a report change for a justification: its figures count what ran, as before.
    records = tuple((replace(record, file=label), state) for record, state in records)
    valid = tuple(record for record, state in records if state == "valid")
    annotated = (
        annotate_coverage(
            GcovDocument(document.format_version, document.gcc_version, document.data_file, files),
            valid,
            {record.file: record.source_digest for record in valid},
        )
        if document is not None else AnnotatedCoverage(files=())
    )
    covered = measurement.covered
    total = measurement.total
    coverage: tuple[CoverageEntry, ...] = ()
    if covered is not None and total is not None:
        coverage = (CoverageEntry(unit=label, covered=covered, total=total),)
    model = make_report_model(
        run_id=f"coverage-run:{label}",
        tests=(),
        coverage=coverage,
        partial=False,
        # A fixed stamp: the report must not carry a wall clock.
        generated_at="1970-01-01T00:00:00Z",
        execution=None,
        provenance=None,
    )
    sources: dict[str, str] = {}
    if source_path.is_file():
        sources[label] = source_path.read_text(encoding="utf-8", errors="replace")
    metrics = {label: {
        "lines": statement_coverage(files),
        "branches": branch_coverage(files),
        "functions": function_coverage(files),
    }} if document is not None else {}
    html = render_html(
        model, annotated, sources, mcdc=replace(measurement, file=label), coverage_metrics=metrics,
        justifications=records,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8", newline="")
    return path


def build_coverage_parser() -> argparse.ArgumentParser:
    """The parser for the coverage-run command, mirroring the generator's conventions."""
    parser = argparse.ArgumentParser(
        prog="ectt",
        description=text_for("cli.generator.non_interactive_cli_of_the"),
    )
    parser.add_argument(
        "--list-commands",
        action="store_true",
        help=text_for("cli.generator.print_the_catalogue_operation_names"),
    )
    subparsers = parser.add_subparsers(dest="operation", metavar="OPERATION")

    # The arguments come from the catalogue, so this parser and the generated
    # one read the same spec: the names, the arguments and the defaults are
    # the ones the command has always accepted.
    operation = default_catalogue().get(COVERAGE_RUN_COMMAND)
    run = subparsers.add_parser(COVERAGE_RUN_COMMAND, help=operation.summary)
    add_operation_arguments(run, operation)
    return parser


def coverage_catalogue_extensions(catalogue=None):
    """The catalogue with coverage-run's ``Operation`` metadata.

    Since the 2026-11-29 overnight run the command is registered in
    ``default_catalogue`` itself, with its arguments as data, so this
    function returns that one catalogue (or the caller's) unchanged — it
    stays for the callers that ask for "the catalogue with this command",
    and it no longer assembles a second list.
    """
    from ectt.api.catalogue import default_catalogue

    return catalogue if catalogue is not None else default_catalogue()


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
        print_error(exc, err)
        return exit_code_for_category(exc.category)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        print_error(exc, err)
        return exit_code_for_category("api")
