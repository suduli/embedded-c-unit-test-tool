"""The Project tab: open or create a project, manage its environments, tick a subset.

Needs PySide6 (the optional ``gui`` extra). All rules live in ``ectt.gui.environments``.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import theme
from ectt.gui.environments import CHOICES, EnvironmentForm, ProjectSession
from ectt.gui.feedback import MessageLabel
from ectt.gui.runview import ElidedLabel

__all__ = ["EnvironmentDialog", "ProjectPanel"]


class EnvironmentDialog(QDialog):
    """The guided environment form (TOOL-UIX-070): sources or scope, toolchain, target, coverage, framework."""

    def __init__(self, form: EnvironmentForm, *, editing: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(text_for("gui.env.title"))
        self.name = QLineEdit(form.name)
        self.name.setReadOnly(editing)
        self.sources = QPlainTextEdit(form.sources_text)
        self.sources.setPlaceholderText(text_for("gui.env.sources_hint"))
        self.scope = QLineEdit(form.scope)
        self.combos: dict[str, QComboBox] = {}
        layout = QFormLayout(self)
        layout.addRow(text_for("gui.env.name"), self.name)
        layout.addRow(text_for("gui.env.sources"), self.sources)
        layout.addRow(text_for("gui.env.scope"), self.scope)
        for key in ("toolchain", "target", "coverage", "framework"):
            combo = QComboBox()
            combo.addItems(list(CHOICES[key]))
            combo.setCurrentText(getattr(form, key))
            combo.setAccessibleName(key)
            self.combos[key] = combo
            layout.addRow(text_for(f"gui.env.{key}"), combo)
        self.sanitize = QCheckBox(text_for("gui.env.sanitize"))
        self.sanitize.setChecked(form.sanitize)
        layout.addRow(self.sanitize)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def form(self) -> EnvironmentForm:
        return EnvironmentForm(
            name=self.name.text(), scope=self.scope.text(), sources_text=self.sources.toPlainText(),
            sanitize=self.sanitize.isChecked(),
            **{key: combo.currentText() for key, combo in self.combos.items()},
        )


class ProjectPanel(QWidget):
    #: The open project, its environments or the ticked ones changed.
    changed = Signal()

    def __init__(self, session: ProjectSession | None = None) -> None:
        super().__init__()
        self.session = session if session is not None else ProjectSession()
        self.title = theme.mark(ElidedLabel(), kind="heading")  # it holds a path, which must not widen the window
        self.environments = QListWidget()
        self.environments.setAccessibleName(text_for("gui.env.list"))
        self.status = MessageLabel()
        #: The environment list as the engine last gave it.
        self.entries: list[dict[str, object]] = []
        self.buttons: dict[str, QPushButton] = {}
        on_project, on_environments = QHBoxLayout(), QHBoxLayout()
        for key, handler in (("new_project", self.choose_new), ("open_project", self.choose_open),
                             ("close_project", self.close_project), ("add_env", self.add_dialog),
                             ("edit_env", self.edit_dialog), ("delete_env", self.delete_selected),
                             ("check", self.check_selection)):
            button = QPushButton(text_for(f"gui.project.{key}"))
            button.clicked.connect(handler)
            self.buttons[key] = button
            (on_project if key.endswith("_project") else on_environments).addWidget(button)
        for row in (on_project, on_environments):
            row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addLayout(on_project)
        layout.addWidget(self.environments, 1)
        layout.addLayout(on_environments)
        layout.addWidget(self.status)
        self.environments.itemChanged.connect(self._ticked)
        self.refresh()

    def refresh(self) -> None:
        opened = self.session.is_open
        self.title.setText(
            text_for("gui.project.open", name=self.session.name, root=self.session.root) if opened else text_for("gui.project.none")
        )
        self.title.setToolTip(self.title.text())
        self.environments.blockSignals(True)
        self.environments.clear()
        self.entries = self.session.environments() if opened else []
        for entry in self.entries:
            name = str(entry["name"])
            problem = str(entry["problem"])
            item = QListWidgetItem(name if not problem else text_for("gui.env.unusable", name=name, problem=problem))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in self.session.ticked else Qt.CheckState.Unchecked)
            self.environments.addItem(item)
        self.environments.blockSignals(False)
        for key in ("close_project", "add_env", "edit_env", "delete_env", "check"):
            self.buttons[key].setEnabled(opened)
        self.changed.emit()

    def say(self, text: str) -> None:
        self.status.setText(text)

    def _result(self, result_ok: bool, error: str, done: str) -> bool:
        self.say(done if result_ok else error)
        self.refresh()
        return result_ok

    def create_project(self, root: str, name: str = "", source_roots: list[str] | None = None) -> bool:
        result = self.session.create(root, name, source_roots or [])
        return self._result(result.ok, result.error, text_for("gui.project.created"))

    def open_project(self, root: str) -> bool:
        result = self.session.open(root)
        return self._result(result.ok, result.error, text_for("gui.project.opened"))

    def close_project(self) -> None:
        self.session.close()
        self.say("")
        self.refresh()

    def save_environment(self, form: EnvironmentForm, *, existing: bool) -> bool:
        result = self.session.save(form, existing=existing)
        return self._result(result.ok, result.error, text_for("gui.env.saved", name=form.name))

    def delete_environment(self, name: str) -> bool:
        result = self.session.delete(name)
        return self._result(result.ok, result.error, text_for("gui.env.deleted", name=name))

    def check_selection(self) -> bool:
        result = self.session.check_selection()
        names = ", ".join(sorted(self.session.ticked))
        self.say(text_for("gui.env.selection_ok", names=names) if result.ok else result.error)
        return result.ok

    def selected_name(self) -> str:
        item = self.environments.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)["name"]) if item is not None else ""

    def _ticked(self, item: QListWidgetItem) -> None:
        self.session.tick(str(item.data(Qt.ItemDataRole.UserRole)["name"]), item.checkState() == Qt.CheckState.Checked)
        self.changed.emit()

    def choose_new(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, text_for("gui.project.new_project"))
        if folder:
            self.create_project(folder)

    def choose_open(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, text_for("gui.project.open_project"))
        if folder:
            self.open_project(folder)

    def add_dialog(self) -> None:
        dialog = EnvironmentDialog(EnvironmentForm(), editing=False, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.save_environment(dialog.form(), existing=False)

    def edit_dialog(self) -> None:
        name = self.selected_name()
        current = next((e for e in self.session.environments() if e["name"] == name and e["environment"]), None)
        if current is None:
            self.say(text_for("gui.env.pick_usable"))
            return
        dialog = EnvironmentDialog(EnvironmentForm.from_environment(current["environment"]), editing=True, parent=self)  # type: ignore[arg-type]
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.save_environment(dialog.form(), existing=True)

    def delete_selected(self) -> None:
        name = self.selected_name()
        if name and QMessageBox.question(self, name, text_for("gui.env.confirm_delete", name=name)) == QMessageBox.StandardButton.Yes:
            self.delete_environment(name)
