"""Locate the file-scope declarations of named functions in C source text.

Only as much C is read as call wrapping needs: comments, literals and
preprocessor lines are skipped, and braces are matched to find the file-scope
declaration heads. Anything the scan does not recognise is simply not
reported, so callers must treat "not found" as unsupported.

Satisfies: TOOL-STB-090.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ectt.gen.errors import CallWrapSourceError

__all__ = ["INLINE_KEYWORDS", "Declaration", "find_declarations"]

INLINE_KEYWORDS = frozenset({"inline", "__inline", "__inline__"})

_Token = tuple[str, int, int]

_TOKEN = re.compile(
    r"""
    (?P<skip>
        //(?:\\\r?\n|[^\n])*
      | /\*.*?\*/
      | ^[ \t]*\#(?:/\*.*?\*/|"(?:\\.|[^"\\\n])*"|//[^\n]*|\\\r?\n|[^\n])*
      | \s+
      | \\\r?\n
    )
    | (?P<token>
        "(?:\\.|[^"\\])*"
      | '(?:\\.|[^'\\])*'
      | [A-Za-z_]\w*
      | .
    )
    """,
    re.VERBOSE | re.MULTILINE | re.DOTALL,
)


@dataclass(frozen=True)
class Declaration:
    """One file-scope declaration or definition of a function."""

    is_definition: bool
    #: The declaration also declares something else.
    shared: bool
    #: ``static``/``inline`` keywords as (word, start offset, end offset).
    keywords: tuple[_Token, ...]


def _unbalanced() -> CallWrapSourceError:
    return CallWrapSourceError(
        "braces or parentheses do not balance (conditional compilation?)",
        reason="unbalanced_source",
    )


def _record(
    head: list[_Token], is_definition: bool, found: dict[str, list[Declaration]]
) -> None:
    depth = 0
    top: list[int] = []  # indices of tokens outside any parentheses or brackets
    for index, (word, _, _) in enumerate(head):
        if word in (")", "]"):
            depth -= 1
        if depth == 0:
            top.append(index)
        if word in ("(", "["):
            depth += 1
    equals = next((i for i in top if head[i][0] == "="), len(head))
    shared = any(head[i][0] == "," for i in top)
    keywords = tuple(
        head[i] for i in top if head[i][0] == "static" or head[i][0] in INLINE_KEYWORDS
    )
    for i in top:
        name = head[i][0]
        if i < equals and name in found and i + 1 < len(head) and head[i + 1][0] == "(":
            found[name].append(Declaration(is_definition, shared, keywords))


def find_declarations(
    text: str, names: tuple[str, ...]
) -> dict[str, list[Declaration]]:
    """Return the file-scope declarations of each name in ``names``."""
    tokens: list[_Token] = [
        (match.group("token"), match.start(), match.end())
        for match in _TOKEN.finditer(text)
        if match.lastgroup == "token"
    ]
    found: dict[str, list[Declaration]] = {name: [] for name in names}
    head: list[_Token] = []
    parens = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        word = token[0]
        index += 1
        if word == "{" and parens == 0:
            words = [w for w, _, _ in head]
            # An aggregate or initializer brace is part of the declaration.
            continues = "=" in words or bool({"struct", "union", "enum"} & set(words[-2:]))
            if not continues:
                _record(head, True, found)
                head = []
            braces = 1
            while braces:
                if index >= len(tokens):
                    raise _unbalanced()
                braces += {"{": 1, "}": -1}.get(tokens[index][0], 0)
                index += 1
            continue
        if word == "}" and parens == 0:
            raise _unbalanced()
        if word == ";" and parens == 0:
            _record(head, False, found)
            head = []
            continue
        parens += {"(": 1, "[": 1, ")": -1, "]": -1}.get(word, 0)
        if parens < 0:
            raise _unbalanced()
        head.append(token)
    if parens:
        raise _unbalanced()
    return found
