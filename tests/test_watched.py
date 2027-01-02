from __future__ import annotations

import subprocess
import sys

from tests.watched import Watched


def test_a_dead_process_stays_dead_and_cleanup_leaves_it_alone() -> None:
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    watched = Watched(child.pid)
    try:
        assert watched.alive()
    finally:
        watched.kill()
    child.wait(30)
    assert not watched.alive()
    watched.kill()  # the pid may belong to nobody, or to another process by now
