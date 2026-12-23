# verifies: TOOL-PAR-130, TOOL-NFR-060
"""Parsing in worker processes (#499): same bytes, a crash costs one file, nothing left running."""

from __future__ import annotations

import json
import multiprocessing
import os
import subprocess
import sys
import time
from concurrent.futures import Future
from pathlib import Path

import pytest

import ectt.ana.driver as driver
from ectt.ana.errors import UnsupportedDialectError
from ectt.ana.persist import assemble_analysis_model
from ectt.core.determinism import FixedClock, canonical_json_bytes
from ectt.gui.commandline import kill_process_tree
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


def _report_and_hang(folder: str) -> None:
    Path(folder, f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    time.sleep(120)


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False)
        return str(pid) in listed.stdout.split()
    try:
        state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state != "Z"


@pytest.mark.parametrize("how", ["tree", "parent_only"])
def test_stopping_the_run_leaves_no_parser_process(tmp_path: Path, how: str) -> None:
    """``tree`` is what the window's Cancel does; ``parent_only`` is a killed command."""
    code = (
        "import sys; from ectt.ana.driver import _run_parallel; "
        "from tests.ana.test_parallel_parse import _report_and_hang; "
        "_run_parallel(_report_and_hang, [(sys.argv[1],), (sys.argv[1],)], 2)"
    )
    repository = Path(__file__).resolve().parents[2]
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join([str(repository / "src"), str(repository)])}
    parent = subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], env=environment, cwd=repository)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and len(list(tmp_path.glob("*.pid"))) < 2:
            time.sleep(0.05)
        workers = [int(path.stem) for path in tmp_path.glob("*.pid")]
        assert len(workers) == 2 and all(_alive(pid) for pid in workers)

        if how == "tree":
            kill_process_tree(parent.pid)
        else:
            parent.kill()
        parent.wait(30)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and any(_alive(pid) for pid in workers):
            time.sleep(0.2)
        assert not any(_alive(pid) for pid in workers)
    finally:
        parent.kill()


@pytest.mark.parametrize("jobs", [1, 4])
def test_an_unsupported_dialect_fails_the_same_way_in_a_worker(tmp_path: Path, jobs: int) -> None:
    for name in ("a.c", "b.c"):
        (tmp_path / name).write_text("int x;\n", encoding="utf-8")
    entries = [
        {"directory": str(tmp_path), "file": name, "arguments": ["gcc", std, "-c", name]}
        for name, std in (("a.c", "-std=bogus"), ("b.c", "-std=c11"))
    ]
    (tmp_path / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
    database = load_compdb(tmp_path / "compile_commands.json", project_root=tmp_path)

    with pytest.raises(UnsupportedDialectError, match="bogus"):
        driver.analyze_database(database, tmp_path, jobs=jobs)
