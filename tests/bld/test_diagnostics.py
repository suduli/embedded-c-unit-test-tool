# implements: DSN-BLD-050
"""Structured build diagnostics from real compiler and linker output."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ectt.bld.diagnostics import (
    BuildDiagnostic,
    parse_build_diagnostics,
    with_failure_diagnostic,
)


def test_gcc_lines_become_diagnostics_and_excerpts_are_skipped() -> None:
    """verifies: TOOL-UIX-090 - file, line, column, severity and message, nothing else."""
    lines = [
        "src/a.c: In function 'f':",
        "src/a.c:3:5: error: 'x' undeclared (first use in this function)",
        "    3 |     x = 1;",
        "      |     ^",
        "src/a.c:4:1: warning: control reaches end of non-void function [-Wreturn-type]",
        "src/a.c:3:5: note: each undeclared identifier is reported only once",
        "src/b.c:1:10: fatal error: nope.h: No such file or directory",
        "src/c.c:7: error: no column here",
    ]
    assert parse_build_diagnostics(lines) == (
        BuildDiagnostic("src/a.c", 3, 5, "error", "'x' undeclared (first use in this function)"),
        BuildDiagnostic("src/a.c", 4, 1, "warning", "control reaches end of non-void function [-Wreturn-type]"),
        BuildDiagnostic("src/a.c", 3, 5, "note", "each undeclared identifier is reported only once"),
        BuildDiagnostic("src/b.c", 1, 10, "error", "nope.h: No such file or directory"),
        BuildDiagnostic("src/c.c", 7, 0, "error", "no column here"),
    )


def test_a_windows_drive_path_keeps_its_colon() -> None:
    """verifies: TOOL-UIX-090"""
    (found,) = parse_build_diagnostics([r"C:\proj\src\a.c:12:3: error: expected ';' before 'return'"])
    assert (found.file, found.line, found.column) == (r"C:\proj\src\a.c", 12, 3)


def test_linker_lines_with_and_without_a_line_number() -> None:
    """verifies: TOOL-UIX-090"""
    lines = [
        "/usr/bin/ld: /tmp/cc1.o: in function `main':",
        "a.c:5: undefined reference to `g'",
        "a.c:(.text+0x5): undefined reference to `h'",
        "collect2: error: ld returned 1 exit status",
        "anything else is ignored",
    ]
    assert parse_build_diagnostics(lines) == (
        BuildDiagnostic("a.c", 5, 0, "error", "undefined reference to `g'"),
        BuildDiagnostic("a.c", 0, 0, "error", "undefined reference to `h'"),
        BuildDiagnostic("", 0, 0, "error", "ld returned 1 exit status"),
    )


def test_mingw_linker_lines_with_the_linker_path_and_object_prefix() -> None:
    """verifies: TOOL-UIX-090 - as MinGW really prints them on Windows."""
    lines = [
        r"C:/mingw64/bin/ld.exe: C:\Temp\cc1.o: in function `main':",
        "C:/p/link.c:2:(.text+0xe): undefined reference to `g'",
        r"C:/mingw64/bin/ld.exe: C:\Temp\cc2.o:link.c:(.text+0xe): undefined reference to `h'",
        "collect2.exe: error: ld returned 1 exit status",
    ]
    assert parse_build_diagnostics(lines) == (
        BuildDiagnostic("C:/p/link.c", 2, 0, "error", "undefined reference to `g'"),
        BuildDiagnostic("link.c", 0, 0, "error", "undefined reference to `h'"),
        BuildDiagnostic("", 0, 0, "error", "ld returned 1 exit status"),
    )


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_real_gcc_output_for_a_syntax_error_and_an_unresolved_symbol(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-090 - the parser reads what the compiler really prints."""
    (tmp_path / "bad.c").write_text("int f(void) {\n    return y;\n}\n", encoding="utf-8")
    (tmp_path / "link.c").write_text("int g(void);\nint main(void) { return g(); }\n", encoding="utf-8")
    compile_run = subprocess.run(["gcc", "-c", "bad.c"], cwd=tmp_path, capture_output=True, text=True, check=False)
    errors = [d for d in parse_build_diagnostics(compile_run.stderr.splitlines()) if d.severity == "error"]
    assert [(d.file, d.line, d.column) for d in errors] == [("bad.c", 2, 12)]
    link_run = subprocess.run(["gcc", "-g", "link.c", "-o", "x"], cwd=tmp_path, capture_output=True, text=True, check=False)
    found = parse_build_diagnostics(link_run.stderr.splitlines())
    assert any("undefined reference to `g'" in d.message for d in found)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (r"C:\Temp\ccENXAWY.s:25: Error: no such instruction", (r"C:\Temp\ccENXAWY.s", 25, "error")),
        ("gcc: error: unrecognized command-line option '-fnosuchflag'", ("", 0, "error")),
        ("<command-line>: fatal error: nope.h: No such file or directory", ("", 0, "error")),
        ("cc1.exe: fatal error: nope.c: No such file or directory", ("", 0, "error")),
        ("u.c:1:2: error: #error needs GNU ld: version 2:40", ("u.c", 1, "error")),
        ('u.c:1:1: error: static assertion failed: "set ld: in file:line form"', ("u.c", 1, "error")),
        ("C:/mingw64/bin/ld.exe: cannot find -lnosuchlib: No such file or directory", ("", 0, "error")),
        ("/usr/bin/ld: unrecognized option '--nosuch'", ("", 0, "error")),
        ("/usr/bin/ld:j.o: file format not recognized; treating as linker script", ("", 0, "error")),
        ("C:/x/ld.exe:j.o:1: syntax error", ("", 0, "error")),
        ("/usr/bin/ld:m.ld:1: syntax error", ("", 0, "error")),
        ("/usr/bin/ld: cannot open linker script file nosuch.ld: No such file or directory", ("", 0, "error")),
        ("C:/x/ld.exe: cannot open output file nodir/x/y.exe: No such file or directory", ("", 0, "error")),
        (r"C:/x/ld.exe: C:\T\cc7.o:C:/p/b.c:1: multiple definition of `v'; first defined here", ("C:/p/b.c", 1, "error")),
        ("/usr/bin/ld: /tmp/ccG.o:/tmp/m2.c:1: multiple definition of `v'", ("/tmp/m2.c", 1, "error")),
        (r"C:/x/ld.exe: ./libx.a(y.o):y.c:(.text+0x9): undefined reference to `g'", ("y.c", 0, "error")),
        ("/tmp/a.c:3:(.text+0x10): warning: the use of `tmpnam' is dangerous", ("/tmp/a.c", 3, "warning")),
        ("u.c:3:5: internal compiler error: Segmentation fault", ("u.c", 3, "error")),
    ],
)
def test_real_tool_lines(line: str, expected: tuple[str, int, str]) -> None:
    """verifies: TOOL-UIX-090 - no error of a failed build is lost or pointed at the wrong file."""
    (found,) = parse_build_diagnostics([line])
    assert (found.file, found.line, found.severity) == expected


def test_echoed_source_and_huge_lines_are_not_diagnostics() -> None:
    """verifies: TOOL-UIX-090"""
    echoed = ["    1 | int f(void){ return y; } // z.c:9: warning: nope", "      |  // see a.c:(.text+0x5): bad"]
    assert parse_build_diagnostics(echoed) == ()
    assert parse_build_diagnostics(["a:(." * 100_000]) == ()


def test_a_failed_build_always_has_an_error() -> None:
    """verifies: TOOL-UIX-090 - an unrecognised failure is still shown, and only then."""
    lines = ["a.c: In function 'f':", "something went badly wrong"]
    (only,) = with_failure_diagnostic((), lines, "silent")
    assert (only.severity, only.message) == ("error", "something went badly wrong")
    assert with_failure_diagnostic((), [], "silent")[0].message == "silent"
    errors = (BuildDiagnostic("a.c", 1, 1, "error", "x"),)
    assert with_failure_diagnostic(errors, lines, "silent") == errors
