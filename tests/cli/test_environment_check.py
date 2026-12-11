# implements: TOOL-INS-080
"""The environment check says what is missing and fails only for what is required."""

from __future__ import annotations

import io
import json

from ectt.ana.errors import LibclangNotFoundError
from ectt.cli import run
from ectt.cli.environment_check_command import check_environment
from ectt.tch.detect import DetectedCompiler

GCC14 = DetectedCompiler("gcc", "gcc", "found", "/bin/gcc", "14.2", "gcc (GCC) 14.2.0")
GCC13 = DetectedCompiler("gcc", "gcc", "found", "/bin/gcc", "13.2", "gcc (GCC) 13.2.0")
NO_GCC = DetectedCompiler("gcc", "gcc", "missing")
NO_CLANG = DetectedCompiler("clang", "clang", "missing")


def _libclang() -> str:
    return "clang version 18.1.1"


def _no_libclang() -> str:
    raise LibclangNotFoundError("libclang is not installed", reason="libclang_not_found")


def _which(*present: str):  # type: ignore[no-untyped-def]
    return lambda name: f"/bin/{name}" if name in present else None


def _status(payload: dict, target: str) -> str:
    return next(item["status"] for item in payload["environment"] if item["target"] == target)


def test_everything_present_is_ok() -> None:
    """verifies: TOOL-INS-080 - a complete environment passes."""
    payload, ok = check_environment(
        compilers=(GCC14, NO_CLANG), libclang_version=_libclang, which=_which("gcov", "gdb")
    )
    assert ok and payload["ok"] and payload["missing_required"] == []
    assert _status(payload, "mcdc") == "ok" and _status(payload, "clang") == "missing"


def test_no_host_compiler_fails_and_names_it() -> None:
    """verifies: TOOL-INS-080 - no compiler is a clear failure."""
    payload, ok = check_environment(
        compilers=(NO_GCC, NO_CLANG), libclang_version=_libclang, which=_which("gcov", "gdb")
    )
    assert not ok
    assert payload["missing_required"] == ["host compiler (gcc or clang)"]


def test_a_missing_libclang_fails_and_keeps_the_reason() -> None:
    """verifies: TOOL-INS-080 - the reason libclang did not load is reported."""
    payload, ok = check_environment(
        compilers=(GCC14, NO_CLANG), libclang_version=_no_libclang, which=_which("gcov", "gdb")
    )
    assert not ok and payload["missing_required"] == ["libclang"]
    assert "libclang is not installed" in payload["libclang"]["error"]
    assert _status(payload, "libclang") == "unsupported"


def test_optional_tools_and_old_gcc_are_reported_but_do_not_fail() -> None:
    """verifies: TOOL-INS-080 - gdb, gcov and MC/DC support never fail the check."""
    payload, ok = check_environment(compilers=(GCC13, NO_CLANG), libclang_version=_libclang, which=_which())
    assert ok
    assert _status(payload, "gdb") == "missing" and _status(payload, "gcov") == "missing"
    assert _status(payload, "mcdc") == "unsupported"


def test_the_report_is_deterministic() -> None:
    """verifies: TOOL-INS-080 - the same facts give the same report."""
    args = {"compilers": (GCC14, NO_CLANG), "libclang_version": _libclang, "which": _which("gcov")}
    assert check_environment(**args) == check_environment(**args)


def test_the_command_runs_and_its_exit_code_follows_the_report() -> None:
    """verifies: TOOL-INS-080 - the real command prints JSON and exits 0 or 1 by the report."""
    out = io.StringIO()
    code = run(["environment-check"], stdout=out, stderr=io.StringIO())
    payload = json.loads(out.getvalue())
    assert code == (0 if payload["ok"] else 1)
    assert payload["ok"] == (payload["missing_required"] == [])
