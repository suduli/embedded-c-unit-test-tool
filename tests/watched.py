"""A process a test did not start itself, known only by the pid it reported."""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import weakref
from collections.abc import Callable

if sys.platform == "win32":
    import _winapi


def _exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Watched:
    """Create it while the process is known to be running.

    On Windows the open handle keeps the pid from being given to another process, which a lookup by
    pid alone would then report as this one, and ``kill`` would then end.
    """

    def __init__(self, pid: int, posix_alive: Callable[[int], bool] = _exists) -> None:
        self.pid = pid
        self._posix_alive = posix_alive
        if sys.platform == "win32":
            self._handle = _winapi.OpenProcess(_winapi.SYNCHRONIZE | _winapi.PROCESS_ALL_ACCESS, False, pid)
            weakref.finalize(self, _winapi.CloseHandle, self._handle)

    def alive(self) -> bool:
        if sys.platform == "win32":
            return _winapi.WaitForSingleObject(self._handle, 0) == _winapi.WAIT_TIMEOUT
        return self._posix_alive(self.pid)

    def kill(self) -> None:
        """Stop it if it is still running; for a test's cleanup."""
        if not self.alive():
            return
        if sys.platform == "win32":
            try:
                _winapi.TerminateProcess(self._handle, 1)
            except PermissionError:  # it ended in between
                if self.alive():
                    raise
        else:
            with contextlib.suppress(ProcessLookupError):
                os.kill(self.pid, signal.SIGTERM)
