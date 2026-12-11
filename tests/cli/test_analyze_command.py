# implements: TOOL-PAR-100, TOOL-PAR-130
"""``ectt analyze`` over a compilation database."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from ectt.ana.persist import read_analysis_model
from ectt.cli.dispatch import run

_HEADER = "#pragma once\nstruct pt { int x; };\nint twice(int v);\n"
_SOURCE = """#include "m.h"
int limit = 3;
int run(int a)
{
    struct pt p;
    p.x = a;
    if (a > limit && a < 9) {
        return twice(p.x);
    }
    return 0;
}
"""


def _project(tmp_path: Path, sources: dict[str, str], flags: str = "-I../inc") -> Path:
    """A CMake-like layout: absolute file names, relative flags, a build folder."""
    root = tmp_path / "proj"
    for folder in ("src", "inc", "build"):
        (root / folder).mkdir(parents=True)
    (root / "inc" / "m.h").write_text(_HEADER, encoding="utf-8")
    entries = []
    for name, text in sources.items():
        path = root / "src" / name
        if text:
            path.write_text(text, encoding="utf-8")
        entries.append(
            {
                "directory": (root / "build").as_posix(),
                "file": path.as_posix(),
                "command": f"no-such-gcc {flags} -c {path.as_posix()} -o {name}.o",
            }
        )
    (root / "build" / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
    return root


def _analyze(tmp_path: Path, root: Path, *extra: str) -> tuple[int, dict[str, object], str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(
        [
            "analyze",
            "--compdb",
            str(root / "build" / "compile_commands.json"),
            "--root",
            str(root),
            "--output",
            str(tmp_path / "out"),
            *extra,
        ],
        stdout=out,
        stderr=err,
    )
    return code, json.loads(out.getvalue() or "{}"), err.getvalue()


@pytest.mark.parametrize("flags", ["-I../inc", "-I ../inc", "-iquote ../inc", "-include ../inc/m.h -I../inc"])
def test_it_writes_a_model_with_project_relative_paths(tmp_path: Path, flags: str) -> None:
    """verifies: TOOL-PAR-100"""
    code, report, errors = _analyze(tmp_path, _project(tmp_path, {"m.c": _SOURCE}, flags))
    assert (code, report["analysed"], report["failed"], report["skipped"]) == (0, ["src/m.c"], [], []), errors
    model = read_analysis_model(Path(str(report["analysis"])))
    (unit,) = model.units
    assert [function.name for function in unit.functions] == ["run"]
    assert unit.functions[0].location.file == "src/m.c"
    assert unit.decisions is not None and len(unit.decisions) == 1
    assert tmp_path.name not in Path(str(report["analysis"])).read_text(encoding="utf-8")


def test_a_failing_unit_does_not_stop_the_others(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-130"""
    sources = {"bad.c": "int broken( {\n", "gone.c": "", "m.c": _SOURCE}
    code, report, errors = _analyze(tmp_path, _project(tmp_path, sources))
    assert code == 1, errors
    assert report["analysed"] == ["src/m.c"]
    failed = {item["path"]: item["reason"] for item in report["failed"]}  # type: ignore[union-attr, index]
    assert failed == {"src/bad.c": "frontend_parse_error", "src/gone.c": "source_file_not_found"}
    assert len(read_analysis_model(Path(str(report["analysis"]))).units) == 3


def test_other_languages_and_repeated_entries_are_reported_as_skipped(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-130"""
    root = _project(tmp_path, {"m.c": _SOURCE, "start.s": "nop\n"})
    database = root / "build" / "compile_commands.json"
    entries = json.loads(database.read_text(encoding="utf-8"))
    database.write_text(json.dumps([*entries, entries[0]]), encoding="utf-8")
    code, report, errors = _analyze(tmp_path, root)
    assert code == 0, errors
    assert report["skipped"] == [
        {"path": "src/start.s", "reason": "not_a_c_source"},
        {"path": "src/m.c", "reason": "duplicate_entry"},
    ]


def test_an_output_folder_inside_the_project_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-100"""
    root = _project(tmp_path, {"m.c": _SOURCE})
    code, report, errors = _analyze(tmp_path, root, "--output", str(root / "build" / "ectt"))
    assert code == 1 and report == {}
    assert "root_overlap" in errors


@pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc is not installed")
def test_system_headers_come_from_the_compiler_the_user_names(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-100"""
    root = _project(tmp_path, {"m.c": "#include <stdint.h>\nuint8_t low(uint16_t v) { return (uint8_t)v; }\n"})
    code, report, errors = _analyze(tmp_path, root, "--system-headers-from", "gcc")
    assert (code, report["analysed"]) == (0, ["src/m.c"]), errors
