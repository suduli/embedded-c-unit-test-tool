# implements: TOOL-PRJ-090
"""``project-check`` reports stored references that no longer resolve."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.cli.dispatch import run
from ectt.prj.project import Project


def _run(root: Path) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(["project-check", "--root", str(root)], stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _project(tmp_path: Path, *, make_source: bool, output: str | None = None) -> Path:
    root = tmp_path / "p"
    Project.create(root, name="alpha", source_roots=["src"], output_root=output)
    if make_source:
        (root / "src").mkdir()
    return root


def test_a_sound_project_succeeds(tmp_path: Path) -> None:
    code, out, err = _run(_project(tmp_path, make_source=True))
    assert code == 0, err
    assert json.loads(out) == {"dangling_references": []}


def test_a_missing_source_root_is_reported_and_fails(tmp_path: Path) -> None:
    code, out, _ = _run(_project(tmp_path, make_source=False))
    assert code == 1
    assert json.loads(out)["dangling_references"] == [
        {"kind": "source_root", "owner": "ectt.project", "reason": "missing_target", "required": True, "target": "src"}
    ]


def test_a_missing_output_root_is_reported_but_does_not_fail(tmp_path: Path) -> None:
    code, out, _ = _run(_project(tmp_path, make_source=True, output="build"))
    assert code == 0
    assert [r["kind"] for r in json.loads(out)["dangling_references"]] == ["output_root"]


def test_a_directory_without_a_project_is_a_tool_error(tmp_path: Path) -> None:
    code, out, err = _run(tmp_path)
    assert code == 1
    assert out == ""
    assert "project_root_not_found" in err.lower() or "ectt.project" in err
