# implements: TOOL-HAR-040
"""A unit with no header of its own builds; a unit with one still uses it (#541, #544).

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
from ectt.gen.backends import (
    BackendRegistry,
    register_framework_builtins,
    register_gtest_backend,
    render_framework_test,
)
from ectt.gen.exposure import generate_integration_harness
from ectt.gen.harness import HarnessGenerator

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


def _project(
    tmp_path: Path, unit: str, header: str | None = None, shared: str | None = None, generate: tuple[str, ...] = (),
    other: str | None = None,
) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.c").write_text(unit, encoding="utf-8")
    if header is not None:
        (root / "src" / "calc.h").write_text(header, encoding="utf-8")
    if shared is not None:
        (root / "src" / "modes.h").write_text(shared, encoding="utf-8")
    files = ["src/calc.c"]
    if other is not None:
        (root / "src" / "other.c").write_text(other, encoding="utf-8")
        files.append("src/other.c")
    compdb = [{"directory": str(root), "file": file, "arguments": ["gcc", "-I.", "-c", file]} for file in files]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    _generate(tmp_path, *generate)
    return root


def _generate(tmp_path: Path, *extra: str) -> None:
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"), *extra,
    )
    assert code == EXIT_SUCCESS, err


def _harness(tmp_path: Path) -> Path:
    return tmp_path / "gen" / "calc" / "harness.c"


def _run_test(tmp_path: Path, root: Path, text: str, *extra: str) -> None:
    harness = _harness(tmp_path)
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, text + _END, 1), encoding="utf-8")
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(harness.parent),
        "--output", str(tmp_path / "build"), *extra,
    )
    assert code == EXIT_SUCCESS, out + err
    assert json.loads(out)["outcome"] == "pass"


def test_a_unit_without_a_header_builds_and_runs(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - the types, functions and globals come from the model."""
    _run_test(tmp_path, _project(tmp_path, UNIT), TEST)


MODES = "typedef enum { MODE_OFF, MODE_ON = 3 } mode_e;\n"
PACKED_MODES = "typedef enum { MODE_OFF, MODE_ON = 3 } __attribute__((packed)) mode_e;\n"


@pytest.mark.parametrize(
    ("unit", "call"),
    [
        ("mode_e last;\nint is_on(mode_e m) { last = m; return m == MODE_ON; }\n", "is_on(MODE_ON)"),
        ("int is_on(const mode_e *m) { return *m == MODE_ON; }\n", "is_on(&on)"),
    ],
)
def test_an_anonymous_enum_typedef_from_a_shared_header_is_defined(tmp_path: Path, unit: str, call: str) -> None:
    """verifies: TOOL-HAR-040, TOOL-STB-030 - by value, and used only through a pointer (#565)."""
    root = _project(tmp_path, '#include "src/modes.h"\n' + unit, shared=MODES)
    _run_test(
        tmp_path, root,
        "void ectt_test_mode(void)\n{\n    mode_e on = MODE_ON;\n    (void)on;\n"
        f'    if ({call} != 1) {{ ectt_fail("mode", "1", "?", "t.c", 1u); }}\n}}\n',
    )


@pytest.mark.parametrize(
    "modes", [PACKED_MODES, "typedef enum __attribute__((packed)) { MODE_OFF, MODE_ON = 3 } mode_e;\n"]
)
def test_a_packed_enum_keeps_its_size(tmp_path: Path, modes: str) -> None:
    """verifies: TOOL-HAR-040 - defined int-sized, the unit would read the array at the wrong stride (#565, #579)."""
    unit = '#include "src/modes.h"\nint second(const mode_e *m) { return m[1]; }\n'
    root = _project(tmp_path, unit, shared=modes)
    _run_test(
        tmp_path, root,
        "void ectt_test_mode(void)\n{\n    mode_e a[2] = {MODE_OFF, MODE_ON};\n"
        '    if (second(a) != 3) { ectt_fail("mode", "3", "?", "t.c", 1u); }\n}\n',
    )


