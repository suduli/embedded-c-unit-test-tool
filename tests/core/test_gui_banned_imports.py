# verifies: TOOL-LIC-020
"""The product imports no GPL-only Qt module or other strong-copyleft widget library."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "ectt"

BANNED = frozenset(
    {
        "Qsci",
        "QScintilla",
        "qfluentwidgets",
    }
)
#: The Qt modules the window may use. Others, such as QtCharts and QtNetworkAuth, are GPL-only.
#: QtPdf is offered under the LGPL (the wheel's SBOM and doc.qt.io/qt-6/qtpdf-index.html).
ALLOWED_QT = frozenset({"QtCore", "QtGui", "QtWidgets", "QtSvg", "QtPdf", "QtPdfWidgets"})


def _banned(name: str) -> bool:
    parts = name.split(".")
    return bool(BANNED.intersection(parts)) or (
        parts[0] in ("PySide6", "PyQt6") and len(parts) > 1 and parts[1].startswith("Qt") and parts[1] not in ALLOWED_QT
    )


def _banned_lines(source: str) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [f"{node.module or ''}.{alias.name}" for alias in node.names]
        else:
            continue
        if any(map(_banned, names)):
            lines.append(node.lineno)
    return sorted(lines)


@pytest.mark.parametrize(
    "source",
    [
        "import PySide6.QtCharts",
        "import PySide6.QtGraphs as graphs",
        "from PySide6 import QtWidgets, QtCharts",
        "from PySide6.QtCharts import QChart",
        "from PySide6.QtNetworkAuth import QOAuth2AuthorizationCodeFlow",
        "from PyQt6 import Qsci",
        "from PyQt6.Qsci import QsciScintilla",
        "import qfluentwidgets",
        "from qfluentwidgets import FluentWindow",
        "def later():\n    from PySide6 import QtQuick3D",
    ],
)
def test_scanner_finds_each_form(source: str) -> None:
    assert _banned_lines(source) == [source.count("\n") + 1]


def test_scanner_passes_allowed_imports() -> None:
    assert _banned_lines("from PySide6.QtCore import Qt, QtMsgType\nimport PySide6.QtCore\nfrom . import x\n# QtCharts") == []


def test_source_tree_has_no_banned_import() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert files
    offenders = [
        f"{path.relative_to(SRC.parent).as_posix()}:{line}"
        for path in files
        for line in _banned_lines(path.read_text(encoding="utf-8-sig"))
    ]
    assert offenders == []
