# implements: TOOL-UIX-030, TOOL-UIX-060, TOOL-UIX-110, TOOL-UIX-130, TOOL-UIX-150, TOOL-UIX-170, TOOL-UIX-220
"""The guided page: open code, choose a function, fill in a test, see the result. One page, one next step.

It is organised by the C keywords of the user's code (``ectt.ana.keywords``). It holds no capability of its own: the
project, the analysis, the cases and the run are the engine commands the other tabs use, through the same panels
(TOOL-UIX-010).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui import settings, theme
from ectt.gui.caseeditor import CaseEditSession, Column
from ectt.gui.coverage import annotation_from
from ectt.gui.engine import EngineResult, call
from ectt.gui.enginerun import EngineRun
from ectt.gui.environments import EnvironmentForm
from ectt.gui.feedback import MessageLabel
from ectt.gui.guide import (
    DONE,
    MOST_FIELDS,
    Field,
    checked,
    fields,
    hint,
    missing,
    path_states,
    path_text,
    suggested,
)
from ectt.gui.projectpanel import ProjectPanel
from ectt.gui.results import RunOutcome
from ectt.gui.resultspanel import show_source
from ectt.gui.scopepanel import ScopePanel
from ectt.gui.sourceview import SourceView
from ectt.gui.treepanel import TreePanel
from ectt.gui.valuetree import ValueTree, list_editor
from ectt.rep.tree import Node
from ectt.tcm.valueshape import MOST_ELEMENTS, element_count

__all__ = ["GuidePage"]

_Buttons = QMessageBox.StandardButton
_DATA = Qt.ItemDataRole.UserRole
_STEPS = ("open", "choose", "fill", "result")
#: How far off a fraction may be when the user does not say.
_TOLERANCE = "0.001"
_FAILED = ("fail", "error", "timeout")
_Key = tuple[str, str, str]  # section, name, path


def _label(text: str = "", **properties: Any) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return theme.mark(label, **properties) if properties else label


class _Notice(QFrame):
    """What happened and what to do about it, with at most one button."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("own_spacing", True)
        theme.mark(self, card="true")
        self.title = _label(kind="heading")
        self.text = MessageLabel()
        self.button = QPushButton(text_for("gui.guide.output"))
        self.button.setMinimumHeight(theme.TARGET)
        self.button.clicked.connect(lambda _checked=False: self._call())
        self._call: Callable[[], object] = lambda: None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[theme.SPACE_3] * 4)
        layout.setSpacing(theme.SPACE_2)
        layout.addWidget(self.title)
        layout.addWidget(self.text)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignLeft)
        self.hide()

    def say(self, title: str, text: str = "", tone: str = "text", button: str = "",
            call: Callable[[], object] = lambda: None) -> None:
        self.title.setText(title)
        theme.mark(self.title, tone=tone)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.button.setText(button)
        self.button.setVisible(bool(button))
        self._call = call
        self.show()


