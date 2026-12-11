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
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from ectt.bld.hostbuild import HostBuildError, build_host_executable, find_tests
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from ectt.core.fs import OutputRoot
from ectt.core.text import message as text_for
from ectt.exh.results import ExecutionMetadata, dump_result_set, result_set_to_dict
from ectt.exh.runner import (
    ExecutedRun,
    TestBinding,
    allocate_attempt,
    build_failed_run,
    mark_built,
    record_build_failure,
    run_isolated,
)

__all__ = [
    "BUILD_RUN_COMMAND",
    "run_build_run_command",
]

BUILD_RUN_COMMAND = "build-run"

_RESULTS_NAME = "results.json"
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


def _existing_file(path: Path) -> Path:
    if not path.is_file():
        raise CliError(text_for("cli.build_run.no_such_file", path=path), reason="missing_input")
    return path


def _report(stdout: TextIO, outcome: str, diagnostics: Sequence[str], run: ExecutedRun | None) -> None:
    view: dict[str, object] = {"diagnostics": list(diagnostics), "outcome": outcome}
    if run is not None:
        view["result_set"] = result_set_to_dict(run.result_set)
    print(json.dumps(view, sort_keys=True, indent=1), file=stdout)


def run_build_run_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Build one unit's harness and run its tests."""
    if not args.timeout > 0:
        raise CliError(text_for("cli.build_run.timeout_must_be_positive"), reason="invalid_timeout")
    root = Path(args.root).resolve()
    harness_dir = Path(args.harness).resolve()
    harness = _existing_file(harness_dir / "harness.c")
    sources = [_existing_file(root / args.unit)]
    sources += [_existing_file(root / name) for name in _string_list(args.sources, "--sources")]
    stubs = harness_dir / "stubs.c"
    if stubs.is_file():
        sources.append(stubs)
    cflags = _string_list(args.cflags, "--cflags")

    output = OutputRoot(args.output, source_roots=[root])
    output.ensure_initialized()
    # A report from an earlier run must never stand for this one.
    output.resolve_path(_RESULTS_NAME).unlink(missing_ok=True)

    try:
        tests = find_tests(harness, cwd=root, cflags=cflags)
    except HostBuildError as exc:
        if exc.reason != "compile_failed":
            raise
        _report(stdout, "build_failed", exc.diagnostics, None)
        return EXIT_TOOL_ERROR
    if not tests:
        raise CliError(text_for("cli.build_run.harness_defines_no_tests", path=harness), reason="no_tests")

    digest = hashlib.sha256(harness.read_bytes()).hexdigest()
    attempt = allocate_attempt(
        ExecutionMetadata(where="host", toolchain="gcc"),
        [TestBinding(name, digest) for name in tests],
    )
    diagnostics: tuple[str, ...] = ()
    try:
        executable = build_host_executable(
            harness=harness,
            sources=sources,
            tests=tests,
            build_dir=output.root,
            cwd=root,
            cflags=cflags,
        )
    except HostBuildError as exc:
        diagnostics = exc.diagnostics
        run = build_failed_run(record_build_failure(attempt, diagnostics))
    else:
        run = run_isolated(
            mark_built(attempt),
            executable,
            current_digests=dict.fromkeys(tests, digest),
            timeout_seconds=args.timeout,
            cwd=output.root,
        )
    output.write_text(_RESULTS_NAME, dump_result_set(run.result_set))
    _report(stdout, run.outcome, diagnostics, run)
    return _EXIT_BY_OUTCOME.get(run.outcome, EXIT_TOOL_ERROR)
