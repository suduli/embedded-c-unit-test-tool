# implements: TOOL-UIX-230, TOOL-EXE-070, TOOL-UIX-010
"""``debug-prepare``: build one test for a debugger and say how to start the debugger on it.

The executable is built here, without coverage or sanitizers, into a folder of its own: a coverage run
keeps none, and an open debugger would lock the one a run links. Nothing is run and no debugger is
started. The command is printed as an argument list, and a VS Code ``launch.json`` is written into the
folder's ``.vscode``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import TextIO

from ectt.bld.hostbuild import (
    HostBuildError,
    build_host_executable,
    find_cases,
    find_tests,
)
from ectt.cli.build_run import _case_digests, _report, harness_inputs
from ectt.cli.errors import CliError
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.cli.output_roots import protected_roots
from ectt.core.fs import OutputRoot
from ectt.core.text import message as text_for
from ectt.tcm.datacases import load_test_cases_file

__all__ = ["DEBUG_PREPARE_COMMAND", "run_debug_prepare_command"]

DEBUG_PREPARE_COMMAND = "debug-prepare"

_C_NAME = re.compile(r"[A-Za-z_]\w*")
_SCRIPT = "ectt_debug.gdb"
_LAUNCH = ".vscode/launch.json"
_WRITTEN = "launch.json.sha256"  # what was last written there, so an edited file is left alone


def _debugger(named: str | None) -> tuple[str, str]:
    """``("gdb" or "lldb", path)`` of the debugger asked for, or of the first one on PATH."""
    path = shutil.which(named) if named else shutil.which("gdb") or shutil.which("lldb")
    if not path:
        why = (text_for("cli.debug.debugger_not_found", name=named) if named
               else text_for("cli.debug.no_debugger"))
        raise CliError(why, reason="debugger_not_found")
    return ("lldb" if "lldb" in Path(path).name.lower() else "gdb"), path


def _launch_json(kind: str, debugger: str, program: Path, test: str, function: str) -> str:
    config: dict[str, object] = {
        "name": f"ectt: {test}",
        "request": "launch",
        "program": str(program),
        "args": ["--ectt-select", test],
        "cwd": str(program.parent),
        "stopAtEntry": False,  # that would stop in main, not in the function
    }
    if kind == "gdb":  # the C/C++ extension; -f because this may be sent before the program is loaded
        config |= {"type": "cppdbg", "MIMode": "gdb", "miDebuggerPath": debugger,
                   "setupCommands": [{"text": f"-break-insert -f {function}"}]}
    else:  # the CodeLLDB extension
        config |= {"type": "lldb", "preRunCommands": [f"breakpoint set --name {function}"]}
    return json.dumps({"version": "0.2.0", "configurations": [config]}, indent=1) + "\n"


def _write_launch(output: OutputRoot, text: str) -> tuple[str, str]:
    """``(path written, "")``, or ``("", why the file there was left)``."""
    path, mark = output.resolve_path(_LAUNCH), output.resolve_path(_WRITTEN)
    if path.is_file() and not (
        mark.is_file() and mark.read_text(encoding="utf-8").strip() == hashlib.sha256(path.read_bytes()).hexdigest()
    ):
        return "", text_for("cli.debug.launch_kept", path=path)
    output.write_text(_LAUNCH, text)
    output.write_text(_WRITTEN, hashlib.sha256(path.read_bytes()).hexdigest())
    return str(path), ""


def _script(output: OutputRoot, unit: Path, harness: Path, function: str, test: str) -> str:
    """Write what gdb is to do into ``output`` and give the file's name.

    The ``gdb.exe`` of some MinGW builds is a wrapper that splits an argument at a space, so no
    command that holds one is passed on the command line.
    """
    # GCC records UTF-8 paths, which MinGW gdb cannot open; named as folders it still finds the sources.
    lines = [f'directory "{f.as_posix()}"' for f in {unit.parent: 0, harness.parent: 0} if not str(f).isascii()]
    if not re.fullmatch(r"[\w.\-]+", test):
        test = '"' + test.replace("\\", "\\\\").replace('"', '\\"') + '"'
    lines += [f"set args --ectt-select {test}", f"break {function}", "run"]
    # gdb reads the file, and the paths in it, in the system's code page.
    encoding = "mbcs" if os.name == "nt" else "utf-8"
    output.write_bytes(_SCRIPT, "".join(f"{line}\n" for line in lines).encode(encoding, errors="replace"))
    return _SCRIPT


def run_debug_prepare_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Build the harness for debugging ``--test`` and print the debugger command."""
    kind, debugger = _debugger(args.debugger)  # before anything is built
    if args.function and not _C_NAME.fullmatch(args.function):
        raise CliError(text_for("cli.debug.not_a_function_name"), reason="invalid_function")
    root, harness, unit, sources, cflags, _sanitize = harness_inputs(args)
    cases = find_cases(harness)
    case_ids = _case_digests(harness, cases, args.test_cases)

    output = OutputRoot(args.output, source_roots=protected_roots(Path(args.output), root, [unit, *sources]))
    output.ensure_initialized()
    try:
        tests = find_tests(harness, cwd=root, cflags=cflags)
        if both := sorted(case_ids.keys() & set(tests)):
            raise CliError(
                text_for("cli.build_run.duplicate_test_name", names=", ".join(both)), reason="duplicate_test_name"
            )
        if not args.test.isprintable() or (args.test not in case_ids and args.test not in tests):
            raise CliError(text_for("cli.build_run.unknown_test", names=args.test), reason="unknown_test")
        old = output.resolve_path("ectt_tests.exe")
        try:
            old.unlink(missing_ok=True)
        except PermissionError as exc:
            raise CliError(text_for("cli.debug.program_in_use", path=old), reason="program_in_use") from exc
        program = build_host_executable(
            harness=harness, sources=sources, tests=tests, build_dir=output.root, cwd=root, cflags=cflags, cases=cases
        )
    except HostBuildError as exc:
        if exc.reason != "compile_failed":
            raise
        _report(stdout, "build_failed", exc.diagnostics, None)
        return EXIT_TOOL_ERROR

    # A case names the function it tests; a hand-written test does not.
    function, stops_at = args.function, "function"
    if not function and args.test in case_ids:
        function = next(c.function for c in load_test_cases_file(args.test_cases).cases if c.case_id == args.test)
    elif not function:
        function, stops_at = f"ectt_test_{args.test}", "test"

    if not _C_NAME.fullmatch(function):  # it is written into a debugger script
        raise CliError(text_for("cli.debug.not_a_function_name"), reason="invalid_function")
    if kind == "gdb":
        argv = [debugger, "-quiet", "-x", _script(output, unit, harness, function, args.test), program.name]
    else:
        argv = [debugger, "-o", f"breakpoint set --name {function}", "-o", "run", "--",
                str(program), "--ectt-select", args.test]
    written, kept = _write_launch(output, _launch_json(kind, debugger, program, args.test, function))
    view = {
        "argv": argv, "breakpoint": function, "cwd": str(program.parent), "debugger": kind,
        "launch_json": written, "launch_json_kept": kept, "program": str(program),
        "stops_at": stops_at, "test": args.test,
    }
    print(json.dumps(view, sort_keys=True, indent=1), file=stdout)
    return EXIT_SUCCESS
