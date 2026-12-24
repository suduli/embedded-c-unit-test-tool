# implements: TOOL-HAR-040
"""A unit with no header of its own builds; a unit with one still uses it (#541).

Nothing is faked: the real commands run over a real C project and host GCC.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from ectt.ana.persist import read_analysis_model
from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.gen.exposure import generate_integration_harness

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

UNIT = """\
#include <stdint.h>
typedef struct { uint8_t low; uint8_t high; } range_t;
enum mode { MODE_OFF, MODE_ON = 3 };
uint8_t total;
int table[2];
uint8_t width(range_t r) { total++; return (uint8_t)(r.high - r.low + table[0]); }
enum mode mode_of(const range_t *r) { return r->low ? MODE_ON : MODE_OFF; }
"""

TEST = """\
void ectt_test_calls(void)
{
    range_t r = {2u, 9u};
    if (width(r) != 7u || mode_of(&r) != MODE_ON || total != 1u) {
        ectt_fail("calls", "7", "?", "t.c", 1u);
    }
}
"""

_END = "/* ectt:user-region: test-cases end */"


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _project(tmp_path: Path, unit: str, header: str | None = None) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.c").write_text(unit, encoding="utf-8")
    if header is not None:
        (root / "src" / "calc.h").write_text(header, encoding="utf-8")
    compdb = [{"directory": str(root), "file": "src/calc.c", "arguments": ["gcc", "-I.", "-c", "src/calc.c"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    _generate(tmp_path)
    return root


def _generate(tmp_path: Path) -> None:
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"),
    )
    assert code == EXIT_SUCCESS, err


def _harness(tmp_path: Path) -> Path:
    return tmp_path / "gen" / "calc" / "harness.c"


def _run_test(tmp_path: Path, root: Path, text: str) -> None:
    harness = _harness(tmp_path)
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, text + _END, 1), encoding="utf-8")
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(harness.parent),
        "--output", str(tmp_path / "build"),
    )
    assert code == EXIT_SUCCESS, out + err
    assert json.loads(out)["outcome"] == "pass"


def test_a_unit_without_a_header_builds_and_runs(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - the types, functions and globals come from the model."""
    _run_test(tmp_path, _project(tmp_path, UNIT), TEST)


def test_a_unit_with_a_header_uses_the_header(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - only the header defines WANT, so it must be included."""
    root = _project(
        tmp_path,
        '#include "src/calc.h"\nint twice(int x) { return x * 2; }\n',
        "#define WANT 8\nint twice(int x);\n",
    )
    _run_test(
        tmp_path, root,
        'void ectt_test_t(void)\n{\n    if (twice(4) != WANT) { ectt_fail("t", "8", "?", "t.c", 1u); }\n}\n',
    )


def test_a_harness_written_before_the_guard_still_regenerates(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-090 - the old plain include line is not treated as a user edit."""
    _project(tmp_path, UNIT)
    harness = _harness(tmp_path)
    new = harness.read_text(encoding="utf-8")
    old, count = re.subn(
        r"/\* ectt:uut-header begin \*/.*?/\* ectt:uut-header end \*/", '#include "src/calc.h"', new, flags=re.DOTALL
    )
    assert count == 1
    harness.write_text(old.replace(_END, "/* mine */\n" + _END, 1), encoding="utf-8")
    _generate(tmp_path)
    assert harness.read_text(encoding="utf-8") == new.replace(_END, "/* mine */\n" + _END, 1)


def test_an_edit_inside_the_header_block_is_not_overwritten(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-090 - the block is generator text, guarded by its digest."""
    _project(tmp_path, UNIT)
    harness = _harness(tmp_path)
    edited = harness.read_text(encoding="utf-8").replace("#ifdef __has_include", "#ifdef __has_include /* mine */")
    harness.write_text(edited, encoding="utf-8")
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"),
    )
    assert code != EXIT_SUCCESS and "refusing to overwrite" in err
    assert harness.read_text(encoding="utf-8") == edited


def test_an_integration_harness_of_headerless_units_compiles(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-080 - each missing member header is replaced by declarations."""
    functions = [("a", "int one(void) { return 1; }\n"), ("b", "int two(void) { return 2; }\n")]
    compdb = []
    root = tmp_path / "proj"
    root.mkdir()
    for stem, text in functions:
        (root / f"{stem}.c").write_text(text, encoding="utf-8")
        compdb.append({"directory": str(root), "file": f"{stem}.c", "arguments": ["gcc", "-c", f"{stem}.c"]})
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    model = read_analysis_model(tmp_path / "ana" / "analysis.json")
    source = generate_integration_harness(model, ("a.c", "b.c")).source
    (root / "harness.c").write_text(source, encoding="utf-8")
    done = subprocess.run(
        ["gcc", "-std=c99", "-Wall", "-Werror", "-c", "harness.c"], cwd=root, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
