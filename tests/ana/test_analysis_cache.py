# verifies: TOOL-PAR-100, TOOL-NFR-060
"""The per-file analysis cache (#498): same bytes warm or cold, and never a stale answer."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

import ectt.ana.driver as driver
from ectt.ana.cache import AnalysisCache
from ectt.ana.persist import assemble_analysis_model
from ectt.core.determinism import FixedClock, canonical_json_bytes
from ectt.core.fs import OutputRoot
from ectt.ing.compdb_adapter import load_compdb

_CLOCK = FixedClock("2026-01-01T00:00:00+00:00")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "pro jekt ü"
    (root / "inc").mkdir(parents=True)
    (root / "inc" / "a.h").write_text("typedef struct { int x; } S;\n", encoding="utf-8")
    (root / "a.c").write_text(
        '#include "a.h"\nstatic int g;\nint f(S *s) { if (s->x > LIMIT && g) return 1; return 0; }\n',
        encoding="utf-8",
    )
    _compdb(root, "-DLIMIT=1")
    _backdate(root)
    return root


def _backdate(root: Path) -> None:
    """A file written just now is deliberately not cached (it may still be changing)."""
    for path in [root, *root.rglob("*")]:
        os.utime(path, ns=(10**18, 10**18))


def _compdb(root: Path, define: str) -> None:
    command = ["gcc", define, "-Iinc", "-c", "a.c"]
    (root.parent / "compile_commands.json").write_text(
        json.dumps([{"directory": str(root), "file": "a.c", "arguments": command}]), encoding="utf-8"
    )


def _run(root: Path, versions: tuple[str, ...] = ("1",)) -> tuple[bytes, list[str], int]:
    """(model bytes, cache warnings, how many files were parsed)."""
    database = load_compdb(root.parent / "compile_commands.json", project_root=root)
    output = OutputRoot(root.parent / "out", source_roots=[root])
    cache = AnalysisCache(output, root.resolve(), versions)
    parsed: list[str] = []
    real = driver.parse

    def counting(source, **kwargs):
        parsed.append(source)
        return real(source, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(driver, "parse", counting)
        run = driver.analyze_database(database, root, cache=cache)
    model = assemble_analysis_model(run.units, clock=_CLOCK, source_root=root)
    return canonical_json_bytes(model.to_dict()), cache.warnings, len(parsed)


def test_warm_output_is_byte_identical_to_cold_and_to_no_cache(project: Path) -> None:
    cold, _, parsed_cold = _run(project)
    warm, warnings, parsed_warm = _run(project)
    database = load_compdb(project.parent / "compile_commands.json", project_root=project)
    plain = assemble_analysis_model(
        driver.analyze_database(database, project).units, clock=_CLOCK, source_root=project
    )

    assert (parsed_cold, parsed_warm, warnings) == (1, 0, [])
    assert cold == warm == canonical_json_bytes(plain.to_dict())


@pytest.mark.parametrize("change", ["source", "header", "flags", "new_header", "versions"])
def test_a_changed_input_is_parsed_again(project: Path, change: str) -> None:
    _run(project)
    versions = ("1",)
    if change == "source":
        (project / "a.c").write_text("int f(void) { return 2; }\n", encoding="utf-8")
    elif change == "header":
        (project / "inc" / "a.h").write_text("typedef struct { int x; int y; } S;\n", encoding="utf-8")
    elif change == "flags":
        _compdb(project, "-DLIMIT=2")
    elif change == "new_header":  # sits beside the source, so it now wins over inc/a.h
        (project / "a.h").write_text("typedef struct { long x; } S;\n", encoding="utf-8")
    else:
        versions = ("2",)

    assert _run(project, versions)[2] == 1


def test_a_corrupt_entry_is_ignored_with_a_warning(project: Path) -> None:
    cold, _, _ = _run(project)
    (entry,) = (project.parent / "out" / "cache").glob("*.json")
    entry.write_text("{not json", encoding="utf-8")

    again, warnings, parsed = _run(project)

    assert again == cold and parsed == 1 and "a.c" in warnings[0]


def test_a_failed_unit_is_not_stored(project: Path) -> None:
    (project / "a.c").write_text("int f( {\n", encoding="utf-8")
    database = load_compdb(project.parent / "compile_commands.json", project_root=project)
    output = OutputRoot(project.parent / "out", source_roots=[project])
    cache = AnalysisCache(output, project.resolve(), ["1"])

    run = driver.analyze_database(database, project, cache=cache)

    assert run.units[0].status == "failed" and not (project.parent / "out" / "cache").exists()


def test_an_edit_made_while_parsing_is_not_cached_as_current(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = driver.parse

    def parse_then_edit(source, **kwargs):
        parsed = real(source, **kwargs)
        (project / "inc" / "a.h").write_text("typedef struct { int x; int y; } S;\n", encoding="utf-8")
        return parsed

    database = load_compdb(project.parent / "compile_commands.json", project_root=project)
    output = OutputRoot(project.parent / "out", source_roots=[project])
    with monkeypatch.context() as patch:
        patch.setattr(driver, "parse", parse_then_edit)
        driver.analyze_database(database, project, cache=AnalysisCache(output, project.resolve(), ["1"]))

    assert _run(project)[2] == 1


def test_the_tool_s_own_output_inside_the_project_does_not_invalidate(project: Path) -> None:
    _compdb(project, "-DLIMIT=1")
    (project.parent / "compile_commands.json").write_text(
        json.dumps([{"directory": str(project), "file": "a.c", "arguments": ["gcc", "-DLIMIT=1", "-I.", "-Iinc", "-c", "a.c"]}]),
        encoding="utf-8",
    )
    _run(project)
    generated = project / "build" / "ectt"
    OutputRoot(generated, source_roots=[]).write_bytes("harness/ectt_stubs.h", b"int stub;\n")
    os.utime(project, ns=(10**18, 10**18))

    assert _run(project)[2] == 0


def test_every_sample_source_reads_back_from_the_cache_unchanged(tmp_path: Path) -> None:
    tests = Path(__file__).resolve().parents[1]
    root = tmp_path / "root"
    root.mkdir()
    entries = []
    for index, source in enumerate(sorted([*tests.rglob("*.c"), *tests.rglob("*.h")])):
        shutil.copy(source, root / source.name)
        if source.suffix == ".c":
            entries.append({"directory": str(root), "file": source.name, "arguments": ["gcc", "-I.", "-c", source.name]})
    (tmp_path / "compile_commands.json").write_text(json.dumps(entries), encoding="utf-8")
    _backdate(root)

    cold, _, parsed_cold = _run(root)
    warm, warnings, parsed_warm = _run(root)

    assert warnings == [] and cold == warm
    assert parsed_cold - parsed_warm > 5, "too few samples analyse to test the round trip"
