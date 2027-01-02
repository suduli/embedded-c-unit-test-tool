"""The Scope tab: tick units of an analysis, read the dependency preview, save the scope.

Needs PySide6 (the optional ``gui`` extra). All rules live in ``ectt.gui.scopes``.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.environments import ProjectSession
from ectt.gui.feedback import MessageLabel
from ectt.gui.resultspanel import show_source
from ectt.gui.scopes import ScopeSession, render_preview
from ectt.gui.sourceview import SourceView

__all__ = ["ScopePanel"]


class ScopePanel(QWidget):
    #: Emitted with the path of each analysis that was loaded.
    analysis_loaded = Signal(str)

    def __init__(self, project: ProjectSession) -> None:
        super().__init__()
        self.project = project
        self.session = ScopeSession()
        self.units = QListWidget()
        self.units.setAccessibleName(text_for("gui.scope.units"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAccessibleName(text_for("gui.scope.preview"))
        self.name = QLineEdit()
        self.name.setPlaceholderText(text_for("gui.scope.name"))
        self.name.setAccessibleName(text_for("gui.scope.name"))
        self.save_button = QPushButton(text_for("gui.scope.save"))
        self.save_button.clicked.connect(self.save)
        choose = QPushButton(text_for("gui.scope.choose"))
        choose.setObjectName("scope-choose")
        choose.clicked.connect(self.choose_analysis)
        self.status = MessageLabel()
        top = QHBoxLayout()
        top.addWidget(choose)
        top.addWidget(self.name, 1)
        top.addWidget(self.save_button)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.units)
        split.addWidget(self.preview)
        split.setStretchFactor(1, 1)
        # Shown only when the analysis has files that did not parse (TOOL-PAR-130).
        self.functions = QListWidget()
        self.functions.setAccessibleName(text_for("gui.scope.navigation"))
        self.functions.currentRowChanged.connect(self._open_function)
        self.source = SourceView()
        self.navigation = QWidget()
        found = QSplitter(Qt.Orientation.Horizontal)
        found.addWidget(self.functions)
        found.addWidget(self.source)
        found.setStretchFactor(1, 1)
        below = QVBoxLayout(self.navigation)
        below.setContentsMargins(0, 0, 0, 0)
        heading = QLabel(text_for("gui.scope.navigation"))
        heading.setWordWrap(True)
        below.addWidget(heading)
        below.addWidget(found, 1)
        self._found: list[tuple[str, str, int]] = []
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        layout.addWidget(self.navigation, 1)
        layout.addWidget(self.status)
        self.units.itemChanged.connect(self._ticked)
        self.name.textChanged.connect(self.update_save)
        self.refresh()

    def refresh(self) -> None:
        self.units.blockSignals(True)
        self.units.clear()
        for unit in self.session.available:
            item = QListWidgetItem(unit)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if unit in self.session.ticked else Qt.CheckState.Unchecked)
            self.units.addItem(item)
        self.units.blockSignals(False)
        self._show_preview()
        self.show_navigation()
        self.update_save()

    def show_navigation(self) -> None:
        self._found = self.session.navigation(self.project.root)
        self.functions.clear()
        self.source.clear()
        self.functions.addItems([f"{name} — {file}:{line}" for file, name, line in self._found])
        self.navigation.setVisible(bool(self._found))

    def _open_function(self, row: int) -> None:
        if 0 <= row < len(self._found):
            file, _name, line = self._found[row]
            if problem := show_source(self.source, self.project.root, file, line):
                self.status.setText(problem)

    def update_save(self) -> None:
        """Save needs an open project, two or more ticked units and a name; call when any of them may have changed."""
        self.save_button.setEnabled(
            self.project.is_open and len(self.session.ticked) >= 2 and bool(self.name.text().strip())
        )

    def _show_preview(self) -> None:
        if not self.session.analysis:
            self.preview.setPlainText(text_for("gui.scope.no_analysis"))
            return
        result = self.session.preview()
        self.preview.setPlainText(render_preview(result.data) if result.ok else result.error)

    def load_analysis(self, path: str) -> bool:
        result = self.session.load(path)
        if result.ok:
            text = text_for("gui.scope.loaded", count=len(self.session.available))
            if self.session.failed:
                text += " " + text_for("gui.scope.failed", units=", ".join(self.session.failed))
        else:
            text = result.error
        self.status.setText(text)
        self.refresh()
        if result.ok:
            self.analysis_loaded.emit(path)
        return result.ok

    def forget(self) -> None:
        """Drop the analysis: it belongs to a project that is no longer open."""
        self.session = ScopeSession()
        self.status.setText("")
        self.refresh()

    def save(self) -> bool:
        result = self.session.save(self.project.root, self.name.text())
        self.status.setText(text_for("gui.scope.saved", name=self.name.text().strip()) if result.ok else result.error)
        return result.ok

    def choose_analysis(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, text_for("gui.scope.choose"), "", "Analysis (*.json)")
        if path:
            self.load_analysis(path)

    def _ticked(self, item: QListWidgetItem) -> None:
        self.session.tick(item.text(), item.checkState() == Qt.CheckState.Checked)
        self._show_preview()
        self.update_save()
