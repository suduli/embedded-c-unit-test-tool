# implements: TOOL-PRJ-100, TOOL-PRJ-110
"""``archive-export`` and ``archive-verify`` end to end through the entry point."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.cli.dispatch import run
from ectt.core.determinism import SystemClock
from ectt.exh.results import (
    ExecutionMetadata,
    ResultSet,
    dump_result_set,
    finalize_result,
)
from ectt.prj.project import Project
from ectt.rep.from_archive import report_from_archive


def _run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _inputs(tmp_path: Path) -> dict[str, str]:
    root = tmp_path / "p"
    Project.create(root, name="alpha", source_roots=["src"])
    results = tmp_path / "results.json"
    results.write_text(
        dump_result_set(
            ResultSet(
                run_id="run-1",
                execution=ExecutionMetadata(where="host", toolchain="gcc"),
                results=(finalize_result("t.a", "pass", "d" * 24),),
            )
        ),
        encoding="utf-8",
    )
    cases = tmp_path / "unit.tests.yaml"
    cases.write_text("schema_version: 1\ncases: []\n", encoding="utf-8")
    coverage = tmp_path / "coverage.json"
    coverage.write_text(json.dumps([{"unit": "src/a.c", "covered": 3, "total": 4}]), encoding="utf-8")
    return {"root": str(root), "results": str(results), "cases": str(cases), "coverage": str(coverage)}


def test_a_full_record_is_exported_verified_and_reportable(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    archive = tmp_path / "run.archive.json"
    code, out, err = _run(
        "archive-export", "--root", paths["root"], "--out", str(archive), "--results", paths["results"],
        "--test-cases", paths["cases"], "--coverage", paths["coverage"],
    )
    assert code == 0, err
    document = json.loads(archive.read_text(encoding="utf-8"))
    assert json.loads(out) == {"archive_id": document["archive_id"]}
    assert document["configuration"]["name"] == "alpha"
    assert document["test_cases"] == {"schema_version": "1", "cases": []}
    assert document["coverage"] == [{"unit": "src/a.c", "covered": 3, "total": 4}]
    assert report_from_archive(document, clock=SystemClock()) is not None

    code, out, err = _run("archive-verify", "--archive", str(archive))
    assert code == 0, err
    assert json.loads(out)["verdict"] == "reproducible"


def test_a_tampered_record_fails_verification_and_still_reports(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    archive = tmp_path / "run.archive.json"
    assert _run("archive-export", "--root", paths["root"], "--out", str(archive))[0] == 0
    archive.write_text(archive.read_text(encoding="utf-8").replace("alpha", "beta"), encoding="utf-8")
    code, out, _ = _run("archive-verify", "--archive", str(archive))
    assert code == 1
    assert json.loads(out)["verdict"] == "corrupt_record"


def test_an_invalid_result_set_writes_no_archive(tmp_path: Path) -> None:
    paths = _inputs(tmp_path)
    archive = tmp_path / "run.archive.json"
    Path(paths["results"]).write_text('{"run_id": "r"}', encoding="utf-8")
    code, _, err = _run("archive-export", "--root", paths["root"], "--out", str(archive), "--results", paths["results"])
    assert code != 0
    assert err.startswith("ectt: error:")
    assert not archive.exists()

