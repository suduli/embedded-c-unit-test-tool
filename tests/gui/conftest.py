"""Window tests never read or write the user's own settings, and they do not wait for animations."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session", autouse=True)
def _application() -> Iterator[object]:
    """One application for every window test: Qt aborts when Python frees it between two of them."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        yield None
        return
    held = QApplication.instance() or QApplication([])
    yield held


@pytest.fixture(autouse=True)
def _own_settings(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path | None:
    monkeypatch.setenv("ECTT_REDUCE_MOTION", "1")  # a test of motion itself patches ``motion.reduced``
    try:
        from PySide6.QtCore import QSettings
    except ImportError:
        return None
    folder = tmp_path_factory.mktemp("settings")
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(folder))
    from ectt.gui import settings

    settings.store().setValue("all_tools", "true")  # most tests are about the panels; the guided page's turn it off
    return folder


@pytest.fixture(autouse=True)
def _free_windows() -> Iterator[None]:
    """A closed window keeps its panels in memory, and a whole test run makes about a hundred of them."""
    yield
    try:
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication, QMainWindow
    except ImportError:
        return
    if QApplication.instance() is None:
        return
    for widget in QApplication.topLevelWidgets():
        if isinstance(widget, QMainWindow) and not widget.isVisible():
            widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def app_instance(_application: object) -> object:
    return _application
