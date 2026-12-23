# verifies: TOOL-PAR-130, TOOL-NFR-060
"""Parsing in worker processes (#499): same bytes, a crash costs one file, nothing left running."""

from __future__ import annotations

import json
import multiprocessing
import os
from concurrent.futures import Future
from pathlib import Path

import pytest

import ectt.ana.driver as driver
from ectt.ana.persist import assemble_analysis_model
from ectt.core.determinism import FixedClock, canonical_json_bytes
from ectt.ing.compdb_adapter import load_compdb


def _double(value: int) -> int:
    if value == 3:
        os._exit(1)  # a crash, not an exception
    return value * 2


def _model(tmp_path: Path, jobs: int) -> bytes:
    root = tmp_path / "root dir"
    database = load_compdb(tmp_path / "compile_commands.json", project_root=root)
    run = driver.analyze_database(database, root, jobs=jobs)
    model = assemble_analysis_model(run.units, clock=FixedClock("2026-01-01T00:00:00+00:00"), source_root=root)
    return canonical_json_bytes(model.to_dict())


def test_one_and_four_jobs_give_the_same_bytes(tmp_path: Path) -> None:
    root = tmp_path / "root dir"
    root.mkdir()
    entries = []
    for index in range(6):
        body = "int f( {" if index == 2 else f"typedef struct {{ int x; }} S{index}; int f{index}(S{index} s);"
        (root / f"u{index}.c").write_text(body + "\n", encoding="utf-8")
        entries.append({"directory": str(root), "file": f"u{index}.c", "arguments": ["gcc", "-c", f"u{index}.c"]})
    (tmp_path / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")

    assert _model(tmp_path, 1) == _model(tmp_path, 4)
    assert multiprocessing.active_children() == []


def test_a_crashed_worker_costs_only_its_own_task() -> None:
    assert driver._run_parallel(_double, [(n,) for n in range(6)], jobs=2) == [0, 2, 4, None, 8, 10]
    assert multiprocessing.active_children() == []


def test_a_crashed_parse_is_reported_as_that_file_s_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "a.c").write_text("int a(void) { return 0; }\n", encoding="utf-8")
    (tmp_path / "b.c").write_text("int b(void) { return 0; }\n", encoding="utf-8")
    entries = [{"directory": str(tmp_path), "file": n, "arguments": ["gcc", "-c", n]} for n in ("a.c", "b.c")]
    (tmp_path / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
    database = load_compdb(tmp_path / "compile_commands.json", project_root=tmp_path)
    ok = driver._analyze_one("a.c", [], tmp_path.resolve(), None, ())
    monkeypatch.setattr(driver, "_run_parallel", lambda *_a: [ok, None])

    run = driver.analyze_database(database, tmp_path, jobs=2)

    assert [u.status for u in run.units] == ["parsed", "failed"]
    assert run.units[1].path == "b.c" and run.units[1].failure is not None
    assert run.units[1].failure.reason == "worker_crashed"


def test_cancelling_stops_the_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(self: Future[int], timeout: float | None = None) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(Future, "result", interrupted)
    with pytest.raises(KeyboardInterrupt):
        driver._run_parallel(_double, [(1,), (2,)], jobs=2)

    assert multiprocessing.active_children() == []
