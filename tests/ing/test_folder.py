# verifies: TOOL-ING-010
"""A folder of C code without a compilation database."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.ing.folder import NoSourcesError, folder_database


def _file(path: Path, text: str = "int x;\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_every_source_is_an_entry_and_header_folders_are_searched(tmp_path: Path) -> None:
    for name in ("src/a.c", "src/deep/b.c", "include/a.h", "build/gen.c", "build-arm/gen.c", ".git/x.c"):
        _file(tmp_path / name)
    database = folder_database(tmp_path)
    assert sorted(Path(entry.file).name for entry in database) == ["a.c", "b.c"]
    for entry in database:
        folders = [Path(flag[2:]) for flag in entry.arguments if flag.startswith("-I")]
        assert folders == [Path("include")]


def test_a_folder_without_sources_is_refused_by_name(tmp_path: Path) -> None:
    _file(tmp_path / "only.h")
    with pytest.raises(NoSourcesError) as caught:
        folder_database(tmp_path)
    assert caught.value.reason == "no_c_sources" and str(tmp_path) in str(caught.value)
