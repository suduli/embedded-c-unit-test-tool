# implements: TOOL-UIX-290
"""Ask who justifies an uncovered construct and why, and record it with ``justification-add``.

The window writes nothing itself: the engine checks that the construct is uncovered and writes the record.
Its refusal is shown here and the dialog stays open, so what was typed is not lost.
"""

from __future__ import annotations

import datetime

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.engine import call
from ectt.gui.feedback import MessageLabel

__all__ = ["JustifyDialog", "justify_argv"]


def justify_argv(root: str, environment: str, unit: str, line: int) -> list[str]:
    """``justification-add`` for one construct of ``unit``, without who and why."""
    return [
        "justification-add", "--root", root, "--environment", environment, "--unit", unit, "--line", str(line),
    ]


class JustifyDialog(QDialog):
    """``argv`` names the construct; the dialog adds author, date and rationale and runs it."""

    def __init__(self, argv: list[str], what: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(text_for("gui.justify.title"))
        self.setModal(True)
        self._argv = argv
        self.what = MessageLabel(what)
        self.author = QLineEdit()
        self.date = QLineEdit(datetime.date.today().isoformat())
        self.rationale = QPlainTextEdit()
        self.rationale.setTabChangesFocus(True)
        form = QFormLayout()
        for key, field in (("author", self.author), ("date", self.date), ("rationale", self.rationale)):
            field.setAccessibleName(text_for(f"gui.justify.{key}"))
            form.addRow(text_for(f"gui.justify.{key}"), field)
        self.message = MessageLabel()
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.what)
        layout.addLayout(form)
        layout.addWidget(self.message)
        layout.addWidget(self.buttons)
        self.author.textChanged.connect(self._allow)
        self.rationale.textChanged.connect(self._allow)
        self._allow()
        self.resize(520, 320)

    def _allow(self) -> None:
        complete = bool(self.author.text().strip() and self.rationale.toPlainText().strip())
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(complete)

    def accept(self) -> None:
        # ``--name=value``: a rationale may begin with a dash. One line, so the Console tab's command can be pasted.
        rationale = " ".join(line.strip() for line in self.rationale.toPlainText().splitlines() if line.strip())
        result = call([
            *self._argv,
            f"--author={self.author.text().strip()}",
            f"--date={self.date.text().strip()}",
            f"--rationale={rationale}",
        ])
        if not result.ok:
            self.message.setText(result.error)
            return
        super().accept()