def test_a_stubbed_headerless_unit_with_the_enum_builds_and_runs(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - harness.c defines the enum, stubs.c takes it from the shared header (#565)."""
    root = _project(
        tmp_path,
        '#include "src/modes.h"\nint is_on(mode_e m) { hal_set(m); return m == MODE_ON; }\n',
        shared=MODES + "void hal_set(mode_e m);\n",
        generate=("--stubs", "auto"),
    )
    _run_test(
        tmp_path, root,
        'void ectt_test_mode(void)\n{\n    if (is_on(MODE_ON) != 1) { ectt_fail("mode", "1", "?", "t.c", 1u); }\n}\n',
    )


@pytest.mark.parametrize(
    ("modes", "parameter"),
    [
        (MODES, "mode_e"),
        (MODES, "const mode_e *"),
        (PACKED_MODES, "const mode_e *"),
        ("typedef enum __attribute__((packed)) { MODE_OFF, MODE_ON = 3 } mode_e;\n", "const mode_e *"),
    ],
)
def test_programmed_stubs_do_not_define_the_enum_a_second_time(
    tmp_path: Path, modes: str, parameter: str
) -> None:
    """verifies: TOOL-STB-030, TOOL-TCD-040 - ectt_stubs.h would redefine what the unit header includes (#565)."""
    _project(
        tmp_path,
        f'#include "src/calc.h"\nvoid run({parameter} m) {{ hal_set(m); }}\n',
        header=f"{modes}void hal_set({parameter} m);\nvoid run({parameter} m);\n",
    )
    cases = tmp_path / "calc.tests"
    case = {
        "id": "tc.run", "unit": "src/calc.c", "function": "run", "expected": {},
        "inputs": {"parameters": {"m": "0"}},
        "stubs": {"hal_set": {"mode": "default", "expect_calls": "1"}},
    }
    cases.write_text(json.dumps({"schema_version": "1", "test_cases": [case]}), encoding="utf-8")
    stubs = json.dumps([{"name": "hal_set", "return_type": "void", "parameters": [[parameter, "m"]]}])
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(tmp_path / "programmed"), "--stubs", stubs, "--test-cases", str(cases),
    )
    assert code != EXIT_SUCCESS and "mode_e" in err, err
    assert not (tmp_path / "programmed" / "calc").exists()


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


PACKED_TYPES = """\
#pragma pack(push, 1)
typedef struct { char a; int b; } pragma1_t;
#pragma pack(pop)
#pragma pack(push, 2)
typedef struct { char a; int b; } pragma2_t;
#pragma pack(pop)
typedef struct { char a; int b; } __attribute__((packed)) trailing_t;
typedef struct __attribute__((packed)) { char a; int b; } leading_t;
struct __attribute__((packed)) tagged { char a; int b; };
typedef struct { char c; pragma1_t in; int b; } nest_t;
typedef struct { char a; int b; } __attribute__((packed, aligned(4))) packed4_t;
typedef struct { char a; int b; } __attribute__((aligned(16))) over_t;
typedef union { char a[5]; int b; } __attribute__((packed)) either_t;
typedef union __attribute__((packed)) { char a[5]; int b; } lead_either_t;
typedef struct { char a : 3; int b : 7; } __attribute__((packed)) bits_t;
"""


@pytest.mark.parametrize(
    "c_type",
    [
        "pragma1_t", "pragma2_t", "trailing_t", "leading_t", "struct tagged",
        "nest_t", "packed4_t", "over_t", "either_t", "lead_either_t", "bits_t",
    ],
)
def test_a_headerless_harness_keeps_the_layout_of_a_packed_type(tmp_path: Path, c_type: str) -> None:
    """verifies: TOOL-HAR-040 - the unit and the harness must agree on where ``b`` is (#569)."""
    # The unit reports its own layout, so the expected numbers are the compiler's, not ours.
    unit = (
        PACKED_TYPES
        + f"int get_b({c_type} c) {{ return c.b; }}\n"
        + f"int size(void) {{ return (int)sizeof({c_type}); }}\n"
    )
    root = _project(tmp_path, unit)
    _run_test(
        tmp_path, root,
        f"void ectt_test_b(void)\n{{\n    static {c_type} v;\n    v.b = 41;\n"
        f'    if (get_b(v) != 41 || size() != (int)sizeof v) {{ ectt_fail("b", "41", "?", "t.c", 1u); }}\n}}\n',
    )


@pytest.mark.parametrize(
    "definition",
    [
        "typedef struct { int x; char a; int b __attribute__((packed)); } odd_t;\n",
        "typedef struct { char a; char b __attribute__((aligned(4))); } odd_t;\n",
    ],
)
def test_a_layout_the_model_cannot_write_fails_to_compile_by_name(tmp_path: Path, definition: str) -> None:
    """verifies: TOOL-HAR-040 - one member is packed or aligned on its own: refused, never guessed (#569)."""
    root = _project(tmp_path, definition + "int get_b(odd_t c) { return c.b; }\n")
    harness = _harness(tmp_path)
    test = "void ectt_test_b(void)\n{\n    static odd_t v;\n    (void)get_b(v);\n}\n"
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, test + _END, 1), encoding="utf-8")
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(_harness(tmp_path).parent),
        "--output", str(tmp_path / "build"),
    )
    assert code != EXIT_SUCCESS and "odd_t" in out + err, out + err


