# implements: TOOL-NFR-190
"""Command-line text comes from the message catalogue, not from the code.

Scope (owner decision, 2026-12-11): ``ectt.cli`` and the operation catalogue.
Engine error messages are not covered yet.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from ectt.core.text import default_catalog

PACKAGE = Path(__file__).parents[2] / "src" / "ectt"
SOURCES = [*sorted((PACKAGE / "cli").glob("*.py")), PACKAGE / "api" / "catalogue.py"]
TEXT_KEYWORDS = {"help", "description", "summary"}


def _is_literal(node: ast.expr) -> bool:
    return isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str))


def _hard_coded(source: str, *, check_errors: bool) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        lines += [k.value.lineno for k in node.keywords if k.arg in TEXT_KEYWORDS and _is_literal(k.value)]
        # TypeError reports a programming mistake, not something a user can act on.
        raises = (name.endswith("Error") and name != "TypeError") or name == "OperationNotAvailable"
        if node.args and _is_literal(node.args[0]) and (name == "print" or (check_errors and raises)):
            lines.append(node.args[0].lineno)
    return lines


@pytest.mark.parametrize("path", SOURCES, ids=[p.name for p in SOURCES])
def test_no_user_text_is_hard_coded(path: Path) -> None:
    # The catalogue module's errors report registration mistakes by developers.
    found = _hard_coded(path.read_text(encoding="utf-8"), check_errors=path.name != "catalogue.py")
    assert not found, f"{path.name}: move the text on line(s) {found} into ectt.core.text"


def test_the_scan_sees_hard_coded_text() -> None:
    sample = 'p.add_argument("--x", help="text")\nraise CliError(f"bad {x}")\nprint("hello")\n'
    assert sorted(_hard_coded(sample, check_errors=True)) == [1, 2, 3]


def test_every_key_the_command_line_uses_exists() -> None:
    keys = set(default_catalog().keys())
    used: set[str] = set()
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "text_for":
                argument = node.args[0]
                assert isinstance(argument, ast.Constant)
                used.add(argument.value)
    assert used - keys == set()
    assert {key for key in keys if key.startswith("cli.")} - used == set()
