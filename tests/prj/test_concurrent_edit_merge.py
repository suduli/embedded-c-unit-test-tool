# implements: TOOL-PRJ-060
"""Concurrent edits to project data stay local under a real ``git merge``.

SDD-003 §3 gets TOOL-PRJ-060 from file granularity (one ``.tests`` file per
unit) and from writing cases in stable id order. These tests let git itself
decide what conflicts, so no merge behaviour is assumed.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from ectt.tcm import datacases as dc

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

Cases = tuple[dc.DataDrivenTestCase, ...]


def _case(case_id: str, value: str = "1", unit: str = "adc") -> dc.DataDrivenTestCase:
    return dc.refresh_digest(
        dc.DataDrivenTestCase(
            case_id=case_id,
            unit=unit,
            function="read",
            inputs=dc.TestCaseInputs(parameters={"ch": value}),
            expected=dc.TestCaseExpected(return_value="0"),
            stubs=(),
        )
    )


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    settings = ("user.name=t", "user.email=t@example.invalid", "core.autocrlf=false", "commit.gpgsign=false")
    command = ["git", "-C", str(repo)]
    for setting in settings:
        command += ["-c", setting]
    return subprocess.run([*command, *args], capture_output=True, text=True, check=False)


def _write(repo: Path, name: str, cases: Cases) -> None:
    dc.save_test_cases_file(dc.TestCasesFile(schema_version=1, cases=cases), repo / name)


def _commit(repo: Path, message: str) -> None:
    assert _git(repo, "add", "-A").returncode == 0
    result = _git(repo, "commit", "-q", "-m", message)
    assert result.returncode == 0, result.stdout + result.stderr


def _merge(repo: Path, base: dict[str, Cases], ours: Callable[[], None], theirs: Callable[[], None]) -> bool:
    """Apply two edits on two branches of ``base``; return whether git merged them."""
    assert _git(repo, "init", "-q", "-b", "main").returncode == 0
    for name, cases in base.items():
        _write(repo, name, cases)
    _commit(repo, "base")
    assert _git(repo, "checkout", "-q", "-b", "other").returncode == 0
    theirs()
    _commit(repo, "theirs")
    assert _git(repo, "checkout", "-q", "main").returncode == 0
    ours()
    _commit(repo, "ours")
    return _git(repo, "merge", "--no-edit", "other").returncode == 0


def _values(path: Path) -> dict[str, str]:
    return {case.case_id: case.inputs.parameters["ch"] for case in dc.load_test_cases_file(path).cases}


BASE: Cases = (_case("tc-b"), _case("tc-m"), _case("tc-x"))


def test_edits_to_different_units_merge(tmp_path: Path) -> None:
    other = (_case("tc-z", unit="can"),)
    assert _merge(
        tmp_path,
        {"adc.tests": BASE, "can.tests": other},
        ours=lambda: _write(tmp_path, "adc.tests", (_case("tc-b", "2"), *BASE[1:])),
        theirs=lambda: _write(tmp_path, "can.tests", (_case("tc-z", "3", unit="can"),)),
    )
    assert _values(tmp_path / "adc.tests")["tc-b"] == "2"
    assert _values(tmp_path / "can.tests") == {"tc-z": "3"}


def test_edits_to_different_cases_of_one_unit_merge(tmp_path: Path) -> None:
    assert _merge(
        tmp_path,
        {"adc.tests": BASE},
        ours=lambda: _write(tmp_path, "adc.tests", (_case("tc-b", "2"), BASE[1], BASE[2])),
        theirs=lambda: _write(tmp_path, "adc.tests", (BASE[0], BASE[1], _case("tc-x", "3"))),
    )
    assert _values(tmp_path / "adc.tests") == {"tc-b": "2", "tc-m": "1", "tc-x": "3"}


def test_cases_added_by_two_users_merge(tmp_path: Path) -> None:
    """Each user appends in memory; id order puts the two blocks apart on disk."""
    assert _merge(
        tmp_path,
        {"adc.tests": BASE},
        ours=lambda: _write(tmp_path, "adc.tests", (*BASE, _case("tc-c"))),
        theirs=lambda: _write(tmp_path, "adc.tests", (*BASE, _case("tc-p"))),
    )
    assert sorted(_values(tmp_path / "adc.tests")) == ["tc-b", "tc-c", "tc-m", "tc-p", "tc-x"]


def test_edits_to_the_same_value_conflict(tmp_path: Path) -> None:
    assert not _merge(
        tmp_path,
        {"adc.tests": BASE},
        ours=lambda: _write(tmp_path, "adc.tests", (_case("tc-b", "2"), *BASE[1:])),
        theirs=lambda: _write(tmp_path, "adc.tests", (_case("tc-b", "3"), *BASE[1:])),
    )


def test_cases_are_written_in_id_order(tmp_path: Path) -> None:
    path = tmp_path / "adc.tests"
    _write(tmp_path, "adc.tests", (BASE[2], BASE[0], BASE[1]))
    first = path.read_bytes()
    assert [case.case_id for case in dc.load_test_cases_file(path).cases] == ["tc-b", "tc-m", "tc-x"]
    reordered = replace(dc.load_test_cases_file(path), cases=(BASE[1], BASE[2], BASE[0]))
    dc.save_test_cases_file(reordered, path)
    assert path.read_bytes() == first
