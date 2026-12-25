# implements: TOOL-UIX-200
"""The C source tab: test code written by hand, with line numbers and colours, opened and saved.

A unit under test is shown read only: the tool does not write the source it tests (TOOL-NFR-070).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ectt.core.text import message as text_for
from ectt.gui.csource import SourceFile, encode, read_source, write_source
from ectt.gui.feedback import MessageLabel
from ectt.gui.sourceview import SourceView

__all__ = ["CEditorPanel"]

_Buttons = QMessageBox.StandardButton


class _CodeEdit(SourceView):
    """The read-only view made writable; colours follow the text a moment after typing stops."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(False)
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(200)
        self._again.timeout.connect(lambda: self.recolour(self.text()))
        self.textChanged.connect(self._again.start)

    def load(self, text: str, path: str, line: int) -> None:
        self.clear()  # the view keeps text it was already shown; an edited one has to be replaced
        self.show_source(text, path, line)

    def text(self) -> str:
        # Not toPlainText(): that turns a no-break space into a space.
        return self.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:  # Tab types a tab here, so this is the way out by keyboard
            QWidget.focusNextPrevChild(self, True)  # the view's own version refuses
            return
        if event.matches(QKeySequence.StandardKey.InsertLineSeparator):  # Shift+Enter: a real line
            if not self.isReadOnly():
                self.textCursor().insertBlock()
            return
        super().keyPressEvent(event)