def test_a_layout_the_model_cannot_write_is_not_guessed_for_a_pointer_use(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - an anonymous struct is defined for pointer use too, so it is refused there too (#569)."""
    root = _project(
        tmp_path,
        "typedef struct { int x; char a; int b __attribute__((packed)); } odd_t;\n"
        "int get_b(odd_t *c) { return c->b; }\n",
    )
    harness = _harness(tmp_path)
    test = "void ectt_test_b(void)\n{\n    static odd_t v;\n    (void)get_b(&v);\n}\n"
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, test + _END, 1), encoding="utf-8")
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(harness.parent),
        "--output", str(tmp_path / "build"),
    )
    assert code != EXIT_SUCCESS and "odd_t" in out + err, out + err
    assert "typedef struct {" not in harness.read_text(encoding="utf-8")


def test_a_stub_returning_a_layout_the_model_cannot_write_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - stubs.c is synthesised even when the unit has a header (#569)."""
    _project(
        tmp_path,
        "typedef struct { int x; char a; int b __attribute__((packed)); } odd_t;\n"
        "odd_t hal_get(void);\nint keep(odd_t v) { return v.b + hal_get().b; }\n",
    )
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(tmp_path / "stubbed"),
        "--stubs", json.dumps([{"name": "hal_get", "return_type": "odd_t", "parameters": []}]),
    )
    assert code != EXIT_SUCCESS and "odd_t" in err and "layout" in err, err


