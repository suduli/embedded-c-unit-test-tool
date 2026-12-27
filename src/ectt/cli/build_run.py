# implements: TOOL-EXE-010, TOOL-EXE-020, TOOL-CIC-030
"""``build-run``: build a generated harness with the host GCC and run its tests.

The order is fixed: list the harness's tests, allocate the run attempt, build,
then run each test in its own process (``ectt.exh.runner.run_isolated``). A
build failure is a run outcome (``build_failed``), not a missing report.

Exit codes follow ``ectt.cli.exit_codes``: 0 every test passed, 10 a test
failed, errored or timed out, 1 for a build failure, an incomplete run or a
refused invocation.

Satisfies: TOOL-EXE-010, TOOL-EXE-020.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

from ectt.bld import hostcoverage
from ectt.bld.diagnostics import parse_build_diagnostics, with_failure_diagnostic
from ectt.bld.errors import InvalidSanitizerModeError
from ectt.bld.hostbuild import (
    HARNESS_INCLUDES,
    GeneratedCase,
    HostBuildError,
    argument_files,
    build_host_executable,
    find_cases,
    find_tests,
    included_files,
    kept_lines,
)
from ectt.bld.sanitize import (
    SANITIZER_UNDEFINED,
    SanitizerSettings,
    classify_run_output,
    sanitizer_compile_flags,
    sanitizer_runtime_env,
)
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from ectt.cli.output_roots import protected_roots
from ectt.core.determinism import canonical_json
from ectt.core.errors import EcttError
from ectt.core.fs import OutputRoot
from ectt.core.text import message as text_for
from ectt.cov.justification_store import content_digest
from ectt.exh.results import (
    AssertionFailure,
    ExecutionMetadata,
    ResultRecord,
    ResultSet,
    SourceLocation,
    dump_result_set,
    result_set_to_dict,
)
from ectt.exh.runner import (
    ExecutedRun,
    TestBinding,
    allocate_attempt,
    build_failed_run,
    mark_built,
    record_build_failure,
    run_isolated,
)
from ectt.gen.harness import STATIC_EXPOSURE_INCLUDE_MARKER
from ectt.gen.harness_run import case_section_is_intact
from ectt.rep.tree import INPUTS_NAME, INPUTS_VERSION, JOURNAL_NAME, PROGRESS_VERSION
from ectt.tcm.datacases import load_test_cases_file

__all__ = [
    "BUILD_RUN_COMMAND",
    "run_build_run_command",
]

BUILD_RUN_COMMAND = "build-run"

_RESULTS_NAME = "results.json"
_MAX_TIMEOUT_SECONDS = 86400
_EXIT_BY_OUTCOME = {"pass": EXIT_SUCCESS, "failed": EXIT_TEST_FAILURE}


def _string_list(text: str | None, option: str) -> tuple[str, ...]:
    if text is None:
        return ()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list) or not all(isinstance(item, str) and item for item in data):
        raise CliError(text_for("cli.build_run.must_be_a_json_list", option=option), reason="invalid_json_list")
    return tuple(data)


# Where a report line names its source. The path may hold spaces, so each form is anchored.
_SANITIZER_LOCATIONS = (
    re.compile(r"^(.+?):(\d+):\d+: runtime error:"),
    re.compile(r"^SUMMARY: \w+Sanitizer: \S+ (.+?\.[ch]):(\d+)"),
)


def _sanitizers(text: str | None) -> SanitizerSettings:
    modes = frozenset(part.strip() for part in (text or "").split(",") if part.strip())
    try:
        return SanitizerSettings(modes=modes)
    except InvalidSanitizerModeError as exc:
        raise CliError(str(exc), reason="invalid_sanitizer") from exc


def _sanitizer_failures(stderr: str, unit: str) -> list[AssertionFailure]:
    """One failure per sanitizer that reported; the unit's line 1 when the report names no line."""
    best: dict[str, tuple[str, SourceLocation | None]] = {}
    for finding in classify_run_output(stderr):
        at = next(filter(None, (form.search(finding.summary) for form in _SANITIZER_LOCATIONS)), None)
        location = SourceLocation(file=at[1], line=int(at[2])) if at and int(at[2]) else None
        if finding.sanitizer not in best or (location and best[finding.sanitizer][1] is None):
            best[finding.sanitizer] = (finding.summary, location)
    return [
        AssertionFailure(
            assertion=f"sanitizer:{name}",
            expected="no sanitizer report",
            actual=summary,
            location=location or SourceLocation(file=unit, line=1),
        )
        for name, (summary, location) in best.items()
    ]


