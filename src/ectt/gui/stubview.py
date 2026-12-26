# implements: TOOL-UIX-180, TOOL-UIX-010
"""The stub view: what one test case says about each external dependency of the environment.

It only shows and sets what the ``.tests`` format holds (behaviour, return values, output values,
expected calls and argument values, and the case's call order); ``test-case-save`` writes it (TOOL-UIX-010). The dependencies of the case's own unit
come from ``test-case-form``, those of the environment's other units from ``scope-preview``.

Satisfies: TOOL-UIX-180.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.caseeditor import CaseEditSession
from ectt.gui.engine import call
from ectt.gui.feedback import MessageLabel

__all__ = ["StubDialog"]

_RETURNING = ("fixed", "sequence")


def _elsewhere(analysis: str, units: Sequence[str]) -> tuple[dict[str, list[str]], str]:
    """``(dependency to the other units that stub it, why some units are missing)``."""
    found: dict[str, list[str]] = {}
    problem = ""
    # shortcut: one engine call per unit, each reading the analysis; a batch operation if that gets slow.
    for unit in units:
        answer = call(["scope-preview", "--analysis", analysis, "--members", json.dumps([unit])])
        if not answer.ok or not answer.data:
            problem = answer.error
            continue
        for external in answer.data["external"]:
            found.setdefault(external["symbol"], []).append(unit)
    return found, problem


def _summary(spec: dict[str, Any] | None) -> str:
    if not spec:
        return ""
    mode = spec["mode"]
    parts = [
        text_for(f"gui.stubs.mode.{mode}") if mode in ("default", *_RETURNING) else mode,
        ", ".join(spec.get("returns", [])),
        *(text_for("gui.stubs.output", name=n, value=v) for n, v in sorted(spec.get("out_parameters", {}).items())),
        text_for("gui.stubs.calls", count=spec["expect_calls"]) if "expect_calls" in spec else "",
        *(
            text_for("gui.stubs.args", name=n, values=", ".join(v or "-" for v in values))
            for n, values in sorted(spec.get("expect_args", {}).items())
        ),
    ]
    return "; ".join(filter(None, parts))


def _lines(text: str) -> list[str]:
    """One value per line, blank lines kept (line n is call n), without the trailing ones."""
    lines = [line.strip() for line in text.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _text_field(name: str) -> QPlainTextEdit:
    field = QPlainTextEdit()
    field.setTabChangesFocus(True)
    field.setAccessibleName(name)
    field.setFixedHeight(4 * field.fontMetrics().lineSpacing() + 10)
    return field


class StubDialog(QDialog):
    """OK holds the settings in the editing session; nothing is written until its Save."""

    def __init__(self, parent: QWidget, session: CaseEditSession, case_id: str, other_units: Sequence[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle(text_for("gui.stubs.title", case=case_id))
        self._session, self._case = session, case_id
        self._own = {entry["name"]: entry for entry in session.dependencies or []}
        self._others, problem = _elsewhere(session.analysis, other_units)
        names = sorted({*self._own, *self._others, *session.stub_names(case_id)})
        self._specs = {name: session.stub_spec(case_id, name) for name in names}
        self._changed: set[str] = set()
        self._current = ""
        self._loaded: tuple[str, str, str, dict[str, str], dict[str, str]] = ("", "", "", {}, {})

        intro = MessageLabel(text_for("gui.stubs.intro"))
        self.table = QTableWidget(len(names), 3)
        self.table.setAccessibleName(text_for("gui.stubs.table"))
        self.table.setHorizontalHeaderLabels([text_for(f"gui.stubs.{c}") for c in ("name", "used_by", "in_case")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for row, name in enumerate(names):
            used = ([session.unit] if name in self._own else []) + self._others.get(name, [])
            for column, text in enumerate((name, ", ".join(used), _summary(self._specs[name]))):
                self.table.setItem(row, column, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()

        self.note = MessageLabel()
        self.note.setAccessibleName(text_for("gui.stubs.note"))
        self.mode = QComboBox()
        self.returns = _text_field(text_for("gui.stubs.returns"))
        self.expect = QLineEdit()
        self.outs: dict[str, QLineEdit] = {}
        self.args: dict[str, QPlainTextEdit] = {}
        self.order = _text_field(text_for("gui.stubs.order"))
        self.order.setPlainText("\n".join(session.call_order(case_id)))
        self.order.setEnabled(bool(self.order.toPlainText()) or any(not e["why_not"] for e in self._own.values()))
        order_label = MessageLabel(self.order.accessibleName())
        order_label.setBuddy(self.order)
        for widget, key in ((self.mode, "mode"), (self.returns, "returns"), (self.expect, "expect")):
            widget.setAccessibleName(text_for(f"gui.stubs.{key}"))
        self._form = QFormLayout()
        self._form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for widget in (self.mode, self.returns, self.expect):
            self._form.addRow(widget.accessibleName(), widget)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.note)
        holder = QWidget()
        holder.setLayout(self._form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        layout.addWidget(scroll, 2)
        layout.addWidget(order_label)
        layout.addWidget(self.order)
        layout.addWidget(buttons)
        self.resize(640, 640)

        self.table.currentCellChanged.connect(lambda *_cells: self._show())
        self.mode.currentIndexChanged.connect(lambda _index: self._enable())
        if names:
            self.table.setCurrentCell(0, 0)
        else:
            self._show()
        notes = [] if names else [text_for("gui.stubs.none")]
        if problem:
            notes.append(text_for("gui.stubs.unlisted", why=problem))
        if notes:
            self.note.setText("\n".join([*notes, self.note.text()]).strip())

    def select(self, name: str) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == name:
                self.table.setCurrentCell(row, 0)

    def _read(self) -> tuple[str, str, str, dict[str, str], dict[str, str]]:
        return (
            str(self.mode.currentData() or ""),
            self.returns.toPlainText(),
            self.expect.text(),
            {name: field.text() for name, field in self.outs.items()},
            {name: field.toPlainText() for name, field in self.args.items()},
        )

    def _keep(self) -> None:
        """Take the form into the dependency it shows, only if it was touched: else it stays as stored."""
        now = self._read()
        if not self._current or now == self._loaded:
            return
        mode, returns, expect, outs, args = now
        stored = self._specs[self._current] or {}
        spec: dict[str, Any] | None = None
        if mode:
            spec = {"mode": mode}
            if mode in _RETURNING:
                values = [line.strip() for line in returns.splitlines() if line.strip()]
            else:  # a callback's name is not edited here
                values = stored.get("returns", []) if mode == stored.get("mode") else []
            if values:
                spec["returns"] = values
            if expect.strip():
                spec["expect_calls"] = expect.strip()
            if given := {name: text.strip() for name, text in outs.items() if text.strip()}:
                spec["out_parameters"] = given
            if checked := {name: values for name, text in args.items() if (values := _lines(text))}:
                spec["expect_args"] = checked
        self._specs[self._current] = spec
        self._changed.add(self._current)
        self._loaded = now
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == self._current:
                self.table.setItem(row, 2, QTableWidgetItem(_summary(spec)))

    def _show(self) -> None:
        self._keep()
        item = self.table.item(self.table.currentRow(), 0)
        name = self._current = item.text() if item is not None else ""
        entry, spec = self._own.get(name), self._specs.get(name) or {}
        stored = spec.get("mode", "")
        programmable = entry is not None and not entry["why_not"]
        modes = [""]
        if programmable:
            assert entry is not None
            modes += ["default", *(_RETURNING if entry["return"] and not entry["return_why_not"] else ())]
        if stored and stored not in modes:
            modes.append(stored)
        self.mode.blockSignals(True)
        self.mode.clear()
        for mode in modes:
            if mode in ("default", *_RETURNING):
                label = text_for(f"gui.stubs.mode.{mode}")
            else:
                label = text_for("gui.stubs.mode.other", mode=mode) if mode else text_for("gui.stubs.mode.unset")
            self.mode.addItem(label, mode)
        self.mode.setCurrentIndex(modes.index(stored))
        self.mode.blockSignals(False)
        self.returns.setPlainText("\n".join(spec.get("returns", [])))
        self.expect.setText(spec.get("expect_calls", ""))
        for field in self.outs.values():
            self._form.removeRow(field)
        given = spec.get("out_parameters", {})
        self.outs = {}
        for out in dict.fromkeys([*(entry["outs"] if programmable and entry else []), *sorted(given)]):
            field = self.outs[out] = QLineEdit(given.get(out, ""))
            field.setAccessibleName(text_for("gui.stubs.out", name=out))
            self._form.addRow(field.accessibleName(), field)
        for argument in self.args.values():
            self._form.removeRow(argument)
        checked = spec.get("expect_args", {})
        self.args = {}
        for param in dict.fromkeys([*(entry["args"] if programmable and entry else []), *sorted(checked)]):
            argument = self.args[param] = _text_field(text_for("gui.stubs.arg", name=param))
            argument.setPlainText("\n".join(checked.get(param, [])))
            self._form.addRow(argument.accessibleName(), argument)

        if not name:
            self.note.setText("")
        elif entry is not None:
            why, no_return = entry["why_not"], entry["return_why_not"]
            if why:
                self.note.setText(text_for("gui.stubs.not_programmable", why=why))
            else:
                self.note.setText(text_for("gui.stubs.no_return", why=no_return) if no_return else "")
        elif name in self._others:
            self.note.setText(text_for("gui.stubs.elsewhere", units=", ".join(self._others[name])))
        else:
            self.note.setText(text_for("gui.stubs.gone"))
        self._enable()
        self._loaded = self._read()

    def _enable(self) -> None:
        entry = self._own.get(self._current)
        mode = str(self.mode.currentData() or "")
        usable = entry is not None and not entry["why_not"] and bool(mode)
        # A stored setting can always be removed, also one the run would refuse.
        self.mode.setEnabled(self.mode.count() > 1)
        self.returns.setEnabled(usable and mode in _RETURNING)
        self.expect.setEnabled(usable)
        for field in self.outs.values():
            field.setEnabled(usable)
        for argument in self.args.values():
            argument.setEnabled(usable)

    def accept(self) -> None:
        self._keep()
        order = [line for line in _lines(self.order.toPlainText()) if line]
        changed = order != self._session.call_order(self._case)
        if changed:
            unknown = [n for n in order if n not in self._own or self._own[n]["why_not"]]
            if unknown:
                self.note.setText(text_for("gui.stubs.order_unknown", names=", ".join(dict.fromkeys(unknown))))
                return
        for name in sorted(self._changed):
            self._session.set_stub(self._case, name, self._specs[name])
        if changed:
            self._session.set_call_order(self._case, order)
        super().accept()
