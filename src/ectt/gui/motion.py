"""Animation helpers that honour a request for less motion (WCAG 2.1 SC 2.3.3).

Rules for the callers: something that arrives eases out, something that leaves eases in; nothing loops except a busy
bar; one region moves at a time; and motion never carries information on its own. With reduced motion every helper
puts the end state in place at once, so a value still updates and only the movement is skipped.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from functools import cache
from typing import Any

from PySide6.QtCore import (
    QByteArray,
    QEasingCurve,
    QObject,
    QPropertyAnimation,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from ectt.gui import settings
from ectt.gui.commandline import ask_system

__all__ = ["animate", "fade", "reduced", "set_reduced"]

_SETTING = "reduce_motion"
_SPI_GETCLIENTAREAANIMATION = 0x1042
_IN, _OUT = QEasingCurve.Type.InCubic, QEasingCurve.Type.OutCubic


def reduced() -> bool:
    """True when the user, the environment or the system asks for less motion."""
    return settings.flag(_SETTING) or os.environ.get("ECTT_REDUCE_MOTION") == "1" or not _system_animates()


def set_reduced(on: bool) -> None:
    settings.store().setValue(_SETTING, "true" if on else "false")


def _system_animates() -> bool:
    """The system's own animation setting; True when it cannot be told."""
    if sys.platform == "win32":
        import ctypes

        shown = ctypes.c_int(1)
        try:
            ctypes.windll.user32.SystemParametersInfoW(_SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(shown), 0)
        except (AttributeError, OSError):
            return True
        return bool(shown.value)
    return _gnome_animates()


@cache
def _gnome_animates() -> bool:
    return ask_system(["gsettings", "get", "org.gnome.desktop.interface", "enable-animations"]) != "false"


def animate(
    target: QObject, prop: bytes, end: Any, ms: int, start: Any = None, *, leaving: bool = False,
    done: Callable[[], None] | None = None,
) -> QPropertyAnimation | None:
    """Move ``prop`` of ``target`` to ``end``; None when it is put there at once. ``done`` runs either way.

    A second call for the same property replaces the first, so a value that changes quickly never lags behind.
    """
    name = "motion:" + prop.decode("ascii")
    running = target.findChild(QPropertyAnimation, name)
    if running is not None:
        running.setObjectName("")  # deleteLater is not immediate: the next call must not find it
        running.stop()
        running.deleteLater()
    if ms <= 0 or reduced():
        target.setProperty(prop.decode("ascii"), end)
        if done is not None:
            done()
        return None
    animation = QPropertyAnimation(target, QByteArray(prop), target)
    animation.setObjectName(name)
    animation.setDuration(ms)
    animation.setEasingCurve(_IN if leaving else _OUT)
    if start is not None:
        animation.setStartValue(start)
    animation.setEndValue(end)
    if done is not None:
        animation.finished.connect(done)
    animation.finished.connect(animation.deleteLater)
    animation.start()
    return animation


def fade(widget: QWidget, show: bool, ms: int, done: Callable[[], None] | None = None) -> QPropertyAnimation | None:
    """Fade a small widget in or out. Never a table or a tree: the effect repaints the whole widget each frame."""
    if show:
        widget.show()

    def finish() -> None:
        # The effect slows every later repaint and blurs text on some screens, so it goes once it is done.
        widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        widget.setVisible(show)
        if done is not None:
            done()

    if ms <= 0 or reduced():
        finish()
        return None
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    first, last = (0.0, 1.0) if show else (1.0, 0.0)
    effect.setOpacity(first)
    animation = animate(effect, b"opacity", last, ms, first, leaving=not show, done=finish)
    if animation is not None:
        animation.setParent(widget)  # ``finish`` deletes the effect, and the animation must outlive its own signal
    return animation