class CEditorPanel(QWidget):
    #: Emitted with the path after a file is written.
    saved = Signal(str)

    def __init__(self, root: Callable[[], str], units: Callable[[], Iterable[str]]) -> None:
        super().__init__()
        self._root, self._units = root, units
        self._path: Path | None = None  # None: a new file, not written yet
        self._file = SourceFile("", "utf-8", "\n", b"")
        self._locked = False

        self.heading = QLabel()
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setWordWrap(True)
        self.heading.setAccessibleName(text_for("gui.csource.heading"))
        self.message = MessageLabel()
        self.editor = _CodeEdit()
        self.editor.setAccessibleName(text_for("gui.csource.editor"))
        self.editor.setAccessibleDescription(text_for("gui.csource.escape"))
        self.editor.setToolTip(text_for("gui.csource.escape"))

        def button(name: str, clicked: Callable[[], object]) -> QPushButton:
            push = QPushButton(text_for(f"gui.csource.{name}"))
            push.clicked.connect(lambda _checked: clicked())
            return push

        self.new_button = button("new", self.new)
        self.open_button = button("open", self.choose_open)
        self.save_button = button("save", self.save)
        self.save_as_button = button("save_as", self.save_as)
        actions = QHBoxLayout()
        actions.addWidget(self.new_button)
        actions.addWidget(self.open_button)
        actions.addStretch(1)
        actions.addWidget(self.save_as_button)
        actions.addWidget(self.save_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addWidget(self.message)
        layout.addWidget(self.editor, 1)
        layout.addLayout(actions)

        shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Save), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.save)
        self.editor.modificationChanged.connect(lambda _changed: self._refresh())
        self._show(None, self._file, 0)

    @property
    def dirty(self) -> bool:
        return self.editor.document().isModified()

    def _is_unit(self, path: Path) -> bool:
        root = Path(self._root())
        for unit in self._units():
            try:
                if path.samefile(root / unit):
                    return True
            except OSError:  # one of the two is not there; the other units still count
                continue
        return False

    def _show(self, path: Path | None, file: SourceFile, line: int) -> None:
        self._path, self._file = path, file
        self.editor.load(file.text, str(path or ""), line)
        why = ""
        if path is not None and self._is_unit(path):
            why = "unit"
        elif file.mixed:
            why = "mixed"
        elif self.editor.text() != file.text:  # the widget would rewrite a character it holds differently
            why = "characters"
        self._locked = bool(why)
        self.editor.setReadOnly(self._locked)
        self.editor.document().setModified(False)
        note = why or ("harness" if path is not None and path.name == "harness.c" else "")
        self.message.setText(text_for(f"gui.csource.note.{note}") if note else "")
        self._refresh()

    def _refresh(self) -> None:
        name = str(self._path) if self._path is not None else text_for("gui.csource.untitled")
        self.heading.setText(text_for("gui.csource.modified", name=name) if self.dirty else name)
        self.save_button.setEnabled(self.dirty and not self._locked)
        self.save_as_button.setEnabled(not self._locked)

    # -- opening -------------------------------------------------------------

    def open_path(self, path: Path, line: int = 0) -> bool:
        """Show ``path`` at ``line``; False when it cannot be read or the unsaved text is kept."""
        if self.dirty and self._path is not None and path == self._path:
            block = self.editor.document().findBlockByNumber(line - 1)
            if block.isValid():
                self.editor.setTextCursor(QTextCursor(block))
            return True
        file, why = read_source(path)
        if file is None:
            known = why in ("missing", "large", "binary")
            reason = text_for(f"gui.csource.why.{why}") if known else why
            self.message.setText(text_for("gui.csource.not_opened", path=str(path), why=reason))
            return False
        if not self.confirm_leave():
            return False
        file = read_source(path)[0] or file  # the save just asked for may have written it
        self._show(path, file, line)
        return True

    def choose_open(self) -> None:
        chosen, _filter = QFileDialog.getOpenFileName(
            self, text_for("gui.csource.open"), self._root(), text_for("gui.csource.filter")
        )
        if chosen:
            self.open_path(Path(chosen))

    def new(self) -> None:
        if self.confirm_leave():
            self._show(None, SourceFile("", "utf-8", "\n", b""), 0)

    # -- saving --------------------------------------------------------------

    def _ask(self, key: str, path: Path) -> bool:
        answer = QMessageBox.question(
            self, text_for("gui.csource.save"), text_for(key, path=str(path)),
            _Buttons.Save | _Buttons.Cancel, _Buttons.Cancel,
        )
        return answer == _Buttons.Save

    def save(self) -> bool:
        """True when the text is on disk."""
        if self._locked:
            return False
        if self._path is None:
            return self.save_as()
        if not self.dirty:
            return True
        try:
            on_disk: bytes | None = self._path.read_bytes()
        except FileNotFoundError:
            on_disk = None
        except OSError as exc:
            return self._failed(self._path, exc)
        if on_disk is not None and on_disk != self._file.data and not self._ask("gui.csource.changed", self._path):
            return False
        return self._write(self._path, self._file)

    def save_as(self) -> bool:
        if self._locked:
            return False
        chosen, _filter = QFileDialog.getSaveFileName(
            self, text_for("gui.csource.save_as"), str(self._path or self._root()), text_for("gui.csource.filter"),
            options=QFileDialog.Option.DontConfirmOverwrite,  # asked below, once, whatever the dialog
        )
        if not chosen:
            return False
        path = Path(chosen)
        if self._is_unit(path):
            return self._refuse_unit(path)
        if self._path is not None and path.exists() and self._path.exists() and path.samefile(self._path):
            return self.save()  # its own file: the other-writer check applies
        form = self._file
        if path.exists():
            if not self._ask("gui.csource.replace", path):
                return False
            there, _why = read_source(path)
            form = there or form  # the replaced file keeps its own encoding and line ending
        return self._write(path, form)

    def _refuse_unit(self, path: Path) -> bool:
        self.message.setText(text_for("gui.csource.not_over_unit", path=str(path)))
        return False

    def _write(self, path: Path, form: SourceFile) -> bool:
        if self._is_unit(path):  # the tree may have loaded since the file was opened
            return self._refuse_unit(path)
        text = self.editor.text()
        try:
            data = encode(text, form.encoding, form.eol)
            write_source(path, data)
        except (OSError, UnicodeError) as exc:
            return self._failed(path, exc)
        self._path, self._file = path, SourceFile(text, form.encoding, form.eol, data)
        self.editor.path = str(path)
        self.editor.document().setModified(False)
        self.message.setText(text_for("gui.csource.saved", path=str(path)))
        self._refresh()
        self.saved.emit(str(path))
        return True

    def _failed(self, path: Path, exc: Exception) -> bool:
        self.message.setText(text_for("gui.csource.not_saved", path=str(path), why=str(exc)))
        return False

    def confirm_leave(self) -> bool:
        """True when nothing is unsaved, or the user saved or discarded it."""
        if not self.dirty:
            return True
        name = self._path.name if self._path is not None else text_for("gui.csource.untitled")
        answer = QMessageBox.question(
            self,
            text_for("gui.csource.unsaved_title"),
            text_for("gui.csource.unsaved", name=name),
            _Buttons.Save | _Buttons.Discard | _Buttons.Cancel,
            _Buttons.Cancel,
        )
        if answer == _Buttons.Save:
            return self.save()
        if answer != _Buttons.Discard:
            return False
        self._show(None, SourceFile("", "utf-8", "\n", b""), 0)
        return True
