# implements: TOOL-PAR-010, DSN-ANA-090
"""Probe the configured compiler's system include directories.

libclang ships without the compiler's builtin headers, so a unit that includes
<stdint.h>, <stdbool.h> or <stddef.h> fails to parse. The directories the
compiler searches are read from its verbose preprocessor output and passed to
libclang as system includes. Nothing is copied from the compiler: only the
directory paths are recorded.

Satisfies: TOOL-PAR-010, DSN-ANA-090.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Sequence

from ectt.ana.errors import SystemIncludeProbeError

__all__ = [
    "ProbeRunner",
    "parse_include_search_list",
    "probe_system_include_dirs",
]

_BEGIN_MARKER = "#include <...> search starts here:"
_END_MARKER = "End of search list."
_IGNORED_PREFIX = "ignoring nonexistent directory"

# A runner takes the argv and returns (exit_code, combined stderr/stdout text).
ProbeRunner = Callable[[Sequence[str]], tuple[int, str]]


def parse_include_search_list(text: str) -> tuple[str, ...]:
    """Return the directories between the <...> search markers, in search order.

    Raises SystemIncludeProbeError when the markers are missing or the list is empty.
    """
    lines = text.splitlines()
    try:
        start = lines.index(_BEGIN_MARKER) + 1
    except ValueError:
        raise SystemIncludeProbeError(
            "Compiler output has no '#include <...> search starts here:' marker",
            reason="system_include_marker_missing",
        ) from None
    dirs: list[str] = []
    for line in lines[start:]:
        if line.strip() == _END_MARKER:
            break
        if line.startswith(_IGNORED_PREFIX) or not line.strip():
            continue
        if not line.startswith(" "):
            raise SystemIncludeProbeError(
                f"Unexpected line in include search list: {line!r}",
                reason="system_include_line_malformed",
            )
        dirs.append(line.strip())
    else:
        raise SystemIncludeProbeError(
            "Compiler output has no 'End of search list.' marker",
            reason="system_include_marker_missing",
        )
    if not dirs:
        raise SystemIncludeProbeError(
            "Compiler reported an empty system include search list",
            reason="system_include_list_empty",
        )
    return tuple(dirs)


def _default_runner(argv: Sequence[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            list(argv),
            input="",
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        raise SystemIncludeProbeError(
            f"Compiler executable not found: {argv[0]!r}",
            reason="system_include_compiler_not_found",
        ) from None
    return proc.returncode, proc.stderr + proc.stdout


def probe_system_include_dirs(
    compiler: str,
    *,
    language_standard: str = "c99",
    runner: ProbeRunner | None = None,
) -> tuple[str, ...]:
    """Ask the compiler for its system include directories.

    The runner is injectable so tests can supply captured compiler output.
    A non-zero exit from the compiler is a named failure, never a guess.
    """
    argv = [
        compiler,
        f"-std={language_standard}",
        "-E",
        "-v",
        "-x",
        "c",
        "-",
        "-o",
        "NUL" if sys.platform == "win32" else "/dev/null",
    ]
    run = runner if runner is not None else _default_runner
    code, text = run(argv)
    if code != 0:
        raise SystemIncludeProbeError(
            f"Compiler probe exited with status {code}",
            reason="system_include_probe_failed",
        )
    return parse_include_search_list(text)

