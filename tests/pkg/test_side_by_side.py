"""Versions install next to each other, share read-only, and leave projects alone (WP-PKG-03/06).

Verifies: TOOL-INS-050, TOOL-INS-060, TOOL-INS-100.
"""

from __future__ import annotations

import json
import pathlib
import stat

from tests.pkg.installs import make_install, run_cli


def _files(root: pathlib.Path) -> dict[str, bytes]:
    """Every file, plus every directory (empty content), so a new one is seen too."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else b""
        for path in root.rglob("*")
    }


def test_two_installations_each_report_their_own_version(tmp_path: pathlib.Path) -> None:
    """verifies: TOOL-INS-050"""
    for version in ("1.0.0", "2.0.0"):
        make_install(tmp_path, version)
    for version in ("1.0.0", "2.0.0", "1.0.0"):
        result = run_cli(tmp_path / f"ectt-{version}", tmp_path, "version")
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["tool_version"] == version


def test_a_newer_version_reads_a_project_without_changing_it(tmp_path: pathlib.Path) -> None:
    """verifies: TOOL-INS-060"""
    old = make_install(tmp_path, "1.0.0")
    new = make_install(tmp_path, "2.0.0")
    project = tmp_path / "project"
    created = run_cli(old, tmp_path, "project-create", "--root", str(project))
    assert created.returncode == 0, created.stdout + created.stderr
    before = _files(project)
    assert before
    for operation in ("project-show", "project-check"):
        result = run_cli(new, tmp_path, operation, "--root", str(project))
        assert result.returncode == 0, result.stdout + result.stderr
    assert _files(project) == before


def test_a_read_only_installation_is_usable_and_stays_unchanged(tmp_path: pathlib.Path) -> None:
    """verifies: TOOL-INS-100"""
    home = make_install(tmp_path, "1.0.0")
    before = _files(home)
    files = [path for path in home.rglob("*") if path.is_file()]
    for path in files:
        path.chmod(stat.S_IREAD)
    try:
        project = tmp_path / "project"
        for operation in ("project-create", "project-show"):
            result = run_cli(home, tmp_path, operation, "--root", str(project))
            assert result.returncode == 0, result.stdout + result.stderr
        assert _files(home) == before
    finally:
        for path in files:
            path.chmod(stat.S_IREAD | stat.S_IWRITE)
