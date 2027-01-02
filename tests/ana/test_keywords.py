# verifies: TOOL-UIX-030
"""The C keywords a function uses, found in its text and behind its types."""

from __future__ import annotations

import pytest

from ectt.ana.keywords import GROUP_OF, blanked, meaning, paths_in, words_in

#: ISO/IEC 9899:1999 6.4.1, written out here and not taken from the table under test.
C99 = [
    "auto", "break", "case", "char", "const", "continue", "default", "do", "double", "else", "enum", "extern",
    "float", "for", "goto", "if", "inline", "int", "long", "register", "restrict", "return", "short",
    "signed", "sizeof", "static", "struct", "switch", "typedef", "union", "unsigned", "void", "volatile",
    "while", "_Bool", "_Complex", "_Imaginary",
]


def test_every_c99_keyword_has_a_group_and_a_meaning() -> None:
    assert [word for word in C99 if word not in GROUP_OF] == []
    assert all(meaning(word).strip() for word in GROUP_OF)


def test_comments_and_strings_hold_no_keywords_and_keep_their_lines() -> None:
    source = 'int f(void) /* while\n if */\n{\n  const char *s = "for \\" switch"; // goto\n  return \'"\' ? 1 : 0;\n}\n'
    code = blanked(source)
    assert code.count("\n") == source.count("\n") and len(code) == len(source)
    assert set(words_in(code, 1, 6)) == {"int", "void", "const", "char", "return"}


def test_a_word_inside_a_longer_name_is_not_a_keyword() -> None:
    assert set(words_in("int iffy = for_all + do_it;", 1, 1)) == {"int"}


@pytest.mark.parametrize(("line", "expected"), [
    ("if (a && (b || c)) {", ("if", "a && (b || c)")),
    ("case MODE_OFF:", ("case", "MODE_OFF")),
    ("default:", ("default", "")),
    ("while (n > 0) n--;", ("while", "n > 0")),
    ("for (i = 0; i < n; i++) {", ("for", "i = 0; i < n; i++")),
])
def test_a_path_is_given_with_its_condition(line: str, expected: tuple[str, str]) -> None:
    (path,) = paths_in(line, blanked(line), 1, 1)
    assert path == (expected[0], 1, expected[1])


def test_else_if_is_one_path_and_a_lone_else_is_another() -> None:
    source = "if (a) {\n} else if (b) {\n} else {\n}\n"
    assert [(word, line) for word, line, _text in paths_in(source, blanked(source), 1, 4)] == [("if", 1), ("if", 2), ("else", 3)]