def _existing_file(path: Path) -> Path:
    if not path.is_file():
        raise CliError(text_for("cli.build_run.no_such_file", path=path), reason="missing_input")
    return path


def _case_digests(harness: Path, cases: Sequence[GeneratedCase], test_cases: str | None) -> dict[str, str]:
    """The current digest of every case, refused unless the harness has the same ones."""
    # A digest may stand for a result only while its generated C is untouched.
    if cases and not case_section_is_intact(harness.read_text(encoding="utf-8")):
        raise CliError(
            text_for("cli.build_run.test_cases_edited", path=harness), reason="test_cases_edited"
        )
    if test_cases is None:
        if cases:
            raise CliError(
                text_for("cli.build_run.test_cases_required", path=harness), reason="test_cases_required"
            )
        return {}
    current = {c.case_id: c.content_digest for c in load_test_cases_file(test_cases).cases}
    built = {c.case_id: c.digest for c in cases}
    changed = sorted(name for name in current.keys() | built.keys() if current.get(name) != built.get(name))
    if changed:
        raise CliError(
            text_for("cli.build_run.test_cases_changed", names=", ".join(changed)), reason="test_cases_changed"
        )
    return current


def _report(stdout: TextIO, outcome: str, diagnostics: Sequence[str], run: ExecutedRun | None, coverage: dict[str, object] | None = None) -> None:
    structured = parse_build_diagnostics(diagnostics)
    if outcome == "build_failed":
        structured = with_failure_diagnostic(structured, diagnostics, text_for("cli.build_run.build_failed_silently"))
    view: dict[str, object] = {
        "diagnostics": list(diagnostics),
        "outcome": outcome,
        "structured_diagnostics": [asdict(d) for d in structured],
    }
    if coverage is not None:
        view["coverage"] = coverage
    if run is not None:
        view["result_set"] = result_set_to_dict(run.result_set)
    print(json.dumps(view, sort_keys=True, indent=1), file=stdout)


def _progress(event: str, **facts: object) -> None:
    """One JSON line on stderr for ``--progress``; stdout stays the single report."""
    print(json.dumps({"ectt_progress": {"event": event, "v": PROGRESS_VERSION, **facts}}, sort_keys=True), file=sys.stderr, flush=True)


def _test_progress(event: str, index: int, total: int, test_id: str, outcome: str) -> None:
    _progress(event, index=index, total=total, test=test_id, **({"outcome": outcome} if outcome else {}))


def _stub_types_clash(harness: Path, unit_header: Path, diagnostics: Sequence[str]) -> bool:
    """The known build failure of a unit with no header whose stubs share a type with it (#543).

    The harness then declares the type from the analysis, and ``ectt_stubs.h`` includes the file that defines it.
    """
    if unit_header.is_file() or not (harness / "ectt_stubs.h").is_file():
        return False
    return any("redefinition of" in line or "conflicting types for" in line for line in diagnostics)


