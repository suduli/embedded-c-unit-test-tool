# implements: TOOL-UIX-260
"""Which outcomes of which condition are left to test, for each partly covered decision of a unit.

The figures are ``coverage-run``'s measurement of the unit's newest published coverage document, the same
one the generated report is made from. The window computes no coverage of its own (SDD-002 §9.3).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.coverage import last_document, report_argv
from ectt.gui.enginerun import EngineRun
from ectt.gui.feedback import MessageLabel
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
        self.show_measurement(result.data["measurement"])

    def show_measurement(self, data: dict[str, Any]) -> None:
        """Fill the tree from a ``coverage-run`` measurement."""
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
            self._add_decision(decision)
        for skipped in data["unmeasured"]:
            QTreeWidgetItem(self.tree, [text_for("gui.mcdc.skipped", **{
                key: skipped[key] for key in ("function", "line", "expression", "reason")})])
        if any(c["seen_true"] is None for d in partial for c in d["conditions"]):
            lines.append(text_for("gui.mcdc.unknown"))
        if not data["decisions_known"]:
            lines.append(text_for("gui.mcdc.inventory_unknown"))
        self.summary.setText("\n".join(lines))
        self.tree.expandAll()
        first = self.tree.topLevelItem(0)
        if first is not None:
            self.tree.setCurrentItem(first)
            self.tree.setFocus()

    def _add_decision(self, decision: dict[str, Any]) -> None:
        top = QTreeWidgetItem(self.tree, [text_for(
            "gui.mcdc.decision", function=decision["function"] or "?", line=decision["line"],
            expression=decision["expression"] or "?", covered=decision["covered"],
            total=2 * len(decision["conditions"]),
        )])
        for condition in decision["conditions"]:
            QTreeWidgetItem(top, [
                condition["expression"] or text_for("gui.mcdc.condition", index=condition["index"]),
                *(text_for(f"gui.mcdc.seen.{condition[side]}") for side in ("seen_true", "seen_false")),
            ])
