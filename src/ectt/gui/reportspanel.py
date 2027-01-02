# implements: TOOL-UIX-300
"""The Reports tab: make a report with ``report-generate``, read it here, and go back to earlier ones.

The recent list is the ``reports`` folder of the chosen environment itself, newest first.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.coverage import unit_choices
from ectt.gui.enginerun import EngineRun
from ectt.gui.feedback import MessageLabel
from ectt.gui.treemodel import Tree

__all__ = ["ReportsPanel"]

_KINDS = ("html", "pdf", "text", "junit", "lcov", "cobertura")
_LISTED = (".html", ".pdf", ".txt", ".xml", ".info")


def _for_qt(report: str) -> str:
    """The HTML report with a style sheet Qt can read.

    Qt reads only part of CSS and drops the report's whole sheet, and with it the colours of the
    source lines. Those rules are taken from the report itself, with its light theme's text colour.
    """
    sheet = re.search(r"<style>.*?</style>", report, re.DOTALL)
    ink = re.search(r"--fg:([^;}]+)", sheet[0]) if sheet else None
    if sheet is None or ink is None:
        return report
    rules = "".join(
        f".{name}{{background-color:{paper};color:{ink[1]}}}"
        for name, paper in re.findall(r"\.(\w+)\{background:(#\w+)\}", sheet[0])
    )
    return report.replace(sheet[0], f"<style>{rules}</style>", 1)


def _why_partial(notes: list[str]) -> str:
    """The first few reasons: a large project can have one for every test, too many to lay out."""
    why = "; ".join(notes[:5]) or text_for("gui.reports.not_all_run")
    if len(notes) > 5:
        why += " " + text_for("gui.reports.more", count=len(notes) - 5)
    return text_for("gui.reports.partial", why=why)


class _Browser(QTextBrowser):
    """Shows the text of a report and nothing else: it loads no file or address the report names."""

    def __init__(self) -> None:
        super().__init__()
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._follow)

    def _follow(self, url: QUrl) -> None:
        if url.toString().startswith("#"):
            self.scrollToAnchor(url.fragment())

    def loadResource(self, kind: int, name: QUrl | str) -> Any:
        return None


class ReportsPanel(QWidget):
    """Choose a kind and a scope of the loaded tree, make the report, and read it."""

    def __init__(self) -> None:
        super().__init__()
        self._tree: Tree | None = None
        self._run: EngineRun | None = None
        self._buffer: QBuffer | None = None
        self.shown: Path | None = None

        self.kind, self.environment, self.unit = QComboBox(), QComboBox(), QComboBox()
        for kind in _KINDS:
            self.kind.addItem(text_for(f"gui.reports.kind.{kind}"), kind)
        choices = QHBoxLayout()
        for combo, key, stretch in ((self.kind, "kind", 1), (self.environment, "environment", 1), (self.unit, "unit", 2)):
            label = QLabel(text_for(f"gui.reports.{key}"))
            label.setBuddy(combo)
            combo.setAccessibleName(label.text().replace("&", ""))
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            choices.addWidget(label)
            choices.addWidget(combo, stretch)
        self.generate_button = QPushButton(text_for("gui.reports.generate"))
        choices.addWidget(self.generate_button)

        self.recent = QListWidget()
        self.recent.setAccessibleName(text_for("gui.reports.recent"))
        self.browser = _Browser()
        self.browser.setAccessibleName(text_for("gui.tab.reports"))
        self.document = QPdfDocument(self)
        self.pdf_view = QPdfView()
        self.pdf_view.setAccessibleName(text_for("gui.tab.reports"))
        self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.pdf_view.setDocument(self.document)
        self.viewer = QStackedWidget()
        self.viewer.addWidget(self.browser)
        self.viewer.addWidget(self.pdf_view)

        listing = QWidget()
        listing.setProperty("own_spacing", True)
        left = QVBoxLayout(listing)
        left.setContentsMargins(0, 0, 0, 0)
        recent_label = QLabel(text_for("gui.reports.recent"))
        recent_label.setBuddy(self.recent)
        left.addWidget(recent_label)
        left.addWidget(self.recent, 1)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(listing)
        split.addWidget(self.viewer)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 4)

        self.message = MessageLabel(text_for("gui.reports.none"))
        self.open_outside = QPushButton(text_for("gui.reports.open_outside"))
        self.open_outside.setEnabled(False)
        last = QHBoxLayout()
        last.addWidget(self.message, 1)
        last.addWidget(self.open_outside)
        layout = QVBoxLayout(self)
        layout.addLayout(choices)
        layout.addWidget(split, 1)
        layout.addLayout(last)

        self.environment.currentTextChanged.connect(lambda _name: self._fill_units())
        self.generate_button.clicked.connect(lambda _checked: self.generate())
        self.open_outside.clicked.connect(lambda _checked: self.open_in_default())
        self.recent.currentItemChanged.connect(self._chosen)
        self.show_tree(None)

    @property
    def running(self) -> bool:
        return self._run is not None

    def show_tree(self, tree: Tree | None) -> None:
        """Offer the environments of a freshly loaded tree; the choice is kept where it still exists."""
        self._tree = tree
        kept = self.environment.currentText()
        self.environment.blockSignals(True)
        self.environment.clear()
        self.environment.addItems(list(unit_choices(tree.node)) if tree is not None else [])
        self.environment.setCurrentIndex(max(self.environment.findText(kept), 0))
        self.environment.blockSignals(False)
        self._fill_units()

    def _fill_units(self) -> None:
        kept = self.unit.currentData()
        units = unit_choices(self._tree.node).get(self.environment.currentText(), []) if self._tree else []
        self.unit.clear()
        self.unit.addItem(text_for("gui.reports.all_units"), "")
        for unit in units:
            self.unit.addItem(unit, unit)
        self.unit.setCurrentIndex(max(self.unit.findData(kept), 0))
        self.generate_button.setEnabled(bool(units) and not self.running)
        self._list()

    def _list(self) -> None:
        self.recent.blockSignals(True)
        self.recent.clear()
        if self._tree is not None and self.environment.currentText():
            folder = self._tree.output / self.environment.currentText() / "reports"
            found = [p for p in folder.glob("*") if p.suffix in _LISTED and p.is_file()]
            for path in sorted(found, key=lambda p: p.stat().st_mtime_ns, reverse=True):
                item = QListWidgetItem(path.name)
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.recent.addItem(item)
                if path == self.shown:
                    self.recent.setCurrentItem(item)
        self.recent.blockSignals(False)

    def _chosen(self, item: QListWidgetItem | None, _before: QListWidgetItem | None) -> None:
        if item is not None and self.show_report(Path(item.data(Qt.ItemDataRole.UserRole))):
            self.message.setText(str(self.shown))

    def generate(self) -> None:
        if self._tree is None or self.running:
            return
        argv = ["report-generate", "--root", self._tree.root, "--environment", self.environment.currentText(),
                "--kind", str(self.kind.currentData())]
        if self.unit.currentData():
            argv += ["--unit", str(self.unit.currentData())]
        self.show_report(None)  # an earlier report must not pass for the one asked for
        self.message.setText(text_for("gui.reports.making"))
        self._run = EngineRun([argv], self)
        self._run.done.connect(self._made)
        self.generate_button.setEnabled(False)
        self._run.start()

    def _made(self, results: list[Any] | None) -> None:
        self._run = None
        self.generate_button.setEnabled(True)
        if results is None:
            self.message.setText(text_for("gui.reports.cancelled"))
            return
        result = results[0]
        if not result.ok or not isinstance(result.data, dict):
            self.message.setText(result.error)
            return
        if not self.show_report(Path(result.data["report"])):
            return
        self._list()
        self.message.setText(_why_partial(result.data["notes"]) if result.data["partial"] else str(self.shown))

    def show_report(self, path: Path | None) -> bool:
        """Show the report at ``path``, or nothing; False when it cannot be read."""
        self.document.close()
        if self._buffer is not None:  # the document is done with it
            self._buffer.deleteLater()
            self._buffer = None
        self.browser.clear()
        self.shown = None
        self.open_outside.setEnabled(False)
        if path is None:
            return False
        try:
            data = path.read_bytes()  # read and closed here, so the file can be written again while shown
        except OSError as exc:
            self.message.setText(text_for("gui.reports.unreadable", path=path, why=exc))
            return False
        if path.suffix == ".pdf":
            self._buffer = QBuffer(self)
            self._buffer.setData(QByteArray(data))
            self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            self.document.load(self._buffer)
            self.viewer.setCurrentWidget(self.pdf_view)
        else:
            text = data.decode("utf-8", errors="replace")
            if path.suffix == ".html":
                self.browser.setHtml(_for_qt(text))
            else:
                self.browser.setPlainText(text)
            self.viewer.setCurrentWidget(self.browser)
        self.shown = path
        self.open_outside.setEnabled(True)
        return True

    def open_in_default(self) -> None:
        if self.shown is not None and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.shown))):
            self.message.setText(text_for("gui.reports.open_failed", path=self.shown))

    def stop(self) -> None:
        """End anything still running, for a window that is closing."""
        if self._run is not None:
            self._run.cancel(wait=True)
