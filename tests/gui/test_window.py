# implements: TOOL-UIX-030, TOOL-UIX-040
"""The application shell, driven without a display (offscreen Qt)."""

from __future__ import annotations

import os
import sys

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit

from ectt.api.catalogue import Argument, Catalogue, Operation
from ectt.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication(sys.argv[:1])  # type: ignore[return-value]


def _catalogue() -> Catalogue:
    catalogue = Catalogue()
    catalogue.register(
        Operation(
            name="demo",
            summary="Demo operation",
            cli_equivalent="ectt demo",
            arguments=(Argument("--source", required=True), Argument("--verbose", kind="flag")),
        )
    )
    return catalogue


def test_the_window_lists_the_catalogue_and_starts_with_nothing_runnable(app: QApplication) -> None:
    """verifies: TOOL-UIX-030 - a standalone window, no host application."""
    window = MainWindow(_catalogue())
    assert window.operations.count() == 1
    assert not window.run_button.isEnabled()


def test_picking_an_operation_shows_its_form_and_the_command_line(app: QApplication) -> None:
    """verifies: TOOL-UIX-040"""
    window = MainWindow(_catalogue())
    window.operations.setCurrentRow(0)
    assert window.summary.text() == "Demo operation"
    assert not window.run_button.isEnabled()
    fields = window._fields
    assert isinstance(fields["--source"], QLineEdit) and isinstance(fields["--verbose"], QCheckBox)
    fields["--source"].setText("a.c")
    fields["--verbose"].setChecked(True)
    assert window.command.text() == "ectt demo --source a.c --verbose"
    assert window.run_button.isEnabled()


def test_running_an_operation_shows_the_engine_output_and_exit_code(app: QApplication) -> None:
    """verifies: TOOL-UIX-040 - the console shows what a terminal would."""
    window = MainWindow()
    names = [window.operations.item(i).text() for i in range(window.operations.count())]
    assert "environment-check" in names
    window.operations.setCurrentRow(names.index("environment-check"))
    window.run_button.click()
    assert window._process is not None
    assert window._process.waitForFinished(60000)
    for _ in range(50):
        app.processEvents()
        if window._process is None:
            break
    text = window.console.toPlainText()
    assert "$ ectt environment-check" in text and "[exit code" in text
