# implements: TOOL-PAR-130
"""Function names and lines of a file libclang could not parse (issue #501).

For navigation only. It is a text scan, not a parser, so its result is never
put into the analysis model and never used to generate tests.
"""

from __future__ import annotations

import re

__all__ = ["navigation_symbols"]

# Comments, literals and preprocessor lines (with their continuations).
_NOT_CODE = re.compile(
    r"""//(?:\\\r?\n|[^\n])*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|^[ \t]*\#(?:\\\r?\n|[^\n])*""",
    re.DOTALL | re.MULTILINE,
)
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
_NOT_NAMES = frozenset({"__attribute__", "__declspec", "__asm__", "__pragma", "_Alignas"})


def navigation_symbols(text: str) -> list[tuple[str, int]]:
    """``(name, line)`` of each function definition found, in file order."""
    code = _NOT_CODE.sub(lambda m: "\n" * m[0].count("\n") or " ", text)
    found: list[tuple[str, int]] = []
    depth = start = 0
    for at, char in enumerate(code):
        if char == "{":
            header = code[start:at].rstrip()
            if depth == 0 and header.endswith(")"):
                name = next((m for m in _CALL.finditer(header) if m[1] not in _NOT_NAMES), None)
                if name:
                    found.append((name[1], code.count("\n", 0, start + name.start()) + 1))
            depth += 1
            start = at + 1
        elif char == "}":
            # shortcut: braces split across #if branches unbalance the count; a "}" in
            # column 0 is taken to close the outermost block.
            depth = 0 if at == 0 or code[at - 1] == "\n" else max(depth - 1, 0)
            start = at + 1
        elif char == ";" and depth == 0:
            start = at + 1
    return found
