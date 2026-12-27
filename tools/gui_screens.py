"""Pictures of the window for a review: every main view, dark and light, at three sizes.

``python tools/gui_screens.py`` builds the demo project of ``gui_demo.py`` in a new temporary folder, runs its tests
through the window itself, and writes PNG files to ``build/screens`` (ignored by git). ``--project FOLDER`` uses a demo
made earlier, and ``--no-run`` shows its stored results.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

SIZES = ((1024, 640), (1280, 800), (1920, 1080))


def _settle(milliseconds: int = 450) -> None:
    from PySide6.QtTest import QTest

    QTest.qWait(milliseconds)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--project", type=Path)
    parser.add_argument("--output", type=Path, default=Path("build/screens"))
    parser.add_argument("--no-run", action="store_true")
    options = parser.parse_args(argv)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if sys.platform == "win32":  # the offscreen platform looks for fonts nowhere else
        os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "Fonts"))
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from ectt.gui import theme
    from ectt.gui.window import MainWindow

    with tempfile.TemporaryDirectory() as own:
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, own)  # not the user's own layout
        app = QApplication.instance() or QApplication(sys.argv[:1])
        theme.install(app)
        project = options.project
        if project is None:
            from gui_demo import make_demo

            project = Path(own) / "brake-ecu"
            make_demo(project)
        options.output.mkdir(parents=True, exist_ok=True)
        window = MainWindow()
        window.show()

        def grab(name: str) -> None:
            for scheme in ("dark", "light"):
                theme.set_preference(app, scheme)
                for width, height in SIZES:
                    window.resize(width, height)
                    _settle()
                    window.grab().save(str(options.output / f"{name}-{scheme}-{width}x{height}.png"))

        grab("start-empty")
        window.tree.analysis.setText(str(project / "analysis.json"))
        if not window.project.open_project(str(project)):
            print(window.project.status.text(), file=sys.stderr)
            return 1
        window.tree.view.expandToDepth(1)
        if not options.no_run:
            theme.set_preference(app, "dark")
            window.resize(1280, 800)
            window.run_tests()
            taken = False
            while window.tree.running:
                _settle(50)
                if not taken and window.tree.progress is not None and window.tree.progress.done >= 20:
                    window.grab().save(str(options.output / "run-active-dark-1280x800.png"))
                    taken = True
            window.tree.view.expandToDepth(1)
            grab("run")
        window.toasts.clear()
        views: tuple[tuple[str, Callable[[], object]], ...] = (
            ("start", lambda: window._show(window.start_page)),
            ("results", window.show_failures),
            ("coverage", lambda: window._show(window.coverage)),
            ("build", lambda: window._show(window.build)),
            ("project", lambda: window._show(window.project)),
        )
        for name, show in views:
            show()
            grab(name)
        # A real build that fails: the flag breaks the unit, so no project file changes.
        harness = next(project.glob("build/ectt/*/generated/*/crc16/harness.c"), None)
        if harness is not None:
            for name, value in {
                "--root": project, "--unit": "src/crc16.c", "--harness": harness.parent,
                "--test-cases": project / "tests" / "crc16.tests", "--output": Path(own) / "built",
                "--cflags": '["-Dbit=1"]',
            }.items():
                window.build.fields[name].setText(str(value))
            window.start_build()
            while window.build.running:
                _settle(50)
            window.show_first_error()
            grab("build-failed")
        window.close()
    print(options.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