def _portable(flag: str, root: Path) -> str:
    """``flag`` with the project folder written as ``.``, so that another checkout compares equal.

    Only the folder itself and what is below it: ``proj-common`` beside ``proj`` is not in the project.
    """
    folder = r"[\\/]+".join(map(re.escape, root.as_posix().split("/")))
    return re.sub(
        # A path starts the flag, or follows ``=``, ``,``, ``@`` or a quote, each maybe with an option before it.
        rf"""((?:^|[=,@"'])(?:-[A-Za-z-]+?)?){folder}(?=$|[\\/="',])([^="',]*)""",
        lambda found: found[1] + "." + found[2].replace("\\", "/"),
        flag,
        flags=re.IGNORECASE if os.name == "nt" else 0,
    )


class _Unpublished(Exception):
    """Coverage is deliberately not published for this run."""


def harness_inputs(
    args: argparse.Namespace,
) -> tuple[Path, Path, Path, list[Path], tuple[str, ...], SanitizerSettings]:
    """``(root, harness.c, unit, sources to link, compiler flags, sanitizers)``: what a harness is built from."""
    root = Path(args.root).resolve()
    harness_dir = Path(args.harness).resolve()
    harness = _existing_file(harness_dir / "harness.c")
    # A harness that includes the unit source already holds the unit's definitions.
    unit = _existing_file(root / args.unit)
    includes_unit = STATIC_EXPOSURE_INCLUDE_MARKER in harness.read_text(encoding="utf-8")
    sources = [] if includes_unit else [unit]
    sources += [_existing_file(root / name) for name in _string_list(args.sources, "--sources")]
    stubs = harness_dir / "stubs.c"
    if stubs.is_file():
        sources.append(stubs)
    cflags = _string_list(args.cflags, "--cflags")
    sanitize = _sanitizers(getattr(args, "sanitize", None))
    cflags = (*cflags, *sanitizer_compile_flags(sanitize))
    if SANITIZER_UNDEFINED in sanitize.modes:
        cflags = (*cflags, "-fno-sanitize-recover=undefined")
    return root, harness, unit, sources, cflags, sanitize


