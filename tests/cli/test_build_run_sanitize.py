# implements: TOOL-EXE-090
"""``build-run --sanitize``: the flags reach the compiler and a report fails the test (issue #505)."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ectt.bld.hostbuild import HostBuildError
from ectt.cli import build_run
from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from ectt.exh.results import ExecutionMetadata
from ectt.exh.runner import TestBinding, allocate_attempt, mark_built, run_isolated
from tests.cli.test_build_run import _build_run, _write_tests, project  # noqa: F401 - fixture

_GCC = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")


def _links_sanitizers(directory: Path) -> bool:
    source = directory / "probe.c"
    source.write_text("int main(void) { return 0; }\n", encoding="utf-8")
    command = ["gcc", "-fsanitize=address,undefined", str(source), "-o", str(directory / "probe")]
    return subprocess.run(command, capture_output=True, check=False).returncode == 0


@_GCC
def test_the_flags_reach_the_compiler(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    seen: list[str] = []

    def build(**kwargs: object) -> Path:
        seen.extend(kwargs["cflags"])  # type: ignore[call-overload]
        raise HostBuildError("stop here", diagnostics=["stopped"])

    monkeypatch.setattr(build_run, "build_host_executable", build)
    _write_tests(project, "void ectt_test_one(void) {}\n")
    code, _, err = _build_run(project, "--sanitize", "undefined,address")
    assert code == EXIT_TOOL_ERROR, err
    assert "-fsanitize=address,undefined" in seen
    assert "-fno-sanitize-recover=undefined" in seen


def test_an_unknown_sanitizer_is_refused(tmp_path: Path) -> None:
    (tmp_path / "harness.c").write_text("", encoding="utf-8")
    (tmp_path / "u.c").write_text("", encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = run(
        ["build-run", "--root", str(tmp_path), "--unit", "u.c", "--harness", str(tmp_path),
         "--output", str(tmp_path.parent / "o"), "--sanitize", "thread"],
        stdout=out, stderr=err,
    )
    assert code == EXIT_TOOL_ERROR
    assert "unknown sanitizer mode(s): thread" in out.getvalue() + err.getvalue()


def test_a_report_after_a_pass_fails_the_test(tmp_path: Path) -> None:
    script = tmp_path / "fake.py"
    script.write_text(
        "import sys\nprint('RESULT t pass')\n"
        "print('u.c:3:5: runtime error: signed integer overflow', file=sys.stderr)\n",
        encoding="utf-8",
    )
    attempt = allocate_attempt(ExecutionMetadata(where="host", toolchain="gcc"), [TestBinding("t", "ab" * 32)])
    executed = run_isolated(
        mark_built(attempt), script, argv_prefix=[sys.executable], current_digests={"t": "ab" * 32},
        timeout_seconds=30, check_stderr=lambda text: build_run._sanitizer_failures(text, "u.c"),
    )
    (record,) = executed.result_set.results
    assert record.outcome == "fail"
    assert record.failures[0].assertion == "sanitizer:undefined"
    assert (record.failures[0].location.file, record.failures[0].location.line) == ("u.c", 3)


@_GCC
def test_signed_overflow_fails_the_real_run(project: Path, tmp_path_factory: pytest.TempPathFactory) -> None:  # noqa: F811
    if not _links_sanitizers(tmp_path_factory.mktemp("probe")):
        pytest.skip("this gcc has no sanitizer libraries")
    _write_tests(project, "void ectt_test_overflow(void) { (void)calc_add(2147483647, 1); }\n")
    code, out, err = _build_run(project, "--sanitize", "undefined")
    assert code == EXIT_TEST_FAILURE, err + out
    (result,) = json.loads(out)["result_set"]["results"]
    assert result["failures"][0]["assertion"] == "sanitizer:undefined"
    assert result["failures"][0]["location"]["file"].endswith("my project/src/calc.c")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("/tmp/my project/src/calc.c:3:5: runtime error: signed integer overflow", "/tmp/my project/src/calc.c"),
        ("C:/my project/calc.c:3:5: runtime error: signed integer overflow", "C:/my project/calc.c"),
        ("SUMMARY: AddressSanitizer: heap-buffer-overflow /tmp/my project/calc.c:3 in f", "/tmp/my project/calc.c"),
    ],
)
def test_a_path_with_a_space_is_kept_whole(line: str, expected: str) -> None:
    (failure,) = build_run._sanitizer_failures(line, "u.c")
    assert (failure.location.file, failure.location.line) == (expected, 3)


@_GCC
def test_coverage_and_sanitizers_in_one_run(project: Path, tmp_path_factory: pytest.TempPathFactory) -> None:  # noqa: F811
    """An environment can ask for both, so the window passes both."""
    if not _links_sanitizers(tmp_path_factory.mktemp("probe")):
        pytest.skip("this gcc has no sanitizer libraries")
    _write_tests(project, "void ectt_test_one(void) { (void)calc_add(1, 2); }\n")
    code, out, err = _build_run(project, "--sanitize", "address,undefined", "--coverage")
    assert code == EXIT_SUCCESS, err + out
