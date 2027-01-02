"""Stopping a command stops what it started, and the command does not live to see that happen (#580)."""

from __future__ import annotations

import subprocess
import sys
import time

from ectt.gui.commandline import kill_process_tree
from tests.watched import Watched

#: Each one ended before the parent gives the parent longer to notice.
CHILDREN = 12
# Like the engine waiting for a test executable. It tells on the open pipe: making a file would be too slow.
PARENT = f"""
import os, subprocess, sys, threading

def watch():
    child = "import os, time; print(os.getpid(), flush=True); time.sleep(120)"
    subprocess.run([sys.executable, "-c", child])
    os.write(1, b"a child ended")

for _ in range({CHILDREN}):
    threading.Thread(target=watch).start()
"""


def test_a_stopped_command_never_sees_its_child_end() -> None:
    """verifies: TOOL-UIX-210 - a cancelled test is not taken for one that ended by itself."""
    parent = subprocess.Popen([sys.executable, "-c", PARENT], stdout=subprocess.PIPE, text=True)
    assert parent.stdout is not None
    children: list[Watched] = []
    try:
        children = [Watched(int(parent.stdout.readline())) for _ in range(CHILDREN)]
        assert all(child.alive() for child in children)
        kill_process_tree(parent.pid)
        said, _ = parent.communicate(timeout=30)  # the pipe closes once every process holding it has ended
        assert said == ""
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and any(child.alive() for child in children):
            time.sleep(0.05)  # on POSIX an ended orphan can be seen until init collects it
        assert not any(child.alive() for child in children)
    finally:
        parent.kill()
        for child in children:
            child.kill()
