# implements: TOOL-PAR-130
"""A file libclang cannot parse can still be navigated (issue #501)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.ana.fallback import navigation_symbols
from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_TOOL_ERROR

SOURCE = """\
#include "missing.h"
#define BLOCK(x) { x }
/* int commented(void) { } */
static const char *text = "int quoted(void) {";
struct point { int x; int y; };
int table[] = { 1, 2 };
int declared(int a);

static int first(int a)
{
    if (a) { return 1; }
    return 0;
}

__attribute__((unused)) void
second(void) {
#ifdef A
    if (1) {
#else
    if (2) {
#endif
    }
}
int third(void) __attribute__((const)) { return 3; }
"""


def test_only_definitions_are_listed_with_their_lines() -> None:
    assert navigation_symbols(SOURCE) == [("first", 9), ("second", 16), ("third", 24)]


def test_analyze_lists_them_for_a_failed_unit(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "bad.c").write_text("#include \"missing.h\"\nint here(void) { return 0; }\n", encoding="utf-8")
    database = tmp_path / "compile_commands.json"
    entry = {"directory": str(root), "file": "bad.c", "arguments": ["gcc", "-c", "bad.c"]}
    database.write_text(json.dumps([entry]), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = run(
        ["analyze", "--compdb", str(database), "--root", str(root), "--output", str(tmp_path / "out")],
        stdout=out, stderr=err,
    )
    assert code == EXIT_TOOL_ERROR, err.getvalue()
    assert json.loads(out.getvalue())["navigation_only"] == {"bad.c": [["here", 2]]}
    model = (tmp_path / "out" / "analysis.json").read_text(encoding="utf-8")
    assert '"here"' not in model