def run_build_run_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Build one unit's harness and run its tests."""
    if not 0 < args.timeout <= _MAX_TIMEOUT_SECONDS:  # also refuses nan and inf
        raise CliError(text_for("cli.build_run.timeout_must_be_positive"), reason="invalid_timeout")
    root, harness, unit, sources, cflags, sanitize = harness_inputs(args)
    harness_dir = harness.parent

    output = OutputRoot(args.output, source_roots=protected_roots(Path(args.output), root, [unit, *sources]))
    output.ensure_initialized()
    # A report from an earlier run must never stand for this one.
    output.resolve_path(_RESULTS_NAME).unlink(missing_ok=True)
    output.resolve_path(INPUTS_NAME).unlink(missing_ok=True)
    journal = output.resolve_path(JOURNAL_NAME)
    journal.unlink(missing_ok=True)
    output.resolve_path(hostcoverage.PUBLISHED).unlink(missing_ok=True)
    selected = _string_list(args.select, "--select")

    def relative(path: Path) -> str:
        real = path.resolve()  # ``root/../x`` is outside, whatever it looks like
        return real.relative_to(root).as_posix() if real.is_relative_to(root) else real.as_posix()

    # What this run is made from, so a later change can be seen (TOOL-UIX-120). Written at once:
    # a run that is refused, cancelled or fails must not let an older result stand for it.
    inputs: dict[str, object] = {
        "schema_version": INPUTS_VERSION,
        "unit": relative(unit),
        "status": "incomplete",
        "selected": list(selected) if selected else None,
        "sources": {},
        "argument_files": [],
        "harness": relative(harness),
        "cases": [],
        "tests": None,
    }

    def record(**found: object) -> None:
        inputs.update(found)
        output.write_text(INPUTS_NAME, canonical_json(inputs))

    # The code under test: the unit, further sources, the stubs and every project header.
    built = [unit, *(source for source in sources if source != unit)]
    flags_of = {harness: (*cflags, *HARNESS_INCLUDES)}
    read = {
        f: included_files([f], cwd=root, cflags=flags_of.get(f, cflags), root=root)
        for f in dict.fromkeys([harness, unit, *sources])
    }
    built += sorted(set().union(*(read[f] for f in [harness, *sources])) - {harness, *built})
    inside_harness = unit not in sources  # the harness includes the unit's source instead of linking it
    if inside_harness:
        # The unit is compiled inside the harness, so also from what that takes in before it.
        read[unit] |= {f for f in read[harness] if not f.is_relative_to(harness_dir)}

    # What each unit is compiled from, which a justification binds to. Taken before the coverage flags,
    # which follow the compiler's version and not the project.
    taken = argument_files(cflags, cwd=root)
    arguments = {relative(f): content_digest(f) if told else None for f, told in taken.items()}
    files: dict[str, dict[str, str | None]] = {}
    how: dict[str, dict[str, object]] = {}
    for source in dict.fromkeys([unit, *sources]):
        if not read[source]:
            continue
        name, inside = relative(source), inside_harness and source == unit
        files[name] = {**{relative(f): content_digest(f) for f in read[source]}, **arguments}
        how[name] = {"in_harness": inside}
        # ``__has_include`` can change what is compiled without changing any of those files.
        if any(b"__has_include" in f.read_bytes() for f in read[source]):
            compiled_as = harness if inside else source
            lines = kept_lines(compiled_as, cwd=root, cflags=flags_of.get(compiled_as, cflags), files=read[source])
            how[name]["lines"] = None if lines is None else hashlib.sha256("\n".join(lines).encode()).hexdigest()
    sources_read = {relative(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in built}
    # A change in a file the flags are read from leaves the results out of date like a change in a source.
    # Those that are nothing else are also named: coverage judges them by content, never by their time.
    only_arguments: list[str] = []
    for f in taken:
        with contextlib.suppress(OSError, ValueError):  # a specs file only the compiler finds cannot be watched
            if f.is_file():  # the null device reads, but could never be compared later
                name, digest = relative(f), hashlib.sha256(f.read_bytes()).hexdigest()
                if name not in sources_read:
                    only_arguments.append(name)
                sources_read[name] = digest
    record(
        sources=sources_read,
        argument_files=sorted(only_arguments),
        compiled={"cflags": [_portable(flag, root) for flag in cflags], "files": files, "how": how},
    )

    cases = find_cases(harness)
    case_digests = _case_digests(harness, cases, args.test_cases)

    try:
        tests = find_tests(harness, cwd=root, cflags=cflags)
    except HostBuildError as exc:
        if exc.reason != "compile_failed":
            raise
        record(status="build_failed")
        _report(stdout, "build_failed", exc.diagnostics, None)
        return EXIT_TOOL_ERROR
    if not tests and not cases:
        raise CliError(text_for("cli.build_run.harness_defines_no_tests", path=harness), reason="no_tests")

    both = sorted(case_digests.keys() & set(tests))
    if both:
        raise CliError(
            text_for("cli.build_run.duplicate_test_name", names=", ".join(both)), reason="duplicate_test_name"
        )

    # A hand-written test binds to the harness text, a case to its own content.
    digest = hashlib.sha256(harness.read_bytes()).hexdigest()
    digests = {**dict.fromkeys(tests, digest), **{c.case_id: c.digest for c in cases}}
    if selected:
        unknown = sorted(set(selected) - digests.keys())
        if unknown:
            raise CliError(
                text_for("cli.build_run.unknown_test", names=", ".join(unknown)), reason="unknown_test"
            )
        digests = {name: digests[name] for name in digests if name in set(selected)}
    record(
        cases=[c.case_id for c in cases],
        tests=list(tests),
    )
    attempt = allocate_attempt(
        ExecutionMetadata(where="host", toolchain="gcc"),
        [TestBinding(name, bound) for name, bound in digests.items()],
    )
    def keep(record_: ResultRecord) -> None:
        # One line per finished test, so a killed run keeps what it had (#478). Appended, not
        # rewritten: the cost does not grow with the number of tests already run.
        one = ResultSet(attempt.attempt_id, attempt.execution, (record_,))
        with journal.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(result_set_to_dict(one), sort_keys=True) + "\n")

    coverage: dict[str, object] | None = None
    coverage_build = None
    build_directory = output.root
    if getattr(args, "coverage", False):
        coverage = {"status": "pending"}
        # MinGW's gcov runtime mangles a non-ASCII object path, so build where the path is ASCII.
        beside = str(output.root).isascii()
        try:
            if not beside and not tempfile.gettempdir().isascii():
                raise ValueError(text_for("cli.build_run.coverage_needs_ascii"))
            evidence = hostcoverage.probe(output.root)
        except ValueError as exc:
            coverage = {"status": "error", "reason": str(exc)}
        else:
            coverage.update(evidence)
            cflags = (*cflags, *hostcoverage.flags(evidence))
            coverage_build = tempfile.TemporaryDirectory(
                prefix=".ectt-coverage-", dir=output.root if beside else None
            )
            build_directory = Path(coverage_build.name)
    try:
        diagnostics: tuple[str, ...] = ()
        if args.progress:
            _progress("build")
        try:
            executable = build_host_executable(
                harness=harness,
                sources=sources,
                tests=tests,
                build_dir=build_directory,
                cwd=root,
                cflags=cflags,
                cases=cases,
                separate_objects=coverage_build is not None,
            )
        except HostBuildError as exc:
            diagnostics = exc.diagnostics
            header = unit.with_suffix(".h")
            if _stub_types_clash(harness_dir, header, diagnostics):
                hint = text_for("cli.build_run.stub_type_clash", unit=args.unit, header=relative(header))
                print(hint, file=sys.stderr, flush=True)
            run = build_failed_run(record_build_failure(attempt, diagnostics))
        else:
            run = run_isolated(
                mark_built(attempt),
                executable,
                current_digests={**digests, **case_digests},
                timeout_seconds=args.timeout,
                cwd=output.root,
                on_progress=_test_progress if args.progress else None,
                on_record=keep,
                env={**os.environ, **sanitizer_runtime_env(sanitize)} if sanitize.modes else None,
                check_stderr=(lambda text: _sanitizer_failures(text, relative(unit))) if sanitize.modes else None,
            )
        output.write_text(_RESULTS_NAME, dump_result_set(run.result_set))
        record(status="build_failed" if diagnostics else "done")
        journal.unlink(missing_ok=True)
        if coverage is not None and coverage["status"] == "pending":
            try:
                if diagnostics or any(r.outcome in ("error", "timeout", "not_run") for r in run.result_set.results):
                    # Not a tool failure: the run's own outcome decides the exit code.
                    coverage.update(status="not_published", reason=text_for("cli.build_run.coverage_incomplete"))
                    raise _Unpublished
                payload = hostcoverage.collect(build_directory, evidence)
                output.write_bytes(hostcoverage.PUBLISHED, payload)
                coverage.update(status="measured", document=hostcoverage.PUBLISHED)
            except _Unpublished:
                pass
            except (ValueError, OSError, EcttError) as exc:
                coverage.update(status="error", reason=str(exc))
    finally:
        if coverage_build is not None:
            try:
                coverage_build.cleanup()
            except OSError as exc:
                assert coverage is not None
                coverage.update(status="error", reason=text_for("cli.build_run.coverage_cleanup_failed", exc=exc))
    _report(stdout, run.outcome, diagnostics, run, coverage)
    code = _EXIT_BY_OUTCOME.get(run.outcome, EXIT_TOOL_ERROR)
    if coverage is not None and coverage["status"] == "error" and code == EXIT_SUCCESS:
        return EXIT_TOOL_ERROR
    return code
