"""Host compiler detection and version report (WP-TCH-02, TASK-106).

Finds the built-in host compilers on PATH and reads each one's ``--version``
output. Nothing is built. Resolution and execution are injectable.

Satisfies: TOOL-TCH-010.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from ectt.tch.builtin import built_in_host_configs
from ectt.tch.errors import TchError
from ectt.tch.gating import parse_compiler_version

__all__ = [
    "DetectedCompiler",
    "detect_host_compilers",
]

_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class DetectedCompiler:
    """One host compiler: where it is and what version it says it is.

    ``status`` is ``found``, ``missing`` (not on PATH) or ``unreadable`` (it
    did not run, failed, or printed no version number).
    """

    name: str
    executable: str
    status: str
    path: str = ""
    version: str = ""
    banner: str = ""

    def to_dict(self) -> dict[str, str]:
        """Canonical, JSON-safe mapping."""
        return {
            "banner": self.banner,
            "executable": self.executable,
            "name": self.name,
            "path": self.path,
            "status": self.status,
            "version": self.version,
        }


def _run_version(path: str) -> str:
    completed = subprocess.run(
        [path, "--version"], capture_output=True, text=True, errors="replace", timeout=_TIMEOUT_SECONDS, check=True
    )
    return completed.stdout


def detect_host_compilers(
    *,
    executable_resolver: Callable[[str], str | None] | None = None,
    version_runner: Callable[[str], str] | None = None,
) -> tuple[DetectedCompiler, ...]:
    """Detect every built-in host compiler, in the built-in order."""
    resolve = executable_resolver if executable_resolver is not None else shutil.which
    run = version_runner if version_runner is not None else _run_version
    found: list[DetectedCompiler] = []
    for config in built_in_host_configs():
        executable = config.invocation.executable
        path = resolve(executable)
        if path is None:
            found.append(DetectedCompiler(config.name, executable, "missing"))
            continue
        banner = ""
        try:
            output = run(path)
            banner = output.strip().splitlines()[0] if output.strip() else ""
            # The first line carries the version; later lines are licence text.
            major, minor = parse_compiler_version(banner)
        except (OSError, subprocess.SubprocessError, TchError):
            found.append(DetectedCompiler(config.name, executable, "unreadable", path, banner=banner))
            continue
        found.append(DetectedCompiler(config.name, executable, "found", path, f"{major}.{minor}", banner))
    return tuple(found)
