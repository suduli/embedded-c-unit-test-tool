"""A small C project with one unit that needs stubs, analysed with the real command."""

from __future__ import annotations

import io
import json
from collections.abc import Mapping
from pathlib import Path

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS

UNIT = "src/calc.c"


def cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def analyzed(tmp_path: Path, code_text: str, header: str, more: Mapping[str, str] | None = None) -> Path:
    """``tmp_path/proj with space`` with ``src/calc.c`` and ``src/dep.h``, ``more`` beside them, and ``tmp_path/ana/analysis.json``."""
    root = tmp_path / "proj with space"
    (root / "src").mkdir(parents=True)
    (root / UNIT).write_text(code_text, encoding="utf-8")
    for name, text in {"dep.h": header, **(more or {})}.items():
        (root / "src" / name).write_text(text, encoding="utf-8")
    compdb = [{"directory": str(root), "file": UNIT, "arguments": ["gcc", "-I.", "-c", UNIT]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _out, err = cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    return root
