# verifies: TOOL-STB-010, TOOL-STB-030
"""``generate-harness --stubs auto``: the signatures come from the analysis (#497). Real gcc and libclang."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ectt.ana.persist import read_analysis_model
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from tests.cli.stub_project import UNIT, analyzed, cli

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

HEADER = """\
#ifndef DEP_H
#define DEP_H
typedef struct { int x; int y; } point_t;
int get_value(int key);
point_t get_point(void);
void put(const point_t *p, int table[4]);
#endif
"""
CODE = """\
#include "dep.h"
extern long raw_read(long);
int calc(int a) {
    int table[4] = {0};
    point_t p = get_point();
    put(&p, table);
    return get_value(a) + p.x + (int)raw_read(1);
}
"""


def _generate(tmp_path: Path, *extra: str) -> tuple[int, str]:
    code, _out, err = cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", UNIT,
        "--output", str(tmp_path / "gen"), *extra,
    )
    return code, err


def test_the_analysis_records_what_external_callees_look_like(tmp_path: Path) -> None:
    analyzed(tmp_path, CODE, HEADER)

    (unit,) = read_analysis_model(tmp_path / "ana" / "analysis.json").units

    found = {p.name: p for p in unit.external_prototypes}
    assert sorted(found) == ["get_point", "get_value", "put", "raw_read"]
    assert found["get_point"].return_type == "point_t" and found["get_point"].header == "src/dep.h"
    assert found["put"].parameters == (("const point_t *", "p"), ("int *", "table"))
    assert found["raw_read"].header is None and found["raw_read"].parameters == (("long", "p0"),)


def test_auto_stubs_build_and_are_recorded_for_the_next_time(tmp_path: Path) -> None:
    root = analyzed(tmp_path, CODE, HEADER)

    code, err = _generate(tmp_path, "--stubs", "auto")

    assert code == EXIT_SUCCESS, err
    folder = tmp_path / "gen" / "calc"
    before = (folder / "stubs.c").read_bytes()
    assert b'#include "src/dep.h"' in before and b"point_t get_point(void)" in before
    record = json.loads((folder / "generate.json").read_text(encoding="utf-8"))
    assert record["stubs"] != "auto"  # what was made, so --reuse-stubs does not depend on the analysis again
    assert _generate(tmp_path, "--reuse-stubs")[0] == EXIT_SUCCESS
    assert (folder / "stubs.c").read_bytes() == before
    for name in ("harness.c", "stubs.c"):
        subprocess_ok(root, folder / name)


def subprocess_ok(root: Path, source: Path) -> None:
    import subprocess

    done = subprocess.run(
        ["gcc", "-std=c11", f"-I{root}", "-c", str(source), "-o", str(source.with_suffix(".o"))],
        capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    ("declaration", "call", "word"),
    [
        ("int log_it(const char *f, ...);", "log_it(\"x\")", "variadic"),
        ("void on(void (*cb)(int));", "(on(0), 0)", "function pointer"),
    ],
)
def test_a_callee_that_cannot_be_stubbed_is_named_and_nothing_is_written(
    tmp_path: Path, declaration: str, call: str, word: str
) -> None:
    name = declaration.split("(")[0].split()[-1]
    analyzed(tmp_path, f'#include "dep.h"\nint calc(void) {{ return {call}; }}\n', declaration + "\n")

    code, err = _generate(tmp_path, "--stubs", "auto")

    assert code == EXIT_TOOL_ERROR and name in err and word in err
    assert not (tmp_path / "gen" / "calc").exists()


def test_an_older_analysis_says_to_analyze_again(tmp_path: Path) -> None:
    analyzed(tmp_path, CODE, HEADER)
    path = tmp_path / "ana" / "analysis.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    for unit in document["units"]:
        unit.pop("external_prototypes")
    path.write_text(json.dumps(document), encoding="utf-8")

    code, err = _generate(tmp_path, "--stubs", "auto")

    assert code == EXIT_TOOL_ERROR and "analyze" in err and "get_value" in err


def test_a_function_with_a_body_in_a_header_is_never_stubbed(tmp_path: Path) -> None:
    # A stub would be a second definition: the build fails, and the record keeps it failing.
    header = HEADER.replace("#endif", "static inline int dbl(int k) { return k * 2; }\n#endif")
    code = '#include "dep.h"\nint calc(int a) { return get_value(dbl(a)); }\n'
    root = analyzed(tmp_path, code, header)

    status, err = _generate(tmp_path, "--stubs", "auto")

    assert status == EXIT_SUCCESS, err
    folder = tmp_path / "gen" / "calc"
    assert b"dbl(" not in (folder / "stubs.c").read_bytes()
    subprocess_ok(root, folder / "stubs.c")
    status, out, err = cli(
        "scope-preview", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--members", json.dumps([UNIT])
    )
    assert status == EXIT_SUCCESS, err
    assert [stub["symbol"] for stub in json.loads(out)["external"]] == ["get_value"]
