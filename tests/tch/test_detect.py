# implements: TOOL-TCH-010
"""Host compiler detection and version report."""

from __future__ import annotations

import io
import json
import shutil
import subprocess

import pytest

from ectt.cli.dispatch import run
from ectt.tch.detect import detect_host_compilers

_BANNERS = {
    "/usr/bin/gcc": "gcc (Ubuntu 13.3.0-6ubuntu2~24.04) 13.3.0\nCopyright (C) 2023\n",
    "/usr/bin/clang": "Ubuntu clang version 18.1.3 (1ubuntu1)\nTarget: x86_64\n",
}


def test_found_compilers_report_path_and_version() -> None:
    """verifies: TOOL-TCH-010"""
    gcc, clang = detect_host_compilers(
        executable_resolver=lambda name: f"/usr/bin/{name}", version_runner=_BANNERS.__getitem__
    )
    assert (gcc.name, gcc.status, gcc.version) == ("gcc", "found", "13.3")
    assert (clang.name, clang.status, clang.version) == ("clang", "found", "18.1")
    assert clang.banner == "Ubuntu clang version 18.1.3 (1ubuntu1)"


def test_missing_compiler_is_reported_and_never_run() -> None:
    """verifies: TOOL-TCH-010"""

    def refuse(path: str) -> str:
        raise AssertionError(path)

    results = detect_host_compilers(executable_resolver=lambda name: None, version_runner=refuse)
    assert [item.status for item in results] == ["missing", "missing"]


@pytest.mark.parametrize(
    "failure",
    [OSError("cannot execute"), subprocess.CalledProcessError(1, "gcc"), subprocess.TimeoutExpired("gcc", 30), None],
)
def test_a_compiler_that_gives_no_version_is_unreadable(failure: Exception | None) -> None:
    """verifies: TOOL-TCH-010"""

    def runner(path: str) -> str:
        if failure is not None:
            raise failure
        return "no digits here\n"

    results = detect_host_compilers(executable_resolver=lambda name: name, version_runner=runner)
    assert [(item.status, item.version) for item in results] == [("unreadable", "")] * 2


def test_command_reports_the_real_host_compilers() -> None:
    """verifies: TOOL-TCH-010"""
    out = io.StringIO()
    code = run(["compiler-check"], stdout=out, stderr=io.StringIO())
    compilers = {item["name"]: item for item in json.loads(out.getvalue())["compilers"]}
    assert code == (0 if any(item["status"] == "found" for item in compilers.values()) else 1)
    for name in ("gcc", "clang"):
        item = compilers[name]
        if shutil.which(name) is None:
            assert item["status"] == "missing", item
            continue
        # A real tool on a loaded machine may not answer (seen with clang on a
        # Windows CI runner); that is what "unreadable" reports.
        assert item["status"] in ("found", "unreadable"), item
        assert bool(item["version"]) == (item["status"] == "found"), item
