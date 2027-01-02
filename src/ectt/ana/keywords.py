# implements: TOOL-UIX-030, TOOL-UIX-110
"""The C keywords: one table of what each is about, and where a piece of source uses them.

The window is organised by this table: what a keyword means for a test is in the text catalogue
(``c.keyword.<word>``). libclang says what a name stands for, but not which keywords the source spells,
so the words are read from the text, without comments, strings and preprocessor lines.

Satisfies: TOOL-UIX-030, TOOL-UIX-110.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from ectt.ana.model import TypeModel
from ectt.core.text import message as text_for

__all__ = ["GROUPS", "GROUP_OF", "PATH_WORDS", "blanked", "meaning", "paths_in", "words_behind", "words_in"]

#: Every keyword of C99, C11 and C23 under the question it answers for somebody who writes a test.
GROUPS: dict[str, tuple[str, ...]] = {
    "paths": ("if", "else", "switch", "case", "default", "for", "while", "do", "break", "continue", "goto", "return"),
    "types": (
        "void", "char", "short", "int", "long", "signed", "unsigned", "float", "double", "_Bool", "bool", "true", "false",
        "enum", "struct", "union", "typedef", "_BitInt", "_Complex", "_Imaginary", "_Decimal32", "_Decimal64",
        "_Decimal128", "nullptr", "typeof", "typeof_unqual",
    ),
    "storage": (
        "const", "static", "extern", "volatile", "restrict", "register", "auto", "inline", "constexpr", "_Atomic",
        "_Thread_local", "thread_local", "_Noreturn",
    ),
    "other": ("sizeof", "_Alignof", "alignof", "_Alignas", "alignas", "_Generic", "_Static_assert", "static_assert"),
}
GROUP_OF = {word: group for group, words in GROUPS.items() for word in words}

#: The keywords that each open a way through a function; ``?:`` is an operator that does the same.
PATH_WORDS = ("if", "else", "case", "default", "for", "while")

_HIDDEN = re.compile(
    r"//(?:\\\r?\n|[^\n])*|/\*.*?(?:\*/|\Z)|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.DOTALL
)
_DIRECTIVE = re.compile(r"^[ \t]*#(?:\\\r?\n|[^\n])*", re.MULTILINE)
_WORD = re.compile(r"(?<![\w.])[A-Za-z_]\w*")


def meaning(word: str) -> str:
    """What the keyword means for somebody who writes a test."""
    return text_for(f"c.keyword.{word}")


def _spaces(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match[0])


def blanked(source: str) -> str:
    """``source`` with comments, strings and preprocessor lines as spaces: every place stays where it was."""
    return _DIRECTIVE.sub(_spaces, _HIDDEN.sub(_spaces, source))


def _offsets(text: str, first: int, last: int) -> tuple[int, int]:
    lines = text.splitlines(keepends=True)
    start = sum(map(len, lines[: first - 1]))
    return start, start + sum(map(len, lines[first - 1 : last]))


def words_in(code: str, first: int, last: int) -> list[str]:
    """The keywords used on lines ``first`` to ``last`` of blanked source, in the order of the table."""
    start, end = _offsets(code, first, last)
    used = {match[0] for match in _WORD.finditer(code, start, end)}
    return [word for word in GROUP_OF if word in used]


def _bracket(code: str, at: int, end: int) -> int:
    """Just after the bracket that closes the one at ``at``."""
    depth = 0
    for place in range(at, end):
        depth += {"(": 1, ")": -1}.get(code[place], 0)
        if not depth:
            return place + 1
    return end


def paths_in(source: str, code: str, first: int, last: int) -> list[tuple[str, int, str]]:
    """``(keyword, line, what it tests)`` for each way through lines ``first`` to ``last``."""
    start, end = _offsets(code, first, last)
    found: list[tuple[str, int, str]] = []
    for match in _WORD.finditer(code, start, end):
        word, after = match[0], match.end()
        if word not in PATH_WORDS:
            continue
        rest = code[after:end]
        text = ""
        if word in ("if", "for", "while"):
            opening = after + len(rest) - len(rest.lstrip())
            if code[opening : opening + 1] != "(":
                continue
            text = source[opening + 1 : _bracket(code, opening, end) - 1]
        elif word == "case":
            colon = re.search(r"(?<!:):(?!:)", rest)
            text = source[after : after + colon.start()] if colon else ""
        elif word == "default" and not rest.lstrip().startswith(":"):
            continue  # an association of ``_Generic``
        elif word == "else" and re.match(r"\s*if\b", rest):
            continue  # the ``if`` that follows is listed itself
        found.append((word, code.count("\n", 0, match.start()) + 1, " ".join(text.split())))
    return found



def words_behind(type_ref: str, types: Mapping[str, TypeModel]) -> list[str]:
    """The keywords a type is made of, whatever names the source gave it: ``uint8_t`` is ``unsigned char``."""
    found: set[str] = set()
    key, seen = type_ref.removeprefix("ref:"), set[str]()
    while key and key not in seen and (model := types.get(key)) is not None:
        seen.add(key)
        if model.is_const:
            found.add("const")
        if model.kind in ("struct", "union", "enum"):
            found.add(model.kind)
            break  # an enum has an int behind it, which says nothing about what to enter
        if model.kind == "builtin":
            found.update((model.name or "").replace("_Bool", "bool").split())
        key = (model.underlying_type or model.target or model.element_type or "").removeprefix("ref:")
    return [word for word in GROUP_OF if word in found]
