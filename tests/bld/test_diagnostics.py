# implements: DSN-BLD-050
"""Structured build diagnostics from real compiler and linker output."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ectt.bld.diagnostics import BuildDiagnostic, parse_build_diagnostics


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