def test_a_unit_with_its_own_header_is_not_affected_by_a_layout_the_model_cannot_write(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - the harness includes the header; stubs do too when it is named (#569)."""
    root = _project(
        tmp_path,
        '#include "src/calc.h"\nint keep(odd_t v) { return v.b + hal_get().b; }\n',
        header="#pragma once\ntypedef struct { int x; char a; int b __attribute__((packed)); } odd_t;\n"
        "odd_t hal_get(void);\nint keep(odd_t v);\nstatic inline odd_t made(void) { odd_t v = {1, 2, 3}; return v; }\n",
    )
    stubs = json.dumps([{"name": "hal_get", "return_type": "odd_t", "parameters": []}])
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(tmp_path / "gen"), "--stubs", stubs, "--headers", '["src/calc.h"]',
    )
    assert code == EXIT_SUCCESS, err
    _run_test(tmp_path, root, "void ectt_test_keep(void)\n{\n    if (keep(made()) != 3) {\n"
              '        ectt_fail("keep", "3", "?", "t.c", 1u);\n    }\n}\n')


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


BACKEND_UNIT = "#include <stdbool.h>\n#include <stddef.h>\n" + UNIT + """\
size_t count(size_t n, bool up) { return up ? n + 1u : n; }
"""

_BODY = (
    "range_t r = {2u, 9u};\n"
    "table[0] = 0;\n"
    "if (width(r) != 7u || mode_of(&r) != MODE_ON || total != 1u || count(2u, 1) != 3u) { __builtin_trap(); }"
)
# back-end id, fake framework header, render arguments, text that runs the body
_BACKENDS = [
    ("unity", "unity.h", "", {"setup_hook": _BODY}, "int main(void) { setUp(); return 0; }\n"),
    (
        "cmocka", "cmocka.h", "struct CMUnitTest { int unused; };\n",
        {"setup_hook": _BODY, "test_invocations": "{0}"}, "int main(void) { return setup(0); }\n",
    ),
    (
        "googletest", "gtest/gtest.h", "",
        {"test_invocations": "int check() {\n" + _BODY + "\nreturn 0;\n}"}, "int main() { return check(); }\n",
    ),
]


def _render(tmp_path: Path, backend: str, **arguments: str) -> tuple[str, str]:
    model = read_analysis_model(tmp_path / "ana" / "analysis.json")
    harness = HarnessGenerator(model, uut_path="src/calc.c").generate()
    registry = BackendRegistry()
    register_framework_builtins(registry)
    register_gtest_backend(registry)
    return render_framework_test(backend, harness, registry, **arguments), harness.uut_header


def _fake_framework(root: Path, header: str, text: str) -> None:
    (root / header).parent.mkdir(exist_ok=True)
    standard = ("cstddef", "cstdint") if header.startswith("gtest/") else ("stddef.h", "stdint.h")
    # The real frameworks include these too, so a clashing typedef in the fallback shows up.
    (root / header).write_text("".join(f"#include <{name}>\n" for name in standard) + text, encoding="utf-8")
    (root / "ectt_harness.h").write_text("/* not needed here */\n", encoding="utf-8")


def _tool(cwd: Path, *argv: str) -> str:
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout


def _compiler(backend: str) -> tuple[str, str]:
    if backend != "googletest":
        return "gcc", "test.c"
    if shutil.which("g++") is None:
        pytest.skip("needs g++ on PATH")
    return "g++", "test.cpp"


@pytest.mark.parametrize(("backend", "header", "fake", "arguments", "main"), _BACKENDS)
def test_a_back_end_file_for_a_headerless_unit_links_and_runs(
    tmp_path: Path, backend: str, header: str, fake: str, arguments: dict[str, str], main: str
) -> None:
    """verifies: TOOL-HAR-060, TOOL-HAR-065 - the unit is C, so GoogleTest must link with C names."""
    compiler, name = _compiler(backend)
    root = _project(tmp_path, BACKEND_UNIT)
    rendered, _ = _render(tmp_path, backend, **arguments)
    _fake_framework(root, header, fake)
    (root / name).write_text(rendered + main, encoding="utf-8")
    _tool(root, "gcc", "-std=c99", "-c", "src/calc.c", "-o", "calc.o")
    _tool(root, compiler, "-I.", "-c", name, "-o", "test.o")
    _tool(root, compiler, "test.o", "calc.o", "-o", "run.exe")
    _tool(root, str(root / "run.exe"))


@pytest.mark.parametrize(("backend", "header", "fake", "arguments", "main"), _BACKENDS)
def test_a_back_end_file_preprocesses_as_before_when_the_header_exists(
    tmp_path: Path, backend: str, header: str, fake: str, arguments: dict[str, str], main: str
) -> None:
    """verifies: TOOL-HAR-060 - the guard adds nothing to what the compiler sees."""
    compiler, name = _compiler(backend)
    root = _project(tmp_path, '#include "src/calc.h"\nint twice(int x) { return x * 2; }\n', "int twice(int x);\n")
    rendered, uut = _render(tmp_path, backend)
    _fake_framework(root, header, fake)
    plain = re.sub(
        r"/\* ectt:uut-header begin \*/.*?/\* ectt:uut-header end \*/", f'#include "{uut}"', rendered, flags=re.DOTALL
    )
    seen = []
    for text in (plain, rendered):
        (root / name).write_text(text, encoding="utf-8")
        seen.append(_tool(root, compiler, "-I.", "-E", "-P", name))
    assert seen[0] == seen[1]
    assert "twice" in seen[0]


def test_the_cpp_scan_ignores_names_in_the_model_declarations(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-070 - a type such as ``list_new`` seen only in the fallback declarations is not C++."""
    _project(
        tmp_path,
        "typedef struct { int a; } list_new;\ntypedef struct { list_new in; } box;\nint first(box v) { return v.in.a; }\n",
    )
    rendered, _ = _render(tmp_path, "unity")
    assert "list_new " in rendered


CFG = "typedef struct { int a; } cfg_t;\n"


def test_anonymous_aggregates_used_only_through_pointers_are_defined(tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040, TOOL-STB-030 - no tag to forward declare, so the definition is written (#567)."""
    # ``first`` comes first: its union has to bring cfg_t in ahead of itself.
    root = _project(
        tmp_path,
        CFG + "typedef union { cfg_t *inner; int i; } raw_t;\n"
        "int first(const raw_t *r) { return r->inner->a; }\n"
        "int get(const cfg_t *c) { return c->a; }\n",
    )
    _run_test(
        tmp_path, root,
        "void ectt_test_ptr(void)\n{\n    cfg_t c = {7};\n    raw_t r = {&c};\n"
        '    if (first(&r) != 7 || get(&c) != 7) { ectt_fail("ptr", "7", "?", "t.c", 1u); }\n}\n',
    )


@pytest.mark.parametrize("keyword", ["struct", "struct __attribute__((packed))"])
def test_a_second_typedef_name_is_the_same_type(tmp_path: Path, keyword: str) -> None:
    """verifies: TOOL-HAR-040 - ``same_t`` and ``cfg_p`` name the type ``cfg_t`` names, not copies of it (#579)."""
    # ``get`` comes first: the pointer name is met before the name it points to.
    root = _project(
        tmp_path,
        f"typedef {keyword} {{ char a; int b; }} cfg_t, same_t, *cfg_p;\n"
        "typedef enum { LOW, HIGH } level_e, *level_p;\n"
        "int get(cfg_p p) { return p->b; }\n"
        "int first(cfg_t c) { return c.b; }\n"
        "int second(same_t c) { return c.b; }\n"
        "int high(level_p l) { return *l == HIGH; }\n",
    )
    _run_test(
        tmp_path, root,
        "void ectt_test_m(void)\n{\n    static cfg_t c;\n    level_e l = HIGH;\n    c.b = 5;\n"
        '    if (get(&c) != 5 || first(c) != 5 || second(c) != 5 || !high(&l)) { ectt_fail("m", "5", "?", "t.c", 1u); }\n}\n',
    )


def test_a_stubbed_headerless_unit_with_a_pointer_to_the_struct_builds(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - stubs.c is a separate file and defines the type itself (#567)."""
    root = _project(
        tmp_path, CFG + "void hal_set(const cfg_t *c);\nvoid run(const cfg_t *c) { hal_set(c); }\n"
    )
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"), "--stubs", "auto",
    )
    assert code == EXIT_SUCCESS, err
    _run_test(tmp_path, root, "void ectt_test_run(void)\n{\n    cfg_t c = {1};\n    run(&c);\n}\n")


def _programmed(tmp_path: Path, analysis: str, output: str, parameter: str, *extra: str) -> tuple[int, str]:
    """``generate-harness`` with one test case that programs the stub of ``hal_set``."""
    case = {
        "id": "tc.run", "unit": "src/calc.c", "function": "run", "expected": {}, "inputs": {"parameters": {}},
        "stubs": {"hal_set": {"mode": "default", "expect_calls": "1"}},
    }
    cases = tmp_path / "calc.tests"
    cases.write_text(json.dumps({"schema_version": "1", "test_cases": [case]}), encoding="utf-8")
    stubs = json.dumps([{"name": "hal_set", "return_type": "void", "parameters": [[parameter, "c"]]}])
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / analysis / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(tmp_path / output), "--stubs", stubs, "--test-cases", str(cases), *extra,
    )
    return code, err


@pytest.mark.parametrize("extra", [(), ("--expose-statics",)])
@pytest.mark.parametrize("parameter", ["cfg_t", "const cfg_t *"])
def test_programmed_stubs_do_not_define_the_struct_a_second_time(
    tmp_path: Path, parameter: str, extra: tuple[str, ...]
) -> None:
    """verifies: TOOL-STB-030, TOOL-TCD-040 - ectt_stubs.h would redefine what the unit header defines (#567)."""
    argument = "&c" if "*" in parameter else "c"
    _project(
        tmp_path,
        '#include "src/calc.h"\nint keep(const cfg_t *c) { return c->a; }\n'
        f"void run(void) {{ cfg_t c = {{1}}; hal_set({argument}); }}\n",
        header=f"{CFG}void hal_set({parameter} c);\nint keep(const cfg_t *c);\nvoid run(void);\n",
    )
    code, err = _programmed(tmp_path, "ana", "programmed", parameter, *extra)
    assert code != EXIT_SUCCESS and "cfg_t" in err and "second time" in err, err
    assert not (tmp_path / "programmed" / "calc").exists()


@pytest.mark.parametrize(
    "definition",
    [
        "typedef struct { int a; } __attribute__((packed)) cfg_t;\n",
        "#pragma pack(push, 1)\ntypedef struct { char z; int a; } cfg_t;\n#pragma pack(pop)\n",
        "typedef struct __attribute__((packed)) { int a; } cfg_t;\n",
        "typedef union __attribute__((packed)) { int a; } cfg_t;\n",
    ],
)
def test_programmed_stubs_name_a_packed_struct_they_would_define_twice(tmp_path: Path, definition: str) -> None:
    """verifies: TOOL-STB-030 - a written-back layout puts text before and after the typedef (#569, #579)."""
    _project(
        tmp_path,
        '#include "src/calc.h"\nint keep(const cfg_t *c) { return c->a; }\n'
        "void run(void) { cfg_t c = {1}; hal_set(c); }\n",
        header=f"#pragma once\n{definition}void hal_set(cfg_t c);\nint keep(const cfg_t *c);\nvoid run(void);\n",
    )
    code, err = _programmed(tmp_path, "ana", "programmed", "cfg_t")
    assert code != EXIT_SUCCESS and "type(s) cfg_t:" in err and "second time" in err, err


def _recorded_by_another_unit(tmp_path: Path, parameter: str, header: str, shared: str | None = None) -> Path:
    """``calc.c`` only passes a ``cfg_t`` to ``hal_set``; ``other.c`` is what puts the type into the model."""
    argument = "&c" if "*" in parameter else "c"
    include = f'#include "src/{"calc.h" if shared is None else "modes.h"}"\n'
    return _project(
        tmp_path,
        f"{include}void run(void) {{ cfg_t c = {{1}}; hal_set({argument}); }}\n",
        header=header, shared=shared, other=f"{include}int other(cfg_t c) {{ return c.a; }}\n",
    )


def _passes(tmp_path: Path, root: Path) -> None:
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(_harness(tmp_path).parent),
        "--output", str(tmp_path / "build"), "--test-cases", str(tmp_path / "calc.tests"),
    )
    assert code == EXIT_SUCCESS, out + err
    assert json.loads(out)["outcome"] == "pass"


@pytest.mark.parametrize("parameter", ["cfg_t", "const cfg_t *"])
@pytest.mark.parametrize("keyword", ["struct", "union"])
def test_programmed_stubs_name_a_header_type_only_another_unit_records(
    tmp_path: Path, keyword: str, parameter: str
) -> None:
    """verifies: TOOL-STB-030 - the harness includes the unit header, so ectt_stubs.h would define it twice (#585)."""
    definition = f"typedef {keyword} {{ int a; }} cfg_t;\n"
    _recorded_by_another_unit(
        tmp_path, parameter, f"#pragma once\n{definition}void hal_set({parameter} c);\nvoid run(void);\n"
    )
    code, err = _programmed(tmp_path, "ana", "refused", parameter)
    assert code != EXIT_SUCCESS and "type(s) cfg_t:" in err and "second time" in err, err
    assert not (tmp_path / "refused" / "calc").exists()


def test_a_named_header_supplies_the_type_only_another_unit_records(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - the way out the refusal names (#585)."""
    root = _recorded_by_another_unit(
        tmp_path, "cfg_t", f"#pragma once\n{CFG}void hal_set(cfg_t c);\nvoid run(void);\n"
    )
    code, err = _programmed(tmp_path, "ana", "gen", "cfg_t", "--headers", '["src/calc.h"]')
    assert code == EXIT_SUCCESS, err
    _passes(tmp_path, root)


def test_programmed_stubs_define_a_type_the_unit_header_does_not_hold(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - the header exists without the type, so ectt_stubs.h is its one definition (#585)."""
    root = _recorded_by_another_unit(
        tmp_path, "cfg_t", "#pragma once\nvoid run(void);\n",
        shared=f"#pragma once\n{CFG}void hal_set(cfg_t c);\n",
    )
    code, err = _programmed(tmp_path, "ana", "gen", "cfg_t")
    assert code == EXIT_SUCCESS, err
    _passes(tmp_path, root)


def test_programmed_stubs_still_define_a_struct_the_harness_does_not(tmp_path: Path) -> None:
    """verifies: TOOL-STB-030 - only another unit's signature records the type; ectt_stubs.h is its one definition."""
    root = _project(tmp_path, "void run(void) { }\n")
    (root / "src" / "types.h").write_text(CFG + "void hal_set(cfg_t c);\n", encoding="utf-8")
    (root / "src" / "calc.c").write_text(
        '#include "src/types.h"\nvoid run(void) { cfg_t c = {1}; hal_set(c); }\n', encoding="utf-8"
    )
    (root / "src" / "other.c").write_text('#include "src/types.h"\nint other(cfg_t c) { return c.a; }\n', encoding="utf-8")
    compdb = [
        {"directory": str(root), "file": file, "arguments": ["gcc", "-I.", "-c", file]}
        for file in ("src/calc.c", "src/other.c")
    ]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana2"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    shutil.rmtree(tmp_path / "gen")
    code, err = _programmed(tmp_path, "ana2", "gen", "cfg_t")
    assert code == EXIT_SUCCESS, err
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(_harness(tmp_path).parent),
        "--output", str(tmp_path / "build"), "--test-cases", str(tmp_path / "calc.tests"),
    )
    assert code == EXIT_SUCCESS, out + err
    assert json.loads(out)["outcome"] == "pass"
