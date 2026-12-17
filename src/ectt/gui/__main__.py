"""``python -m ectt.gui``: open the desktop application."""

from __future__ import annotations

import sys

from ectt.core.text import message as text_for


def main() -> int:
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(text_for("gui.needs_pyside"), file=sys.stderr)
        return 1
    from ectt.gui import theme
    from ectt.gui.window import MainWindow

    app = QApplication(sys.argv[:1])
    theme.install(app)
    window = MainWindow()
    window.resize(1000, 640)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
