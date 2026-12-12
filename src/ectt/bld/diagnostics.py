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

__all__ = ["BuildDiagnostic", "parse_build_diagnostics", "with_failure_diagnostic"]

#: A longer line is cut: the location is at its start, and no regex then sees a huge input.
_MAX_LINE = 4000
#: The source lines and carets the compiler echoes under a diagnostic.
_EXCERPT = re.compile(r"^\s*\d*\s*\|")
_CONTEXT = re.compile(r"^(?:In file included from|\s+from )|: In \w+|: At top level|: in function |: Assembler messages")
_SEVERITY_WORDS = r"(?P<severity>fatal error|internal compiler error|[Ee]rror|[Ww]arning|note)"
#: ``path:line:col: severity: message``; the lazy path lets ``C:\dir\a.c`` keep its drive colon.
_COMPILER = re.compile(r"^(?P<file>.+?):(?P<line>\d+):(?:(?P<column>\d+):)?\s*" + _SEVERITY_WORDS + r":\s*(?P<message>.*)$")
#: A tool that names no source line: ``gcc: error: ...``, ``<command-line>: fatal error: ...``.
_TOOL = re.compile(
    r"^(?:.*[\\/])?(?:<command-line>|(?:[\w+.-]*-)?(?:gcc|cc1|cc1plus|clang|as|ld|collect2)(?:\.exe)?): "
    + _SEVERITY_WORDS + r":\s*(?P<message>.*)$"
)
#: The linker's own complaints, which carry neither a line nor the word "error".
_LINKER_TOOL = re.compile(
    r"^(?:.*[\\/ ])?(?:[\w+.-]*-)?ld(?:\.exe)?:\s*"  # GNU ld sometimes prints no space here
    r"(?P<message>.*(?:cannot find|cannot open|unrecognized option|file format not recognized|syntax error).*)$"
)
_LINKER_WORDS = ("undefined reference", "multiple definition", "relocation truncated")
_LINKER_LINE = re.compile(r"^(?P<file>.+?):(?P<line>\d+):\s*(?P<message>(?:" + "|".join(_LINKER_WORDS) + r").*)$")
#: ``file:(.text+0x..): ...`` or, with debug information on MinGW, ``file:line:(.text+0x..): ...``.
_LINKER_SECTION = re.compile(r"^(?P<file>.+?):(?:(?P<line>\d+):)?\(\.[^)]*\):\s*(?P<message>.*)$")
_LD_PREFIX = re.compile(r"^.*?\bld(?:\.exe)?: (?=.)")  # the linker's own path before the location
_OBJECT_PREFIX = re.compile(r"^.*\.(?:o|obj)\)?:")  # "cc1.o:a.c" or "lib.a(y.o):y.c" name the object first
_SEVERITY = {"fatal error": "error", "internal compiler error": "error", "error": "error", "warning": "warning", "note": "note"}


@dataclass(frozen=True)
class BuildDiagnostic:
    """One problem: where it is (line and column are 0 when unknown) and what it says."""

    file: str
    line: int
    column: int
    severity: str  # "error" | "warning" | "note"
    message: str


def _linker(match: re.Match[str]) -> BuildDiagnostic:
    file = _OBJECT_PREFIX.sub("", _LD_PREFIX.sub("", match["file"]))
    message = match["message"].strip()
    severity = "error"
    if message.startswith("warning:"):
        severity, message = "warning", message.removeprefix("warning:").strip()
    return BuildDiagnostic(file, int(match["line"] or 0), 0, severity, message)


def _parse_line(text: str) -> BuildDiagnostic | None:
    # The compiler first: its message may itself contain "ld: ", which must not be cut away.
    if match := _COMPILER.match(text):
        return BuildDiagnostic(
            _LD_PREFIX.sub("", match["file"]), int(match["line"]), int(match["column"] or 0),
            _SEVERITY[match["severity"].lower()], match["message"].strip(),
        )
    if match := _TOOL.match(text):
        return BuildDiagnostic("", 0, 0, _SEVERITY[match["severity"].lower()], match["message"].strip())
    if match := _LINKER_TOOL.match(text):
        return BuildDiagnostic("", 0, 0, "error", match["message"].strip())
    if match := _LINKER_LINE.match(text) or _LINKER_SECTION.match(text):
        return _linker(match)
    return None


def parse_build_diagnostics(lines: Iterable[str]) -> tuple[BuildDiagnostic, ...]:
    """The diagnostics in compiler and linker output, in the order they appeared."""
    found = []
    for raw in lines:
        text = raw.rstrip("\r\n")[:_MAX_LINE]
        if not _EXCERPT.match(text) and (diagnostic := _parse_line(text)):
            found.append(diagnostic)
    return tuple(found)


def with_failure_diagnostic(
    found: tuple[BuildDiagnostic, ...], lines: Iterable[str], otherwise: str
) -> tuple[BuildDiagnostic, ...]:
    """For a failed build: at least one error, so the reason is never an empty list.

    When no line was recognised as an error, the first line that is not context or an excerpt stands in;
    ``otherwise`` is used when the build printed nothing.
    """
    if any(d.severity == "error" for d in found):
        return found
    first = next(
        (line.strip() for line in lines if line.strip() and not _EXCERPT.match(line) and not _CONTEXT.search(line)),
        otherwise,
    )
    return (*found, BuildDiagnostic("", 0, 0, "error", first[:_MAX_LINE]))
