"""Stand-in installations: a copy of the package with its own distribution metadata.

There is no release archive yet (WP-PKG-01), so each "installation" is a
directory holding the source package and a minimal dist-info.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def make_install(parent: pathlib.Path, version: str) -> pathlib.Path:
    home = parent / f"ectt-{version}"
    shutil.copytree(
        ROOT / "src" / "ectt", home / "ectt", ignore=shutil.ignore_patterns("__pycache__")
    )
    metadata = home / f"ectt-{version}.dist-info" / "METADATA"
    metadata.parent.mkdir()
    metadata.write_text(f"Metadata-Version: 2.1\nName: ectt\nVersion: {version}\n", encoding="utf-8")
    return home


def run_cli(
    home: pathlib.Path, cwd: pathlib.Path, *arguments: str
) -> subprocess.CompletedProcess[str]:
    code = (
        "import sys; home = sys.argv[1]; sys.path.insert(0, home); import ectt; "
        "assert ectt.__file__.startswith(home), ectt.__file__; "
        "from ectt.cli.dispatch import run; sys.exit(run(sys.argv[2:]))"
    )
    return subprocess.run(
        [sys.executable, "-c", code, str(home), *arguments],
        cwd=cwd, check=False, capture_output=True, text=True, timeout=240,
        # A read-only share takes no bytecode cache; anything else written there is ours.
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
