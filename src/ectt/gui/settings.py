"""The user's own preferences for the window: theme, reduced motion, layout.

They belong to the person, not to the project, so they live in the user's settings file and never in the
project folder (TOOL-UIX-320). Always an INI file, on every platform, so a test can point it elsewhere.
"""

from __future__ import annotations

from typing import Any

__all__ = ["flag", "store"]


def store() -> Any:
    """The settings of this user. Cheap to make: Qt shares one file behind every instance."""
    from PySide6.QtCore import QSettings

    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "ectt", "gui")


def flag(name: str) -> bool:
    """A yes/no preference. An INI file gives text back, and anything unreadable means no."""
    return str(store().value(name, "false")).lower() == "true"
