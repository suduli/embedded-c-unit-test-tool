# implements: TOOL-UIX-260
"""Which outcomes of which condition are left to test, for each partly covered decision of a unit.

The figures are ``coverage-run``'s measurement of the unit's newest published coverage document, the same
one the generated report is made from. The window computes no coverage of its own (SDD-002 §9.3).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.coverage import last_document, report_argv
from ectt.gui.enginerun import EngineRun
from ectt.gui.feedback import MessageLabel
from ectt.gui.justification import JustifyDialog, justify_argv
from ectt.gui.treemodel import Tree

__all__ = ["McdcDetail"]


class McdcDetail(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._run: EngineRun | None = None
        self._note = ""
        self.summary = MessageLabel()
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(text_for("gui.mcdc.tree"))
        self.tree.setHeaderLabels([text_for(f"gui.mcdc.column.{c}") for c in ("what", "true", "false")])
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        self.justify = QPushButton(text_for("gui.justify.open"))
        self.justify.setAutoDefault(False)
        self.justify.setEnabled(False)
        close.addButton(self.justify, QDialogButtonBox.ButtonRole.ActionRole)
        self.justify.clicked.connect(lambda _checked: self.open_justify())
        self.tree.currentItemChanged.connect(lambda item, _before: self.justify.setEnabled(self._target_of(item) is not None))
        self.justify_dialog: JustifyDialog | None = None
        #: What was read: the tree, environment, unit and analysis; None before and without a document.
        self._read_of: tuple[Tree, str, str, str] | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.tree, 1)
        layout.addWidget(close)
        self.finished.connect(lambda _result: self._cancel())
        self.resize(720, 420)

    @property
    def busy(self) -> bool:
        return self._run is not None

    def read(self, tree: Tree, environment: str, unit: str) -> None:
        """Measure the unit's newest coverage in the background and show it."""
        self.setWindowTitle(text_for("gui.mcdc.title", unit=unit))
        self._read_of = None
        document, why = last_document(tree.root, tree.output, environment, unit)
        if document is None:
            self.summary.setText(text_for(f"gui.mcdc.why.{why}"))
            return
        analysis = os.path.abspath(tree.analysis) if tree.analysis else ""
        try:
            older = bool(analysis) and os.stat(analysis).st_mtime_ns < (Path(tree.root) / unit).stat().st_mtime_ns
        except OSError:
            older = False  # the command says what is wrong with the file
        self._note = text_for("gui.mcdc.older_analysis") if older else ""
        self._read_of = (tree, environment, unit, analysis)
        self.summary.setText(text_for("gui.mcdc.reading"))
        self._run = EngineRun([report_argv(tree.root, analysis, unit, document)], self)
        self._run.done.connect(self._done)
        self._run.start()

    def _cancel(self) -> None:
        if self._run is not None:
            self._run.cancel(wait=True)

    def _done(self, results: Any) -> None:
        self._run = None
        if results is None:
            return
        result = results[-1]
        if not result.ok or not isinstance(result.data, dict):
            self.summary.setText(result.error or text_for("gui.coverage.no_answer"))
            return
        self.show_measurement(result.data["measurement"], result.data.get("justifications", []))

    @staticmethod
    def _target_of(item: QTreeWidgetItem | None) -> tuple[int, str, int] | None:
        """``(line, expression, condition)`` of an item that can be justified, else None."""
        return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)

    def open_justify(self) -> None:
        """Record why the selected condition cannot be covered by test (TOOL-UIX-290)."""
        item = self.tree.currentItem()
        target = self._target_of(item)
        if target is None or item is None or self._read_of is None:
            return
        line, expression, index = target
        loaded, environment, unit, analysis = self._read_of
        argv = [
            *justify_argv(loaded.root, environment, unit, line),
            "--condition", str(index), f"--expression={expression}", "--analysis", analysis,
        ]
        what = text_for("gui.justify.condition", unit=unit, line=line, condition=item.text(0), expression=expression)
        dialog = JustifyDialog(argv, what, self)
        dialog.accepted.connect(lambda: self.read(loaded, environment, unit))
        self.justify_dialog = dialog
        dialog.show()

    def show_measurement(self, data: dict[str, Any], justifications: list[dict[str, Any]] | None = None) -> None:
        """Fill the tree from a ``coverage-run`` measurement and the justifications it reports."""
        justified = {
            (j["start_line"], j["expression"], j["condition"])
            for j in justifications or ()
            if j["state"] == "valid" and "condition" in j
        }
        self.tree.clear()
        lines = [self._note] if self._note else []
        partial = [d for d in data["decisions"] if d["covered"] < 2 * len(d["conditions"])]
        if data["status"] != "measured":
            lines.append(text_for("gui.mcdc.unmeasured", reason=data["reason"]))
        else:
            lines.append(text_for(
                "gui.mcdc.summary", covered=data["covered"], total=data["total"], form=data["form"],
                mechanism=data["mechanism"], compiler=data["compiler_version"] or "unknown",
                full=len(data["decisions"]) - len(partial),
            ))
            lines.append(text_for("gui.mcdc.legend"))
        for decision in partial:
            self._add_decision(decision, justified)
        for skipped in data["unmeasured"]:
            QTreeWidgetItem(self.tree, [text_for("gui.mcdc.skipped", **{
                key: skipped[key] for key in ("function", "line", "expression", "reason")})])
        if any(c["seen_true"] is None for d in partial for c in d["conditions"]):
            lines.append(text_for("gui.mcdc.unknown"))
        if not data["decisions_known"]:
            lines.append(text_for("gui.mcdc.inventory_unknown"))
        for state, key in (("invalidated", "gui.justify.stale"), ("unverifiable", "gui.justify.unverifiable")):
            count = sum(j["state"] == state for j in justifications or ())
            if count:
                lines.append(text_for(key, count=count))
        self.summary.setText("\n".join(lines))
        self.tree.expandAll()
        first = self.tree.topLevelItem(0)
        if first is not None:
            self.tree.setCurrentItem(first)
            self.tree.setFocus()

    def _add_decision(self, decision: dict[str, Any], justified: set[tuple[int, str, int]]) -> None:
        top = QTreeWidgetItem(self.tree, [text_for(
            "gui.mcdc.decision", function=decision["function"] or "?", line=decision["line"],
            expression=decision["expression"] or "?", covered=decision["covered"],
            total=2 * len(decision["conditions"]),
        )])
        for condition in decision["conditions"]:
            name = condition["expression"] or text_for("gui.mcdc.condition", index=condition["index"])
            seen = (condition["seen_true"], condition["seen_false"])
            key = (decision["line"], decision["expression"], condition["index"])
            unshown = False in seen and None not in seen
            if unshown and key in justified:
                name = text_for("gui.justify.marked", condition=name)
            item = QTreeWidgetItem(
                top, [name, *(text_for(f"gui.mcdc.seen.{side}") for side in seen)]
            )
            if unshown and key not in justified and decision["expression"] and self._read_of is not None:
                item.setData(0, Qt.ItemDataRole.UserRole, key)
