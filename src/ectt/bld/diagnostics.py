# implements: DSN-BLD-050
"""Structured build diagnostics: compiler and linker lines in, file/line/column/severity/message out.

A front end can then open the offending location without parsing text itself (TOOL-UIX-090). GCC and
Clang share one line shape (``file:line:col: severity: message``); the GNU linker reports an unresolved
symbol as ``file:line: undefined reference to ...`` (or ``file:(.text+0x..): ...`` without debug
information, which has no line). Source excerpts, carets and context lines are not diagnostics and are
skipped; the raw lines stay available next to this list.

Satisfies: TOOL-UIX-090.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

__all__ = ["BuildDiagnostic", "parse_build_diagnostics"]

#: ``path:line:col: severity: message``; the lazy path lets ``C:\dir\a.c`` keep its drive colon.
_COMPILER = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):(?:(?P<column>\d+):)?\s*"
    r"(?P<severity>fatal error|error|warning|note):\s*(?P<message>.*)$"
)
_LINKER_WORDS = ("undefined reference", "multiple definition", "relocation truncated", "cannot find")
_LINKER_LINE = re.compile(r"^(?P<file>.+?):(?P<line>\d+):\s*(?P<message>(?:" + "|".join(_LINKER_WORDS) + r").*)$")
#: ``file:(.text+0x..): ...`` or, with debug information on MinGW, ``file:line:(.text+0x..): ...``.
_LINKER_SECTION = re.compile(r"^(?P<file>.+?):(?:(?P<line>\d+):)?\(\.[^)]*\):\s*(?P<message>.*)$")
_LD_PREFIX = re.compile(r"^.*?\bld(?:\.exe)?: (?=.*:)")  # the linker's own path before the location
_LD_SUMMARY = re.compile(r"^(?:collect2|ld)(?:\.exe)?: (?:fatal )?error: (?P<message>.*)$")
_SEVERITY = {"fatal error": "error", "error": "error", "warning": "warning", "note": "note"}


@dataclass(frozen=True)
class BuildDiagnostic:
    """One problem: where it is (line and column are 0 when unknown) and what it says."""

    file: str
    line: int
    column: int
    severity: str  # "error" | "warning" | "note"
    message: str


def parse_build_diagnostics(lines: Iterable[str]) -> tuple[BuildDiagnostic, ...]:
    """The diagnostics in compiler and linker output, in the order they appeared."""
    found: list[BuildDiagnostic] = []
    for raw in lines:
        text = raw.rstrip("\r\n")
        if not _LD_SUMMARY.match(text):
            text = _LD_PREFIX.sub("", text)
        if match := _COMPILER.match(text):
            found.append(
                BuildDiagnostic(
                    match["file"], int(match["line"]), int(match["column"] or 0),
                    _SEVERITY[match["severity"]], match["message"].strip(),
                )
            )
        elif match := _LINKER_LINE.match(text):
            found.append(BuildDiagnostic(match["file"], int(match["line"]), 0, "error", match["message"].strip()))
        elif match := _LINKER_SECTION.match(text):
            file = match["file"].rsplit(".o:", 1)[-1]  # "cc1.o:link.c" names the object first
            found.append(BuildDiagnostic(file, int(match["line"] or 0), 0, "error", match["message"].strip()))
        elif match := _LD_SUMMARY.match(text):
            found.append(BuildDiagnostic("", 0, 0, "error", match["message"].strip()))
    return tuple(found)
