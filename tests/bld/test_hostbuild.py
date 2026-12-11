"""Host build of a harness: test discovery, the driver and GCC (issue #432)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ectt.bld.hostbuild import HostBuildError, build_host_executable, find_tests
from ectt.gen.protocol import RESULT_PROTOCOL_BLOCK, SETUP_TEARDOWN_BLOCK

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

TESTS = r"""
/* void ectt_test_commented(void) {} */
#if 0
void ectt_test_disabled(void) {}
#endif
void ectt_test_zulu(void) { printf("no newline"); }
void ectt_test_alpha(void)
{
    printf("partial");
    ectt_fail("value", "1", "2", "t.c", 7u);
}
void ectt_test_helper_declaration(void);
const char *ectt_note = "void ectt_test_in_string(void) {";
"""


def _harness(tmp_path: Path, tests: str = TESTS) -> Path:
    path = tmp_path / "harness.c"
    path.write_text("\n".join([RESULT_PROTOCOL_BLOCK, SETUP_TEARDOWN_BLOCK, tests]), encoding="utf-8")
    return path


def test_find_tests_lists_defined_tests_in_source_order(tmp_path: Path) -> None:
    assert find_tests(_harness(tmp_path), cwd=tmp_path, cflags=()) == ("zulu", "alpha")


def test_built_executable_runs_one_selected_test_with_clean_protocol_lines(tmp_path: Path) -> None:
    harness = _harness(tmp_path)
    build_dir = tmp_path / "out dir"
    build_dir.mkdir()
    executable = build_host_executable(
        harness=harness, sources=(), tests=("zulu", "alpha"), build_dir=build_dir, cwd=tmp_path, cflags=()
    )

    def run(name: str) -> list[str]:
        done = subprocess.run([str(executable), "--ectt-select", name], capture_output=True, text=True, check=False)
        return [line for line in done.stdout.splitlines() if line.startswith(("RESULT", "FAILURE"))]

    assert run("zulu") == ["RESULT zulu pass"]
    assert run("alpha") == ["FAILURE alpha value 1 2 t.c 7", "RESULT alpha fail"]
    unknown = subprocess.run([str(executable), "--ectt-select", "nope"], capture_output=True, check=False)
    assert unknown.returncode != 0 and unknown.stdout == b""


def test_a_compile_error_carries_the_compiler_text(tmp_path: Path) -> None:
    harness = _harness(tmp_path, "void ectt_test_a(void) { not_declared(); }\n")
    with pytest.raises(HostBuildError) as caught:
        build_host_executable(
            harness=harness, sources=(), tests=("a",), build_dir=tmp_path, cwd=tmp_path, cflags=()
        )
    assert caught.value.reason == "compile_failed"
    assert any("not_declared" in line for line in caught.value.diagnostics)


def test_a_missing_compiler_is_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    harness = _harness(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(HostBuildError) as caught:
        find_tests(harness, cwd=tmp_path, cflags=())
    assert caught.value.reason == "compiler_not_found"
