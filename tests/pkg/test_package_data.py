"""A built package carries every data file the source tree has (issue #169)."""

from __future__ import annotations

import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_every_data_file_is_declared_as_package_data() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared: set[pathlib.Path] = set()
    for package, patterns in project["tool"]["setuptools"]["package-data"].items():
        for pattern in patterns:
            declared.update((ROOT / "src").joinpath(*package.split(".")).glob(pattern))
    data = {
        path
        for path in (ROOT / "src" / "ectt").rglob("*")
        if path.is_file() and path.suffix not in {".py", ".pyc"}
    }
    assert sorted(data - declared) == []