class GuidePage(QWidget):
    #: The user asks to see what the commands printed.
    output_requested = Signal()
    #: The state of the page's own work changed: the window updates its actions.
    changed = Signal()

    def __init__(self, project: ProjectPanel, scope: ScopePanel, tree: TreePanel) -> None:
        super().__init__()
        self._project, self._scope, self._tree = project, scope, tree
        self.functions: list[dict[str, Any]] = []
        self._flags: dict[str, list[str]] = {}
        self._given_flags = ""
        self._analysis = ""
        self.root = ""
        self.entry: dict[str, Any] | None = None
        self.session: CaseEditSession | None = None
        self.case = ""
        self.touched = False
        self.editors: dict[_Key, QWidget] = {}
        self._notes: dict[_Key, tuple[QLabel, str]] = {}  # the line beside a box, and what it says by itself
        self._bad: dict[_Key, str] = {}
        self._engine: EngineRun | None = None
        self._annotating: EngineRun | None = None
        self._then: Callable[[], None] | None = None  # once the tree is there
        self._stage = ""  # what Save and run is doing, "" when nothing
        self._refusal = ""
        self._suggesting = False
        self._read_at = 0  # when the code was read, to see whether it was edited since
        self._states: list[str] = []
        self._ran: RunOutcome | None = None  # the last run, until something is edited

        self.steps = [_label(text_for(f"gui.guide.step.{name}"), kind="step") for name in _STEPS]
        for label in self.steps:
            label.setWordWrap(False)
        self.now = _label(kind="heading")
        self.pages = QStackedWidget()
        self.pages.addWidget(self._welcome())
        self.pages.addWidget(self._workbench())
        top = QHBoxLayout()
        top.setSpacing(theme.SPACE_2)
        for label in self.steps:
            if label is not self.steps[0]:
                top.addWidget(_label("\u203a", tone="muted"))
            top.addWidget(label)
        top.addStretch(1)
        self.folder = QPushButton(text_for("gui.guide.other_folder"))
        self.again = QPushButton(text_for("gui.guide.again"))
        for button, run in ((self.again, self.read_again), (self.folder, self.choose_folder)):
            button.clicked.connect(lambda _checked=False, run=run: run())
            top.addWidget(button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[theme.SPACE_3] * 4)
        layout.setSpacing(theme.SPACE_2)
        layout.addLayout(top)
        layout.addWidget(self.now)
        layout.addWidget(self.pages, 1)
        tree.loaded.connect(lambda _tree: self._tree_loaded())
        tree.refused.connect(self._refused)
        tree.run_finished.connect(self._run_finished)
        tree.progressed.connect(self._progressed)
        self._step()

    # -- the parts of the page --------------------------------------------------

    def _welcome(self) -> QWidget:
        self.open_button = theme.primary(QPushButton(text_for("gui.guide.open")))
        self.open_button.clicked.connect(lambda _checked=False: self.choose_folder())
        self.last_button = QPushButton()
        self.last_button.setMinimumHeight(theme.TARGET)
        self.last_button.clicked.connect(lambda _checked=False: self.open_folder(self._last()))
        last = self._last()
        self.last_button.setText(text_for("gui.guide.open_last", name=Path(last).name))
        self.last_button.setToolTip(last)
        self.last_button.setVisible(bool(last) and Path(last).is_dir())
        self.welcome_notice = _Notice()
        self.busy_bar = theme.mark(QProgressBar(), thin=True)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setAccessibleName(text_for("gui.guide.reading"))
        self.busy_bar.hide()
        card = theme.mark(QFrame(), card="true")
        card.setMaximumWidth(14 * theme.TARGET)
        inside = QVBoxLayout(card)
        inside.setContentsMargins(*[2 * theme.SPACE_4] * 4)
        inside.setSpacing(theme.SPACE_3)
        inside.addWidget(_label(text_for("gui.guide.welcome"), kind="title"))
        for name in ("one", "two", "three"):
            inside.addWidget(_label(text_for(f"gui.guide.welcome.{name}")))
        inside.addWidget(self.open_button)
        inside.addWidget(self.last_button)
        inside.addWidget(self.busy_bar)
        inside.addWidget(_label(text_for("gui.guide.welcome.adds"), tone="muted"))
        inside.addWidget(self.welcome_notice)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card, 4)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        return page

    def _workbench(self) -> QWidget:
        self.words = QListWidget()
        self.words.setAccessibleName(text_for("gui.guide.keywords"))
        self.words.setFlow(QListWidget.Flow.LeftToRight)  # side by side, so that all of them are in sight
        self.words.setWrapping(True)
        self.words.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.words.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.words.currentItemChanged.connect(lambda *_: self._show_functions())
        self.meaning = _label(tone="muted")
        self.search = QLineEdit()
        self.search.setPlaceholderText(text_for("gui.guide.search"))
        self.search.setAccessibleName(text_for("gui.guide.search"))
        self.search.textChanged.connect(lambda _text: self._show_functions())
        self.list = QListWidget()
        self.list.setAccessibleName(text_for("gui.guide.functions"))
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self._picked)
        upper, lower = QWidget(), QWidget()
        for part, widgets in (
            (upper, (_label(text_for("gui.guide.keywords"), kind="heading"), self.words, self.meaning)),
            (lower, (_label(text_for("gui.guide.functions"), kind="heading"), self.search, self.list)),
        ):
            column = QVBoxLayout(part)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(theme.SPACE_1)
            for widget in widgets:
                column.addWidget(widget, 1 if isinstance(widget, QListWidget) else 0)
        left = QSplitter(Qt.Orientation.Vertical)
        left.addWidget(upper)
        left.addWidget(lower)
        left.setSizes([250, 250])
        left.setStretchFactor(0, 0)
        left.setStretchFactor(1, 1)

        self.signature = _label(mono=True)
        self.case_box = QComboBox()
        self.case_box.setAccessibleName(text_for("gui.guide.tests"))
        self.case_box.activated.connect(lambda index: self._show_case(str(self.case_box.itemData(index))))
        self.add_button = QPushButton(text_for("gui.guide.add"))
        self.add_button.clicked.connect(lambda _checked=False: self.add_test())
        self.remove_button = QPushButton(text_for("gui.guide.remove"))
        self.remove_button.clicked.connect(lambda _checked=False: self.remove_test())
        self.case_row = QWidget()
        cases = QHBoxLayout(self.case_row)
        cases.setContentsMargins(0, 0, 0, 0)
        cases.addWidget(self.case_box, 1)
        cases.addWidget(self.add_button)
        cases.addWidget(self.remove_button)
        self.form_area = QScrollArea()
        self.form_area.setWidgetResizable(True)
        self.form_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.notice = _Notice()
        self.why = _label(tone="muted")
        self.run_button = theme.primary(QPushButton(text_for("gui.guide.run")))
        self.run_button.clicked.connect(lambda _checked=False: self.save_and_run())
        self.stop_button = QPushButton(text_for("gui.guide.stop"))
        self.stop_button.setMinimumHeight(theme.TARGET)
        self.stop_button.clicked.connect(lambda _checked=False: self._tree.cancel())
        actions = QHBoxLayout()
        actions.addWidget(self.why, 1)
        actions.addWidget(self.stop_button)
        actions.addWidget(self.run_button)
        middle = QWidget()
        centre = QVBoxLayout(middle)
        centre.setContentsMargins(0, 0, 0, 0)
        centre.setSpacing(theme.SPACE_2)
        centre.addWidget(self.signature)
        centre.addWidget(self.case_row)
        centre.addWidget(self.form_area, 1)
        centre.addWidget(self.notice)
        centre.addStretch(0)
        centre.addLayout(actions)

        self.source = SourceView()
        self.paths_title = _label(text_for("gui.guide.paths"), kind="heading")
        self.paths = QListWidget()
        self.paths.setAccessibleName(text_for("gui.guide.paths"))
        self.paths.setWordWrap(True)
        self.paths.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.paths.currentItemChanged.connect(lambda item, _before: self._mark(int(item.data(_DATA))) if item else None)
        below = QWidget()
        column = QVBoxLayout(below)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(theme.SPACE_1)
        column.addWidget(self.paths_title)
        column.addWidget(self.paths, 1)
        column.addStretch(0)
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self.source)
        right.addWidget(below)
        right.setSizes([300, 200])

        split = QSplitter(Qt.Orientation.Horizontal)
        for part, share in ((left, 1), (middle, 2), (right, 2)):
            split.addWidget(part)
            split.setStretchFactor(split.count() - 1, share)
        split.setSizes([230, 430, 340])
        for view in split.findChildren(QAbstractScrollArea):
            view.setMinimumHeight(theme.TARGET)
        return split

    def _step(self) -> None:
        """Show which of the four steps this is and what to do now."""
        if self._engine is not None or not self.functions:
            now = "open"
        elif self.entry is None or self.session is None or not self.session.rows():
            now = "choose"
        else:
            now = "result" if self._ran is not None else "fill"
        for name, label in zip(_STEPS, self.steps, strict=True):
            theme.mark(label, tone="accent" if name == now else "muted")
            label.setAccessibleName(text_for("gui.guide.step.now", step=label.text()) if name == now else label.text())
        self.step = now
        said = "reading" if self._engine is not None else now
        self.now.setText(text_for(f"gui.guide.now.{said}", name=self.entry["name"] if self.entry else ""))
        busy = self._engine is not None or bool(self._stage)
        self.pages.setCurrentIndex(1 if self.functions else 0)
        self.folder.setVisible(bool(self.functions))
        self.again.setVisible(bool(self.functions))
        for widget in (self.folder, self.again, self.open_button, self.last_button, self.list, self.case_row, self.form_area):
            widget.setEnabled(not busy)
        self.changed.emit()

    # -- step 1: open code ------------------------------------------------------

    @staticmethod
    def _last() -> str:
        return str(settings.store().value("guide/folder", "") or "")

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, text_for("gui.guide.open"), self.root or self._last())
        if folder:
            self.open_folder(folder)

    def read_again(self) -> None:
        """Read the code from disk again and come back to the same function."""
        if self.confirm_leave():
            entry, case = self.entry, self.case
            self._read(self.root, lambda: self._return_to(entry, case))

    def _return_to(self, entry: dict[str, Any] | None, case: str) -> None:
        found = self._find(entry["unit"], entry["name"]) if entry else None
        if found is not None:
            self.open_function(found, case)

    def adopt(self) -> None:
        """Take over the project that the other tabs have open, with the analysis that was chosen there."""
        root = self._project.session.root
        if root and (not self.root or Path(root).resolve() != Path(self.root).resolve()):
            analysis = self._tree.analysis.text().strip()
            if analysis and Path(analysis).is_file() and not self.busy:
                self._flags, self._analysis, self._read_at = {}, analysis, Path(analysis).stat().st_mtime_ns
                self._list(str(Path(root)), None)
            else:
                self.open_folder(root)
        elif self.entry is not None and not self.busy:  # the same file may have been edited there
            self.open_function(self.entry, self.case)

    def open_folder(self, folder: str) -> None:
        if self._engine is None and not self._stage and not self._tree.running and self.confirm_leave():
            self._read(folder)

    def _read(self, folder: str, then: Callable[[], None] | None = None) -> None:
        """Make the folder a project when it is none, analyse its C files, and list their functions."""
        self.welcome_notice.hide()
        self._read_at = time.time_ns()
        root = str(Path(folder).resolve())
        if not shutil.which("gcc"):
            self._cannot_open(text_for("gui.guide.no_gcc"), text_for("gui.guide.no_gcc_text"))
            return
        new = not (Path(root) / "ectt.project").is_file()
        if new and not self._any_c(Path(root)):
            self._cannot_open(text_for("gui.guide.no_c"), text_for("gui.guide.no_c_text", folder=root))
            return
        made = call(["project-create" if new else "project-show", "--root", root])
        if not made.ok or not isinstance(made.data, dict):
            self._cannot_open(text_for("gui.guide.cannot_open"), made.error)
            return
        output = str(Path(root) / (made.data.get("output_root") or "build/ectt") / "analysis")
        command = ["analyze", "--root", root, "--output", output, "--system-headers-from", "gcc"]
        places = (Path(root) / "compile_commands.json", Path(root) / "build" / "compile_commands.json")
        database = next((str(place) for place in places if place.is_file()), "")
        self.entry = self.session = None
        self.functions = []

        def analysed(results: list[EngineResult]) -> None:
            data = results[-1].data
            if not isinstance(data, dict) and database:  # it names files that are not here: look for ourselves
                self._ask([command], lambda again: self._analysed(root, again[-1], then))
            else:
                self._analysed(root, results[-1], then)

        self._ask([[*command, "--compdb", database] if database else command], analysed)

    @staticmethod
    def _any_c(root: Path) -> bool:
        """Whether there is C code. A huge folder is not searched to its end: the analysis then says what it found."""
        until = time.monotonic() + 1
        for _folder, names, files in os.walk(root):
            names[:] = [name for name in names if not name.startswith(".")]
            if any(name.endswith(".c") for name in files) or time.monotonic() > until:
                return True
        return False

    def _ask(self, commands: list[list[str]], then: Callable[[list[EngineResult]], None]) -> None:
        run = self._engine = EngineRun(commands, self)

        def done(results: list[EngineResult] | None) -> None:
            self._engine = None
            self.busy_bar.hide()
            run.deleteLater()
            if results is not None:
                then(results)
            self._step()

        run.done.connect(done)
        self.busy_bar.setRange(0, 0)
        self.busy_bar.show()
        self._step()
        run.start()

    def _cannot_open(self, title: str, text: str) -> None:
        self.functions = []
        self.welcome_notice.say(title, text, "fail")
        self._step()

    def _analysed(self, root: str, result: EngineResult, then: Callable[[], None] | None) -> None:
        data = result.data
        if not isinstance(data, dict) or not data.get("analysed"):
            failed = data.get("failed", []) if isinstance(data, dict) else []
            self._cannot_open(
                text_for("gui.guide.cannot_read"), "\n".join(self._unread(failed)) or result.error
            )
            return
        self._flags, self._analysis = data["flags"], data["analysis"]
        problem = self._environment(root, data["analysed"])
        if problem:
            self._cannot_open(text_for("gui.guide.cannot_open"), problem)
            return
        self._list(root, then)

    def _list(self, root: str, then: Callable[[], None] | None) -> None:
        self._ask([["function-list", "--root", root, "--analysis", self._analysis]],
                  lambda results: self._listed(root, results[-1], then))

    @staticmethod
    def _unread(failed: list[dict[str, str]]) -> list[str]:
        return [f"{item['path']}: {item['message']}" for item in failed[:3]]

    @staticmethod
    def _environment(root: str, units: list[str]) -> str:
        """See that there is a set-up that can run tests here and holds every file; "" or why not."""
        listed = call(["environment-list", "--root", root])
        if not listed.ok or not listed.data:
            return listed.error
        entries = listed.data["environments"]
        usable = [e["environment"] for e in entries
                  if e["environment"] and e["environment"]["target"] == "host" and e["environment"]["toolchain"] == "gcc"]
        if not usable:
            names = {entry["name"] for entry in entries}
            name = next(n for n in ("host", *(f"host-{i}" for i in range(2, len(names) + 3))) if n not in names)
            form = EnvironmentForm(name=name, coverage="branch", sources_text="\n".join(units))
            return call(["environment-create", *form.argv(root)]).error
        held = {unit for entry in usable for unit in entry.get("sources") or []}
        own = next((entry for entry in usable if entry.get("sources")), None)
        if own is not None and (new := [unit for unit in units if unit not in held]):
            form = EnvironmentForm.from_environment(own)
            form.sources_text = "\n".join([*form.sources(), *new])
            return call(["environment-update", *form.argv(root)]).error
        return ""

    def _listed(self, root: str, result: EngineResult, then: Callable[[], None] | None) -> None:
        if not result.ok or not result.data["functions"]:
            self._cannot_open(text_for("gui.guide.cannot_read"), result.error or text_for("gui.guide.no_functions"))
            return
        with_main = {f["unit"] for f in result.data["functions"] if f["name"] == "main"}
        self.functions = [{**f, "main": f["unit"] in with_main} for f in result.data["functions"]]
        self.root = root
        settings.store().setValue("guide/folder", root)
        self._show_words(result.data["keywords"])
        self._show_function(None)
        unread = self._unread(result.data["failed"])
        if unread:
            self.notice.say(text_for("gui.guide.some_unread"), "\n".join(unread), "timeout")
        else:
            self._suggest()
        if self._project.session.root != root:
            self._project.open_project(root)
        else:
            self._project.refresh()
        self._scope.load_analysis(self._analysis)  # the tree and the Scope tab then show the same functions
        self._then = then  # last: opening a project first says that there is no tree

    # -- step 2: choose a function ------------------------------------------------

    def _show_words(self, keywords: list[dict[str, Any]]) -> None:
        self.words.blockSignals(True)
        self.words.clear()
        every = QListWidgetItem(text_for("gui.guide.every", count=len(self.functions)))
        self.words.addItem(every)
        for group in ("paths", "types", "storage", "other"):
            inside = [word for word in keywords if word["group"] == group]
            if not inside:
                continue
            title = QListWidgetItem(text_for(f"gui.guide.group.{group}"))
            title.setSizeHint(QSize(100 * theme.TARGET, self.fontMetrics().height() + theme.SPACE_2))  # a row of its own
            title.setFlags(Qt.ItemFlag.NoItemFlags)
            title.setForeground(QColor(theme.current().muted))
            self.words.addItem(title)
            for word in inside:
                item = QListWidgetItem(f"{word['keyword']} {word['functions']}")
                item.setData(_DATA, word)
                item.setToolTip(word["meaning"])
                self.words.addItem(item)
        self.words.setCurrentItem(every)
        self.words.blockSignals(False)
        self._show_functions()

    def _tree_nodes(self, kind: str) -> dict[tuple[str, str], Node]:
        """Nodes of the first environment that can run here, by ``(unit, name)``."""
        tree = self._tree.tree
        found: dict[tuple[str, str], Node] = {}
        for node in tree.node.walk() if tree is not None else ():
            if node.kind == kind and tree is not None and node.environment in tree.runnable:
                found.setdefault((node.unit, node.test_id if kind == "case" else node.name), node)
        return found

    def _standing(self, entry: dict[str, Any], node: Node | None) -> tuple[str, str]:
        """How a function stands, in words, and the colour for it."""
        if entry["static"] or entry["main"]:
            return text_for("gui.guide.standing.static" if entry["static"] else "gui.guide.standing.main"), "muted"
        counts = node.counts if node is not None else {}
        total = sum(counts.values())
        if failed := sum(counts.get(name, 0) for name in _FAILED):
            return text_for("gui.guide.standing.failed", count=failed, total=total), "fail"
        if not total:
            return text_for("gui.guide.standing.none"), "text"
        if counts.get("pass", 0) == total and node is not None and not node.stale:
            return text_for("gui.guide.standing.passed", total=total), "pass_"
        return text_for("gui.guide.standing.not_run", total=total), "timeout"

    def _show_functions(self) -> None:
        item = self.words.currentItem()
        word = item.data(_DATA) if item is not None else None
        self.meaning.setText(f"{word['keyword']}: {word['meaning']}" if word else text_for("gui.guide.keywords_hint"))
        text = self.search.text().strip().casefold()
        nodes = self._tree_nodes("function")
        self.list.blockSignals(True)
        self.list.clear()
        for entry in self.functions:
            if (word and word["keyword"] not in entry["keywords"]) or text not in entry["name"].casefold():
                continue
            standing, tone = self._standing(entry, nodes.get((entry["unit"], entry["name"])))
            item = QListWidgetItem(f"{entry['name']}  {standing}\n{' '.join(entry['keywords'])}")
            item.setData(_DATA, entry)
            item.setForeground(QColor(getattr(theme.current(), tone)))
            item.setToolTip(f"{entry['signature']}\n{entry['unit']}:{entry['line']}")
            self.list.addItem(item)
            if self.entry is not None and (entry["unit"], entry["name"]) == (self.entry["unit"], self.entry["name"]):
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

    def _find(self, unit: str, name: str) -> dict[str, Any] | None:
        return next((f for f in self.functions if (f["unit"], f["name"]) == (unit, name)), None)

    def _suggest(self) -> None:
        """Say what a good first or next function is."""
        self._suggesting = True
        tested = {key for key, node in self._tree_nodes("function").items() if sum(node.counts.values())}
        entry = suggested(self.functions, tested)
        if entry is None:
            self.notice.say(text_for("gui.guide.all_tested"), text_for("gui.guide.all_tested_text"), "pass")
            return
        self.notice.say(
            text_for("gui.guide.pick"), text_for("gui.guide.pick_text", name=entry["name"]),
            button=text_for("gui.guide.pick_button", name=entry["name"]), call=lambda: self.open_function(entry),
        )

    def _picked(self, item: QListWidgetItem | None, _before: object = None) -> None:
        if item is not None and item.data(_DATA) is not self.entry:
            self.open_function(item.data(_DATA))

    def open_function(self, entry: dict[str, Any], case: str = "") -> None:
        """Show the code of a function and the form of its first test, or why it cannot be tested."""
        if self._stage or self._engine is not None:
            return
        if self.entry is not None and not self.confirm_leave():
            self._show_functions()  # the list goes back to the function that stays open
            return
        self._show_function(entry)
        if entry["static"]:
            first = next((f for name in entry["callers"] if (f := self._find(entry["unit"], name)) and not f["static"]), None)
            self.notice.say(
                text_for("gui.guide.static", name=entry["name"]),
                text_for("gui.guide.static_text" if first else "gui.guide.static_alone", file=Path(entry["unit"]).name),
                button=text_for("gui.guide.pick_button", name=first["name"]) if first else "",
                call=lambda: self.open_function(first) if first else None,
            )
        elif entry["main"]:
            file = Path(entry["unit"]).name
            self.notice.say(text_for("gui.guide.main", file=file), text_for("gui.guide.main_text", file=file))
        else:
            self._open_cases(entry, case)
        self._step()

    def _show_function(self, entry: dict[str, Any] | None) -> None:
        self.entry, self.session, self.case = entry, None, ""
        self._ran, self._states, self._bad, self.touched = None, [], {}, False
        self._refusal, self._suggesting = "", False
        self.notice.hide()
        self.signature.setText(entry["signature"] if entry else "")
        self.signature.setVisible(entry is not None)
        self._show_functions()
        if entry is None:
            self.source.show_message(text_for("gui.guide.code_here"))
        else:
            show_source(self.source, self.root, entry["unit"], entry["line"])
            self._read_paths()
        self._show_paths()
        self._show_case("")

    def _open_cases(self, entry: dict[str, Any], case: str) -> None:
        node = self._tree_nodes("function").get((entry["unit"], entry["name"]))
        file = next((c.file for c in node.children if c.file.endswith(".tests")), "") if node is not None else ""
        session = CaseEditSession.open(self.root, self._analysis, entry["unit"], entry["name"], file)
        if not session.loaded or (not session.can_add and not session.rows()):
            self.notice.say(text_for("gui.guide.cannot_test", name=entry["name"]), session.error, "fail")
            return
        self.session = session
        if not session.rows():
            self._new_test()
        rows = session.rows()
        self._show_case(case if case in rows else rows[0])

    # -- step 3: fill in the test ---------------------------------------------------

    def _new_test(self, copy_of: str = "") -> str:
        assert self.session is not None
        case = self.session.copy(copy_of) if copy_of else self.session.add()
        for column in self.session.columns:
            if column.section == "parameters" and column.counted and not self.session.value(case, column):
                self.session.set_value(case, column, "[1]")  # one element, so that there is a box to fill in
        return case

    def add_test(self) -> None:
        """Another test that starts from the values of this one."""
        if self.session is None or not self.session.can_add or self._stage:
            return
        case = self._new_test(self.case)
        self.session.clear_expected(case)
        self._edited()
        self._show_case(case)

    def remove_test(self) -> None:
        if self.session is None or not self.case or self._stage:
            return
        name = self._case_name(self.case)
        if QMessageBox.question(self, name, text_for("gui.guide.remove_ask", test=name)) != _Buttons.Yes:
            return
        self.session.remove(self.case)
        self._bad = {}
        self._edited()
        if not self.session.rows():
            self._save()
            if self.session.dirty:
                return
            self._new_test()
            self.touched = False
            self._tree.load_async()
        self._show_case(self.session.rows()[0])

    def _case_name(self, case: str) -> str:
        """``Test 2`` for ``clamp.2``; a name somebody gave it stays."""
        number = case.rpartition(".")[2]
        made = self.entry is not None and case == f"{self.entry['name'][:57]}.{number}" and number.isdecimal()
        return text_for("gui.guide.test", name=number) if made else case

    def _show_case(self, case: str) -> None:
        self.case = case
        self._bad = {}
        session = self.session
        self.case_box.blockSignals(True)
        self.case_box.clear()
        nodes = self._tree_nodes("case")
        for row in session.rows() if session is not None else ():
            node = nodes.get((session.unit, row)) if session is not None else None
            outcome = text_for(f"gui.outcome.{node.outcome or 'not_run'}") if node else text_for("gui.guide.new")
            self.case_box.addItem(f"{self._case_name(row)}: {outcome}", row)
        self.case_box.setCurrentIndex(self.case_box.findData(case))
        self.case_box.blockSignals(False)
        for widget in (self.case_row, self.form_area):
            widget.setVisible(bool(case))
        for widget in (self.run_button, self.why):
            widget.setVisible(bool(case))
        self.stop_button.hide()
        self._fill_form()
        self._show_result()
        self._ready()

    def _fill_form(self, focus: _Key | None = None) -> None:
        """Build the form from the session: what the function gets, then what is expected of it."""
        self.editors, self._notes = {}, {}
        form = QWidget()
        form.setProperty("own_spacing", True)
        self._grid = grid = QGridLayout(form)
        grid.setContentsMargins(0, 0, theme.SPACE_2, 0)
        grid.setHorizontalSpacing(theme.SPACE_2)
        grid.setVerticalSpacing(theme.SPACE_2)
        grid.setColumnStretch(2, 1)
        session = self.session
        if session is not None and self.case and self.entry is not None:
            given = [c for c in session.columns if c.section in ("parameters", "globals")]
            expected = [c for c in session.columns if c.section not in ("parameters", "globals")]
            self._heading("give", "" if given else text_for("gui.guide.no_inputs"))
            for column in given:
                self._add_column(column)
            self._add_stubs()
            outputs = {c.name for c in expected if c.section == "expected_out_parameters"}
            self._heading("expect", "" if expected else text_for("gui.guide.no_outputs"))
            if "void" in self.entry["words"].get("", []) and not any(c.section == "return" for c in expected):
                self._note_row(text_for("gui.guide.void"))
            for column in expected:
                self._add_column(column)
            for column in given:
                if column.counted and column.name not in outputs and column.section == "parameters":
                    self._note_row(text_for("gui.guide.const", name=column.name))
        grid.setRowStretch(grid.rowCount(), 1)
        self.form_area.setWidget(form)
        if focus is not None and focus in self.editors:
            self.editors[focus].setFocus()

    def _heading(self, name: str, text: str) -> None:
        row = self._grid.rowCount()
        self._grid.addWidget(_label(text_for(f"gui.guide.{name}"), kind="heading"), row, 0, 1, 3)
        self._note_row(text or text_for(f"gui.guide.{name}_text"))

    def _note_row(self, text: str) -> None:
        self._grid.addWidget(_label(text, tone="muted"), self._grid.rowCount(), 0, 1, 3)

    def _add_row(self, key: _Key, name: str, words: list[str], editor: QWidget | None, note: str) -> None:
        row = self._grid.rowCount()
        title = _label(f"{name}\n{' '.join(words)}" if words else name, mono=True)
        title.setMinimumWidth(2 * theme.TARGET)
        title.setMaximumWidth(4 * theme.TARGET)
        self._grid.addWidget(title, row, 0)
        beside = _label(note, tone="muted")
        if editor is None:
            self._grid.addWidget(beside, row, 1, 1, 2)
            return
        editor.setMinimumHeight(theme.TARGET - theme.SPACE_2)
        editor.setMinimumWidth(3 * theme.TARGET)
        editor.setMaximumWidth(4 * theme.TARGET)
        editor.setAccessibleName(name)
        editor.setAccessibleDescription(note)
        title.setBuddy(editor)
        editor.installEventFilter(self)
        self._grid.addWidget(editor, row, 1)
        self._grid.addWidget(beside, row, 2)
        self.editors[key] = editor
        self._notes[key] = (beside, note)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # Turning the wheel scrolls the form; it must not change a value the pointer happens to be over.
        if event.type() == QEvent.Type.Wheel and isinstance(watched, (QComboBox, QSpinBox)):
            event.ignore()
            return True
        return super().eventFilter(watched, event)

    def _add_column(self, column: Column) -> None:
        session, case = self.session, self.case
        assert session is not None and self.entry is not None
        words = self.entry["words"].get(column.name, [])
        if column.section == "parameters" and column.counted:
            self._add_count(column, words)
            words = []
            if session.shape(case, column) == column.shape:
                return  # it points to nothing, so there is nothing to fill in
        why = session.why_not(case, column)
        structured = (session.shape(case, column) or {}).get("kind") in ("struct", "union", "array")
        if why and not structured and not session.needs_tolerance(case, column):
            self._add_row(("", column.name, ""), column.name or text_for("gui.guide.result"), words, None, why)
            return
        parts = fields(session, case, column)
        if len(parts) > MOST_FIELDS:
            tree = ValueTree()
            tree.setMinimumHeight(5 * theme.TARGET)
            tree.show_value(session, case, column)
            tree.edited.connect(self._tree_edited)
            row = self._grid.rowCount()
            self._grid.addWidget(_label(text_for("gui.guide.many", name=column.name), tone="muted"), row, 0, 1, 3)
            self._grid.addWidget(tree, row + 1, 0, 1, 3)
            return
        for part in parts:
            self._add_field(part, words if part.path == "" or len(parts) == 1 else [])

    def _tree_edited(self, problem: str) -> None:
        if problem:
            self.why.setText(problem)
        else:
            self._edited()

    def _add_count(self, column: Column, words: list[str]) -> None:
        session = self.session
        assert session is not None
        stored = session.value(self.case, column)
        key = ("parameters", column.name, "")
        name = f"*{column.name}"
        if stored not in ("", "NULL") and element_count(stored) is None:  # an expression somebody wrote
            editor = QLineEdit(stored)
            editor.textEdited.connect(lambda text: self._set(Field(column, "", column.name, None), text))
            self._add_row(key, name, words, editor, text_for("gui.guide.hint.other"))
            return
        count = QSpinBox()
        count.setRange(0, MOST_ELEMENTS)
        count.setSpecialValueText("NULL")
        count.setKeyboardTracking(False)
        count.setValue(element_count(stored) or 0)
        count.valueChanged.connect(lambda number: self._count(column, number))
        self._add_row(key, name, words, count, text_for("gui.guide.hint.count", name=column.name))

    def _count(self, column: Column, number: int) -> None:
        if self.session is None:
            return
        self.session.set_value(self.case, column, f"[{number}]" if number else "NULL")
        self._edited()
        QTimer.singleShot(0, lambda: self._fill_form(("parameters", column.name, "")))  # not inside the box's own signal

    def _add_field(self, field: Field, words: list[str]) -> None:
        session, case, column = self.session, self.case, field.column
        assert session is not None
        value = session.value(case, column, field.path)
        why = session.why_not(case, column, field.path)
        fraction = session.needs_tolerance(case, column, field.path)
        key = (column.section, column.name, field.path)
        if why and not fraction:
            self._add_row(key, field.label, words, None, why)
            return
        if (box := list_editor(self, field.shape, value)) is not None:
            box.setItemText(0, text_for("gui.guide.choose"))
            box.activated.connect(lambda index: self._set(field, box.itemText(index) if index else ""))
            editor: QWidget = box
        else:
            line = QLineEdit(value)
            line.setPlaceholderText(text_for(
                "gui.guide.blank.input" if column.section == "parameters" else
                "gui.guide.blank.global" if column.section == "globals" else "gui.guide.blank.expected"
            ))
            line.textEdited.connect(lambda text: self._set(field, text))
            line.returnPressed.connect(self.save_and_run)
            editor = line
        name = text_for("gui.guide.before", name=field.label) if column.section == "globals" else (
            text_for("gui.guide.after", name=field.label) if column.section == "expected_globals" else field.label)
        self._add_row(key, name, words, editor, hint(field.shape))
        if fraction:
            near = QLineEdit(session.tolerance(case, column, field.path) or _TOLERANCE)
            near.textEdited.connect(lambda text: self._near(field, text))
            self._add_row(("tolerances", column.name, field.path), text_for("gui.guide.within"), ["float"], near,
                          text_for("gui.guide.hint.within"))

    def _near(self, field: Field, text: str) -> None:
        session = self.session
        if session is None:
            return
        try:
            good = float(text) >= 0
        except ValueError:
            good = False
        key = ("tolerances", field.column.name, field.path)
        self._judge(key, "" if good else text_for("gui.guide.hint.within"))
        if good and session.value(self.case, field.column, field.path):
            session.set_tolerance(self.case, field.column, text, field.path)
        self._edited()

    def _set(self, field: Field, text: str) -> None:
        session = self.session
        if session is None:
            return
        if session.needs_tolerance(self.case, field.column, field.path):
            near = self.editors.get(("tolerances", field.column.name, field.path))
            typed = near.text() if isinstance(near, QLineEdit) else _TOLERANCE
            session.set_tolerance(self.case, field.column, typed if text.strip() else "", field.path)
        problem = session.set_value(self.case, field.column, text, field.path)
        self._judge((field.column.section, field.column.name, field.path), problem)
        self._edited()

    def _judge(self, key: _Key, problem: str) -> None:
        """Show beside the box why its text cannot be used, or that it can."""
        if problem:
            self._bad[key] = problem
        else:
            self._bad.pop(key, None)
        if key in self._notes:
            label, note = self._notes[key]
            label.setText(problem or note)
            theme.mark(label, tone="fail" if problem else "muted")

    def _add_stubs(self) -> None:
        """One answer for each function that is called here and defined elsewhere."""
        session = self.session
        assert session is not None and self.entry is not None
        outside = [d for d in session.dependencies or [] if d["name"] in self.entry["calls_outside"]]
        if not outside:
            return
        self._heading("outside", "")
        for needed in outside:
            name = needed["name"]
            why = needed["why_not"] or needed["return_why_not"]
            spec = session.stub_spec(self.case, name)
            plain = spec is None or (spec["mode"] == "fixed" and set(spec) <= {"mode", "returns"})
            if why or not needed["return"] or not plain:
                note = why or text_for("gui.guide.stub.void" if not needed["return"] else "gui.guide.stub.other")
                self._add_row(("stubs", name, ""), f"{name}()", ["extern"], None, note)
                continue
            line = QLineEdit(spec["returns"][0] if spec else "")
            line.setPlaceholderText("0")
            line.textEdited.connect(lambda text, name=name: self._set_stub(name, text))
            line.returnPressed.connect(self.save_and_run)
            self._add_row(("stubs", name, ""), f"{name}()", ["extern"], line,
                          text_for("gui.guide.hint.stub", type=needed["return"]))

    def _set_stub(self, name: str, text: str) -> None:
        if self.session is not None:
            self.session.set_stub(self.case, name, {"mode": "fixed", "returns": [text.strip()]} if text.strip() else None)
            self._edited()

    def _edited(self) -> None:
        """Something changed: what the last run said is no longer about what is on screen."""
        self.touched = True
        if self._ran is not None:
            self._ran = None
            self.notice.hide()
            for key in self._notes:
                if key not in self._bad:
                    self._judge(key, "")
        self._refusal = ""
        self._ready()
        self._step()

    def _ready(self) -> None:
        """Turn the main button on, or say in words what is still needed."""
        session = self.session
        if session is None or not self.case:
            return
        case, name = missing(session)
        if self._stage:
            why = ""
        elif self._bad:
            why = next(iter(self._bad.values()))
        elif name:
            why = text_for("gui.guide.needs", test=self._case_name(case), name=name)
        elif not checked(session, self.case):
            why = text_for("gui.guide.nothing_expected")
        else:
            why = ""
        self.run_button.setEnabled(not self._stage and not self._bad and not name)
        self.why.setText(why)

    def confirm_leave(self) -> bool:
        """True when nothing typed would be lost, or the user saved or discarded it."""
        session = self.session
        if session is None or not self.touched or not session.dirty:
            return True
        box = QMessageBox(
            QMessageBox.Icon.Question, text_for("gui.cases.unsaved_title"),
            text_for("gui.cases.unsaved", function=session.function, file=session.file),
            _Buttons.Save | _Buttons.Discard | _Buttons.Cancel, self,
        )
        answer = box.exec()
        if answer == _Buttons.Save:
            return self._save()
        if answer == _Buttons.Discard:
            self.touched = False
            return True
        return False

    # -- step 4: run and see the result -----------------------------------------------

    def _save(self) -> bool:
        session = self.session
        if session is None:
            return False
        if session.dirty and session.comments:
            asked = text_for("gui.cases.lose_comments", count=session.comments, file=session.file)
            answer = QMessageBox.question(self, text_for("gui.cases.save"), asked, _Buttons.Save | _Buttons.Cancel)
            if answer != _Buttons.Save:
                return False
        if error := session.save(discard_comments=bool(session.comments)):
            self.notice.say(text_for("gui.guide.not_saved"), error, "fail")
            return False
        self.touched = False
        return True

    @property
    def busy(self) -> bool:
        return self._engine is not None or bool(self._stage)

    @property
    def can_run(self) -> bool:
        return self.session is not None and bool(self.case) and self.run_button.isEnabled() and not self.busy

    def save_and_run(self) -> None:
        """Save the tests and run every test of the file, so that the paths count all of them."""
        if not self.can_run or self._tree.running or self._tree.loading or not self._save():
            return
        entry, case = self.entry, self.case
        assert entry is not None
        if self._changed(entry["unit"]):
            def then() -> None:
                self._return_to(entry, case)
                self.save_and_run()

            self._read(self.root, then)
            return
        self._stage, self._refusal, self._ran = "loading", "", None
        flags = json.dumps(self._flags[entry["unit"]]) if entry["unit"] in self._flags else ""
        if self._tree.cflags.text().strip() in ("", self._given_flags):  # never over what somebody typed
            self._given_flags = flags
            self._tree.cflags.setText(flags)
        self.notice.say(text_for("gui.guide.running"), text_for("gui.guide.running_text"))
        self.stop_button.show()
        self._ready()
        self._step()
        self._tree.load_async(self._start_run)

    def _changed(self, unit: str) -> bool:
        """Whether the source was edited after it was read."""
        try:
            return (Path(self.root) / unit).stat().st_mtime_ns > self._read_at
        except OSError:
            return False  # the run says what is wrong; reading again and again would not

    def _start_run(self) -> None:
        entry = self.entry
        node = self._tree_nodes("unit").get((entry["unit"], entry["unit"])) if entry is not None else None
        if node is None:
            self._refusal = self._refusal or self._tree.message.text() or text_for("gui.guide.not_in_environment")
        else:
            self._stage = "running"
            self._tree.run_nodes([node.id])
        if not self._tree.running:
            self._stage = ""
            self._show_result()
            self._ready()
            self._step()

    def _refused(self, why: str) -> None:
        if self._stage:
            self._refusal = why

    def _progressed(self, done: int, total: int, now: str) -> None:
        if self._stage:
            self.notice.say(text_for("gui.guide.running"),
                            text_for("gui.guide.progress", done=done, total=total) if total and done else now)

    def _run_finished(self, outcome: RunOutcome) -> None:
        if not self._stage:
            return
        self._stage = ""
        self._ran = outcome
        self._show_case(self.case)
        self._read_paths()
        self._step()

    def _tree_loaded(self) -> None:
        self._show_functions()
        if self._tree.tree is None:
            return
        then, self._then = self._then, None
        if then is not None:
            QTimer.singleShot(0, then)  # the tree tells the other panels first
        elif self._suggesting:
            self._suggest()

    def _show_result(self) -> None:
        """Say how the test on screen ended, at the boxes it is about and in one line."""
        if self._stage or self.session is None:
            return
        outcome = self._ran
        node = self._tree_nodes("case").get((self.session.unit, self.case))
        if outcome is None or outcome.cancelled or node is None or self.case == "" or node.outcome in ("", "not_run"):
            if self._refusal:
                self._ran = None
                self.notice.say(text_for("gui.guide.did_not_run"), self._plain(self._refusal), "fail",
                                text_for("gui.guide.output"), self.output_requested.emit)
            elif outcome is not None and outcome.cancelled:
                self.notice.say(text_for("gui.guide.stopped"), "", "timeout")
            elif outcome is not None:
                self.notice.say(text_for("gui.guide.did_not_run"), self._plain(self._build_errors()), "fail",
                                text_for("gui.guide.output"), self.output_requested.emit)
            return
        failures = {self._target(str(f["assertion"])): f for f in node.failures}
        if node.outcome in ("pass", "fail"):  # after a crash or a timeout nothing was compared
            for key in self._notes:
                self._mark_result(key, failures)
        self._bring_up(failures)
        if node.outcome == "pass":
            self._passed(checked(self.session, self.case))
        elif node.outcome == "fail":
            lines = [text_for("gui.guide.differs", name=name or text_for("gui.guide.result"), expected=f["expected"],
                              actual=f["actual"]) for name, f in failures.items()]
            self.notice.say(text_for("gui.guide.failed"),
                            "\n".join([*lines[:3], text_for("gui.guide.failed_text")]), "fail")
        else:
            self.notice.say(text_for(f"gui.guide.{node.outcome}"), text_for(f"gui.guide.{node.outcome}_text"), "fail",
                            text_for("gui.guide.output"), self.output_requested.emit)

    @staticmethod
    def _target(assertion: str) -> str:
        """The value an assertion is about: "" for the result."""
        for start in ("global.", "param."):
            if assertion.startswith(start):
                return assertion.removeprefix(start)
        return "" if assertion == "result" else assertion

    def _mark_result(self, key: _Key, failures: dict[str, dict[str, Any]]) -> None:
        section, name, path = key
        if self.session is None or section not in ("return", "expected_globals", "expected_out_parameters"):
            return
        label, _note = self._notes[key]
        failure = failures.get(name + path) or (failures.get(name) if path == "[0]" else None)
        if failure is not None:
            label.setText(text_for("gui.guide.got", actual=failure["actual"]))
            theme.mark(label, tone="fail")
        elif self.session.value(self.case, Column(section, name, ""), path):
            label.setText(text_for("gui.guide.as_expected"))
            theme.mark(label, tone="pass")

    def _bring_up(self, failures: dict[str, dict[str, Any]]) -> None:
        """Scroll to the first value that differs, or to the first that was checked."""
        checked_keys = [k for k in self.editors if k[0] in ("return", "expected_globals", "expected_out_parameters")]
        wrong = [k for k in checked_keys if k[1] + k[2] in failures or k[1] in failures]
        if first := next(iter(wrong or checked_keys), None):
            editor = self.editors[first]  # once the new form has its size
            QTimer.singleShot(0, self.form_area, lambda: self._scroll_to(editor))

    def _scroll_to(self, editor: QWidget) -> None:
        if editor in self.editors.values():
            self.form_area.ensureWidgetVisible(editor)

    def _passed(self, checks: int) -> None:
        """A pass, and what is worth doing next."""
        assert self.entry is not None
        title = text_for("gui.guide.passed", count=checks) if checks else text_for("gui.guide.unchecked")
        tone = "pass" if checks else "timeout"
        if not checks:
            self.notice.say(title, text_for("gui.guide.unchecked_text"), tone)
            return
        left = [p for p, state in zip(self.entry["paths"], self._states, strict=False) if state not in (*DONE, "unknown")]
        if left:
            first = left[0]
            self.notice.say(
                title, text_for("gui.guide.next_path", path=path_text(first), line=first["line"],
                                how=self._how(first)),
                tone, text_for("gui.guide.next_path_button"), lambda: self._try_path(first),
            )
            return
        tested = {key for key, node in self._tree_nodes("function").items() if sum(node.counts.values())}
        following = suggested(self.functions, tested)
        text = text_for("gui.guide.paths_done") if self._states and all(s in DONE for s in self._states) else ""
        if following is None:
            self.notice.say(title, text, tone)
        else:
            self.notice.say(title, text, tone, text_for("gui.guide.pick_button", name=following["name"]),
                            lambda: self.open_function(following))

    def _try_path(self, path: dict[str, Any]) -> None:
        self.add_test()
        self._mark(path["line"])
        first = next((editor for (section, _n, _p), editor in self.editors.items() if section == "parameters"), None)
        if first is not None:
            first.setFocus()

    def _build_errors(self) -> str:
        report = self._tree.report
        errors = [d for d in report.diagnostics if d.severity == "error"] if report is not None else []
        said = [f"{d.file}:{d.line}: {d.message}" if d.file else d.message for d in errors[:3]]
        return "\n".join(said) or text_for("gui.guide.see_output")

    @staticmethod
    def _plain(text: str) -> str:
        return "\n".join(text.splitlines()[:4])

    # -- the code and its paths ---------------------------------------------------------

    def _mark(self, line: int) -> None:
        if self.entry is not None:
            show_source(self.source, self.root, self.entry["unit"], line)

    @staticmethod
    def _how(path: dict[str, Any]) -> str:
        name = {"?:": "if", "while": "for"}.get(path["keyword"], path["keyword"])
        if name == "if" and ("&&" in path["text"] or "||" in path["text"]):
            name = "parts"
        return text_for(f"gui.guide.how.{name}", text=path["text"])

    def _read_paths(self) -> None:
        """Ask the engine which lines have run."""
        entry, tree = self.entry, self._tree.tree
        node = self._tree_nodes("unit").get((entry["unit"], entry["unit"])) if entry is not None else None
        if entry is None or tree is None or node is None or not entry["paths"]:
            return
        if self._annotating is not None:
            self._annotating.cancel()
        run = self._annotating = EngineRun(
            [["coverage-annotate", "--root", tree.root, "--environment", node.environment, "--unit", entry["unit"]]], self
        )

        def done(results: list[EngineResult] | None) -> None:
            if run is self._annotating:
                self._annotating = None
            run.deleteLater()
            if results is None or entry is not self.entry:
                return
            data = results[-1].data
            measured = annotation_from(data) if results[-1].ok and isinstance(data, dict) else None
            self._states = path_states(
                entry["paths"], entry["end_line"], measured.rows if measured else (), measured.one_way if measured else ()
            )
            self._show_paths()
            if self._ran is not None:
                self._show_result()

        run.done.connect(done)
        run.start()

    def _show_paths(self) -> None:
        paths = self.entry["paths"] if self.entry is not None else []
        states = self._states or ["unknown"] * len(paths)
        self.paths.blockSignals(True)
        self.paths.clear()
        for path, state in zip(paths, states, strict=True):
            said = text_for(f"gui.guide.path.{state}")
            how = "" if state in DONE else f"\n{self._how(path)}"
            item = QListWidgetItem(f"{path['line']}: {path_text(path)}  {said}{how}")
            item.setData(_DATA, path["line"])
            tone = {"done": "pass_", "shared": "pass_", "partly": "timeout", "waiting": "timeout"}.get(state, "text")
            item.setForeground(QColor(getattr(theme.current(), tone)))
            self.paths.addItem(item)
        self.paths.blockSignals(False)
        done = sum(state in DONE for state in states)
        known = bool(self._states) and "unknown" not in states
        self.paths_title.setText(text_for("gui.guide.paths_count", done=done, total=len(paths)) if known and paths
                                 else text_for("gui.guide.paths" if paths or self.entry is None else "gui.guide.no_paths"))
        self.paths.setVisible(bool(paths))

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "_states"):  # a list keeps its colours itself
            self._show_functions()
            self._show_paths()

    def sizeHint(self) -> QSize:
        return QSize(1000, 600)

    def stop(self) -> None:
        """End what this page started, when the window closes."""
        for run in (self._engine, self._annotating):
            if run is not None:
                run.cancel(wait=True)
