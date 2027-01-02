# verifies: TOOL-TCD-020, TOOL-TCD-040, TOOL-TCD-050, TOOL-EXE-010, TOOL-EXE-020, TOOL-HAR-040
"""``.tests`` cases end to end: analyze, generate-harness, host GCC, run (issues #434, #436).

Nothing is faked: the cases are a real ``.tests`` file and the harness and
programmable stubs are compiled with the host GCC.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from ectt.tcm.datacases import load_test_cases_file

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

HEADER = """\
#ifndef CALC_H
#define CALC_H
#include <stdbool.h>
#include <stdint.h>
typedef enum { MODE_OFF, MODE_ON } mode_t_;
typedef uint8_t level_t;
struct pair { int a; int b; };
extern int calc_total;
extern uint8_t calc_u8;
extern volatile uint32_t calc_u32;
extern long long calc_i64;
extern float calc_gain;
extern bool calc_flag;
extern mode_t_ calc_mode;
extern const int calc_limit;
extern int calc_table[2];
extern int *calc_cursor;
extern struct pair calc_pair;
uint8_t r_u8(int a);
int8_t r_i8(void);
uint16_t r_u16(void);
uint32_t r_u32(void);
int32_t r_i32(void);
uint64_t r_u64(void);
int64_t r_i64(void);
level_t r_level(void);
char r_char(void);
signed char r_schar(void);
unsigned char r_uchar(void);
short r_short(void);
unsigned short r_ushort(void);
long long r_llong(void);
unsigned long long r_ullong(void);
bool r_flag(void);
mode_t_ r_mode(void);
void calc_step(void);
int calc_add(int a, int b);
int calc_scaled(int a);
void calc_clear(void);
int calc_zero(void);
double calc_half(int a);
int sensor_scale(void);
#endif
"""

UNIT = """\
#include "calc.h"
int calc_total = 0;
uint8_t calc_u8 = 0;
volatile uint32_t calc_u32 = 0;
long long calc_i64 = 0;
float calc_gain = 0.0f;
bool calc_flag = false;
mode_t_ calc_mode = MODE_OFF;
const int calc_limit = 7;
int calc_table[2];
int *calc_cursor;
struct pair calc_pair;
static int calc_hidden = 0;
uint8_t r_u8(int a) { return (uint8_t)a; }
int8_t r_i8(void) { return -3; }
uint16_t r_u16(void) { return 65535u; }
uint32_t r_u32(void) { return 4294967295u; }
int32_t r_i32(void) { return -2147483647 - 1; }
uint64_t r_u64(void) { return 18446744073709551615ull; }
int64_t r_i64(void) { return -9223372036854775807LL - 1; }
level_t r_level(void) { return 200u; }
char r_char(void) { return 'A'; }
signed char r_schar(void) { return -5; }
unsigned char r_uchar(void) { return 250u; }
short r_short(void) { return -1234; }
unsigned short r_ushort(void) { return 40000u; }
long long r_llong(void) { return 0x100000001LL; }
unsigned long long r_ullong(void) { return 0x100000001ULL; }
bool r_flag(void) { return true; }
mode_t_ r_mode(void) { return MODE_ON; }
void calc_step(void)
{
    calc_hidden += 1;
    calc_total -= calc_hidden;
    calc_u8 = (uint8_t)(calc_u8 + 1u);
    calc_u32 = calc_u32 - 1u;
    calc_i64 = calc_i64 * 2;
    calc_gain = calc_gain * 1.5f;
    calc_flag = !calc_flag;
    calc_mode = MODE_ON;
}
int calc_add(int a, int b) { return a + b; }
int calc_scaled(int a) { return a * sensor_scale() + sensor_scale(); }
void calc_clear(void) { calc_total = 0; }
int calc_zero(void) { return 0; }
double calc_half(int a) { return a / 2.0; }
"""

STUBS = json.dumps([{"name": "sensor_scale", "return_type": "int", "parameters": []}])


def _case(case_id: str, function: str, **fields: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": case_id,
        "unit": "src/calc.c",
        "function": function,
        "inputs": {},
        "expected": {},
        "stubs": {},
    }
    entry.update(fields)
    return entry


def _add(case_id: str, expected: str) -> dict[str, Any]:
    return _case(
        case_id, "calc_add", inputs={"parameters": {"b": "3", "a": "2"}}, expected={"return": expected}
    )


def _scaled(case_id: str, expected: str, calls: str, **stub: Any) -> dict[str, Any]:
    return _case(
        case_id,
        "calc_scaled",
        inputs={"parameters": {"a": "3"}},
        expected={"return": expected},
        stubs={"sensor_scale": {"expect_calls": calls, **stub}},
    )


PASSING = [
    _add("tc.add.nominal-1", "5"),
    _scaled("tc.scaled.sequence", "17", "2", mode="sequence", returns=["4", "5"]),
    _scaled("tc.scaled.fixed", "8", "2", mode="fixed", returns=["2"]),
    _case("tc.clear", "calc_clear"),
    _case("tc.zero", "calc_zero", expected={"return": "0"}),
    _case(
        "tc.half",
        "calc_half",
        inputs={"parameters": {"a": "3"}},
        expected={"return": "1.5", "comparison": {"return": {"absolute": "0.001"}}},
    ),
]

FAILING = [
    _add("tc.add.wrong", "6"),
    _scaled("tc.scaled.calls", "8", "1", mode="fixed", returns=["2"]),
]


def _returns(function: str, expected: str, case_id: str | None = None) -> dict[str, Any]:
    return _case(case_id or f"tc.{function}", function, expected={"return": expected})


def _step(case_id: str, inits: dict[str, str], finals: dict[str, str], **expected: Any) -> dict[str, Any]:
    return _case(
        case_id, "calc_step", inputs={"globals": inits}, expected={"globals": finals, **expected}
    )


INTEGER_RESULTS = [
    _case("tc.r_u8", "r_u8", inputs={"parameters": {"a": "255"}}, expected={"return": "255"}),
    _returns("r_i8", "-3"),
    _returns("r_u16", "65535"),
    _returns("r_u32", "4294967295u"),
    _returns("r_i32", "-2147483647 - 1"),
    _returns("r_u64", "18446744073709551615ull"),
    _returns("r_i64", "-9223372036854775807LL - 1"),
    _returns("r_level", "200"),
    _returns("r_char", "'A'"),
    _returns("r_schar", "-5"),
    _returns("r_uchar", "250"),
    _returns("r_short", "-1234"),
    _returns("r_ushort", "40000"),
    _returns("r_llong", "0x100000001LL"),
    _returns("r_ullong", "0x100000001ULL"),
    _returns("r_flag", "1"),
    _returns("r_mode", "MODE_ON"),
]

#: (case, the actual value the failure must print). Each expectation is one a
#: converting or truncating comparison would wrongly accept, or a sign to print.
WRONG_RESULTS = [
    (_case("tc.r_u8", "r_u8", inputs={"parameters": {"a": "200"}}, expected={"return": "-56"}), "200"),
    (_returns("r_i8", "253"), "-3"),
    (_returns("r_u16", "-1"), "65535"),
    (_returns("r_u32", "-1"), "4294967295"),
    (_returns("r_i32", "2147483648u"), "-2147483648"),
    (_returns("r_u64", "-1"), "18446744073709551615"),
    (_returns("r_i64", "9223372036854775808ull"), "-9223372036854775808"),
    (_returns("r_level", "-56"), "200"),
    (_returns("r_short", "64302"), "-1234"),
    (_returns("r_llong", "1"), "4294967297"),
    (_returns("r_ullong", "1"), "4294967297"),
]


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture()
def base(tmp_path: Path) -> Path:
    """An analysed project; returns the base directory."""
    root = tmp_path / "my project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.h").write_text(HEADER, encoding="utf-8")
    (root / "src" / "calc.c").write_text(UNIT, encoding="utf-8")
    compdb = [{"directory": str(root), "file": "src/calc.c", "arguments": ["gcc", "-c", "src/calc.c"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    return tmp_path


def _write_cases(base: Path, cases: list[dict[str, Any]]) -> Path:
    # JSON flow style is valid restricted YAML, and every scalar is a string.
    path = base / "calc.tests"
    path.write_text(
        json.dumps({"schema_version": "1", "test_cases": cases}, indent=1) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def _generate(base: Path, *extra: str, stubs: bool = True) -> tuple[int, str, str]:
    return _cli(
        "generate-harness", "--analysis", str(base / "ana" / "analysis.json"), "--unit", "src/calc.c",
        "--output", str(base / "gen"), *(("--stubs", STUBS) if stubs else ()), *extra,
    )


def _generate_cases(base: Path, cases: list[dict[str, Any]]) -> dict[str, Any]:
    path = _write_cases(base, cases)
    code, out, err = _generate(base, "--test-cases", str(path))
    assert code == EXIT_SUCCESS, err
    summary: dict[str, Any] = json.loads(out)
    return summary


def _build_run(base: Path, *extra: str, cases: bool = True) -> tuple[int, str, str]:
    return _cli(
        "build-run", "--root", str(base / "my project"), "--unit", "src/calc.c",
        "--harness", str(base / "gen" / "calc"), "--output", str(base / "build out"),
        *(("--test-cases", str(base / "calc.tests")) if cases else ()), *extra,
    )


def _results(out: str) -> dict[str, dict[str, Any]]:
    return {r["test_id"]: r for r in json.loads(out)["result_set"]["results"]}


def _harness(base: Path) -> Path:
    return base / "gen" / "calc" / "harness.c"


def test_cases_pass_and_bind_to_their_content_digests(base: Path) -> None:
    summary = _generate_cases(base, PASSING)
    assert summary["cases"] == [case["id"] for case in PASSING]
    # No digest is recorded in the file, which is said rather than refused.
    assert summary["stale_digests"] == summary["cases"]
    code, out, err = _build_run(base)
    assert code == EXIT_SUCCESS, err + out
    authored = load_test_cases_file(base / "calc.tests").cases
    assert {name: (r["outcome"], r["test_digest"]) for name, r in _results(out).items()} == {
        case.case_id: ("pass", case.content_digest) for case in authored
    }


def test_wrong_return_and_call_count_fail_their_own_case(base: Path) -> None:
    _generate_cases(base, PASSING + FAILING)
    code, out, err = _build_run(base)
    assert code == EXIT_TEST_FAILURE, err + out
    results = _results(out)
    assert {n for n, r in results.items() if r["outcome"] != "pass"} == {"tc.add.wrong", "tc.scaled.calls"}
    assert [(f["assertion"], f["expected"], f["actual"]) for f in results["tc.add.wrong"]["failures"]] == [
        ("result", "6", "5")
    ]
    assert [(f["assertion"], f["expected"], f["actual"]) for f in results["tc.scaled.calls"]["failures"]] == [
        ("sensor_scale_expect_calls", "1", "2")
    ]


def test_integer_results_of_every_width_and_sign_pass(base: Path) -> None:
    _generate_cases(base, INTEGER_RESULTS)
    code, out, err = _build_run(base)
    assert code == EXIT_SUCCESS, err + out
    assert {name: r["outcome"] for name, r in _results(out).items()} == {
        case["id"]: "pass" for case in INTEGER_RESULTS
    }


def test_wrong_integer_results_fail_and_print_the_actual_value(base: Path) -> None:
    _generate_cases(base, [case for case, _actual in WRONG_RESULTS])
    code, out, err = _build_run(base)
    assert code == EXIT_TEST_FAILURE, err + out
    printed = {
        name: [(f["assertion"], f["actual"]) for f in r["failures"]] for name, r in _results(out).items()
    }
    assert printed == {case["id"]: [("result", actual)] for case, actual in WRONG_RESULTS}


def test_global_values_are_set_before_the_call_and_checked_after(base: Path) -> None:
    inits = {
        "calc_total": "10", "calc_u8": "255", "calc_u32": "0", "calc_i64": "0x80000000LL",
        "calc_gain": "2.0f", "calc_flag": "1", "calc_mode": "MODE_OFF",
    }
    finals = {
        "calc_total": "9", "calc_u8": "0", "calc_u32": "4294967295u", "calc_i64": "0x100000000LL",
        "calc_gain": "3.0", "calc_flag": "0", "calc_mode": "MODE_ON", "calc_limit": "7",
    }
    _generate_cases(
        base,
        [_step("tc.step", inits, finals, comparison={"calc_gain": {"absolute": "0.001"}})],
    )
    code, out, err = _build_run(base)
    assert code == EXIT_SUCCESS, err + out
    assert _results(out)["tc.step"]["outcome"] == "pass"


def test_wrong_globals_fail_and_print_the_actual_value(base: Path) -> None:
    _generate_cases(
        base,
        [
            _step(
                "tc.step.wrong",
                {"calc_total": "-4", "calc_u32": "0", "calc_gain": "2.0f"},
                {"calc_total": "0", "calc_u32": "-1", "calc_gain": "4.0"},
                comparison={"calc_gain": {"absolute": "0.5"}},
            ),
        ],
    )
    code, out, err = _build_run(base)
    assert code == EXIT_TEST_FAILURE, err + out
    assert [(f["assertion"], f["expected"], f["actual"]) for f in _results(out)["tc.step.wrong"]["failures"]] == [
        ("global.calc_gain", "4.0", "3"),
        ("global.calc_total", "0", "-5"),
        ("global.calc_u32", "-1", "4294967295"),
    ]


def test_an_initial_value_the_global_cannot_hold_fails_the_case(base: Path) -> None:
    _generate_cases(base, [_step("tc.narrow", {"calc_u8": "300", "calc_flag": "2"}, {})])
    code, out, err = _build_run(base)
    assert code == EXIT_TEST_FAILURE, err + out
    assert [(f["assertion"], f["expected"], f["actual"]) for f in _results(out)["tc.narrow"]["failures"]] == [
        ("global_init.calc_flag", "2", "1"),
        ("global_init.calc_u8", "300", "44"),
    ]


def test_hand_written_tests_run_beside_the_cases(base: Path) -> None:
    _generate_cases(base, PASSING)
    harness = _harness(base)
    marker = "/* ectt:user-region: test-cases begin */\n"
    hand = "void ectt_test_by_hand(void) { if (calc_add(1, 1) != 2) { ectt_fail(\"a\", \"2\", \"x\", \"h.c\", 1u); } }\n"
    harness.write_text(
        harness.read_text(encoding="utf-8").replace(marker, marker + hand), encoding="utf-8", newline="\n"
    )
    code, out, err = _build_run(base)
    assert code == EXIT_SUCCESS, err + out
    assert set(_results(out)) == {"by_hand"} | {case["id"] for case in PASSING}
    # Regeneration keeps the hand-written test while the cases change.
    _generate_cases(base, [_add("tc.add.only", "5")])
    code, out, err = _build_run(base)
    assert code == EXIT_SUCCESS, err + out
    assert set(_results(out)) == {"by_hand", "tc.add.only"}


def test_a_harness_can_gain_and_lose_cases(base: Path) -> None:
    assert _generate(base)[0] == EXIT_SUCCESS
    plain = _harness(base).read_text(encoding="utf-8")
    _generate_cases(base, PASSING)  # plain stubs become programmable ones
    assert _build_run(base)[0] == EXIT_SUCCESS
    code, _, err = _generate(base)
    assert code == EXIT_SUCCESS, err
    assert _harness(base).read_text(encoding="utf-8") == plain


def test_an_edited_case_section_is_not_overwritten(base: Path) -> None:
    _generate_cases(base, PASSING)
    harness = _harness(base)
    edited = harness.read_text(encoding="utf-8").replace("(unsigned long long)(5)", "(unsigned long long)(7)")
    harness.write_text(edited, encoding="utf-8", newline="\n")
    code, _, err = _generate(base, "--test-cases", str(base / "calc.tests"))
    assert code == EXIT_TOOL_ERROR
    assert "edited outside its user regions" in err
    assert harness.read_text(encoding="utf-8") == edited


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("(unsigned long long)(5)", "(unsigned long long)(7)"),
        ("/* ectt:case-section sha256 ", "/* removed "),
        ("/* ectt:generated-cases end */", "/* ectt:generated-cases end */\nint added;"),
    ],
)
def test_edited_generated_cases_are_not_run(base: Path, old: str, new: str) -> None:
    _generate_cases(base, [_add("tc.add", "5")])
    assert _build_run(base)[0] == EXIT_SUCCESS
    harness = _harness(base)
    text = harness.read_text(encoding="utf-8")
    assert old in text
    harness.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    code, _, err = _build_run(base)
    assert code == EXIT_TOOL_ERROR
    assert "were edited" in err
    assert not (base / "build out" / "results.json").exists()


def test_cases_changed_after_generation_are_not_run(base: Path) -> None:
    _generate_cases(base, [_add("tc.add", "5")])
    assert _build_run(base)[0] == EXIT_SUCCESS
    _write_cases(base, [_add("tc.add", "6"), _add("tc.new", "5")])
    code, _, err = _build_run(base)
    assert code == EXIT_TOOL_ERROR
    assert "tc.add, tc.new" in err
    assert not (base / "build out" / "results.json").exists()
    code, _, err = _build_run(base, cases=False)
    assert code == EXIT_TOOL_ERROR
    assert "--test-cases" in err


def test_a_case_id_used_by_a_hand_written_test_is_refused(base: Path) -> None:
    _generate_cases(base, [_add("same", "5")])
    harness = _harness(base)
    marker = "/* ectt:user-region: test-cases begin */\n"
    harness.write_text(
        harness.read_text(encoding="utf-8").replace(marker, marker + "void ectt_test_same(void) {}\n"),
        encoding="utf-8",
        newline="\n",
    )
    code, _, err = _build_run(base)
    assert code == EXIT_TOOL_ERROR
    assert "same" in err


@pytest.mark.parametrize(
    ("change", "named"),
    [
        ({"expected": {"globals": {"calc_hidden": "1"}}}, "'calc_hidden', which is static"),
        ({"expected": {"globals": {"elsewhere": "1"}}}, "'elsewhere', which the unit does not define"),
        ({"expected": {"globals": {"calc_table": "1"}}}, "'calc_table' of type 'int[2]'"),
        ({"expected": {"globals": {"calc_cursor": "0"}}}, "'calc_cursor' of type 'int *'"),
        ({"expected": {"globals": {"calc_pair": "0"}}}, "'calc_pair' of type 'struct pair'"),
        ({"expected": {"globals": {"calc_pair.zz": "0"}}}, "'calc_pair.zz'"),
        ({"expected": {"globals": {"calc_table[2]": "0"}}}, "'calc_table[2]'"),
        ({"inputs": {"parameters": {"a": "1", "b": "2"}, "globals": {"calc_limit": "1"}}}, "const"),
        ({"inputs": {"parameters": {"a": "1", "b": "2"}, "globals": {"calc_total": "1; abort("}}}, "calc_total"),
        ({"inputs": {"parameters": {"a": "1", "b": "2"}, "globals": {"calc_total": "1.5"}}}, "calc_total"),
        ({"expected": {"globals": {"calc_total": '"x"'}}}, "quote"),
        ({"expected": {"globals": {"calc_gain": "1.0"}}}, "tolerance"),
        ({"expected": {"return": "5.5"}}, "5.5"),
        (
            {"expected": {"globals": {"calc_total": "1"}, "comparison": {"calc_total": {"absolute": "1"}}}},
            "tolerance",
        ),
        ({"expected": {"comparison": {"calc_gain": {"absolute": "1"}}}}, "comparison.calc_gain"),
        ({"expected": {"out_parameters": {"a": "1"}}}, "expected.out_parameters"),
        ({"expected": {"comparison": {"return": {"absolute": "1"}}}}, "without an expected result"),
        ({"expected": {"return": {"x": "1"}}}, "composite"),
        ({"expected": {"return": "1", "comparison": {"return": {"relative": "1"}}}}, "comparison.return"),
        ({"unit": "src/other.c"}, "src/other.c"),
        ({"function": "missing"}, "missing"),
        ({"inputs": {"parameters": {"a": "1"}}}, "missing ['b']"),
        ({"inputs": {"parameters": {"a": "1); abort(", "b": "2"}}}, "parameter 'a'"),
        ({"expected": {"return": '"x"'}}, "quote"),
        ({"stubs": {"not_stubbed": {"mode": "default"}}}, "not_stubbed"),
        ({"stubs": {"sensor_scale": {"mode": "fixed"}}}, "tc.bad"),
    ],
)
def test_what_cannot_be_rendered_is_refused_by_name(
    base: Path, change: dict[str, Any], named: str
) -> None:
    bad = _add("tc.bad", "5")
    bad.update(change)
    path = _write_cases(base, [bad])
    code, _, err = _generate(base, "--test-cases", str(path))
    assert code == EXIT_TOOL_ERROR
    assert named in err and "tc.bad" in err
    assert not _harness(base).exists()


def test_cases_without_stub_behaviour_use_the_plain_stubs(base: Path) -> None:
    summary = _generate_cases(base, [_add("tc.add", "5")])
    assert "calc/ectt_stubs.h" not in summary["written"]
    assert _build_run(base)[0] == EXIT_SUCCESS


POINTER_TYPES = """\
typedef unsigned char u8;
typedef enum { LOW, HIGH = 3 } level_e;
struct inner { int depth; };
typedef struct { int gain; u8 tab[2]; } Cfg;
struct Tag { struct inner in; const int fixed; float ratio; int *link; };
union Raw { u8 byte; unsigned word; };
typedef int *IntPtr;
"""

POINTER_PROTOTYPES = """\
int fill(const Cfg *cfg, u8 *buf, int len, int *out);
int is_null(const int *p);
void twice(IntPtr p);
int sum(int a[], int n);
void halve(float *value, double *wide);
void reverse(int a[3]);
int tagged(struct Tag *t, int n);
int raw(union Raw *r);
int pick(const level_e *levels, level_e *out);
int opaque(void *p, int **pp);
int plain(int x);
"""

POINTER_BODIES = """\
int fill(const Cfg *cfg, u8 *buf, int len, int *out)
{
    int i;
    for (i = 1; i < len; i++) { buf[i] = (u8)(buf[i] + buf[0] * cfg->gain); }
    *out = len;
    return 0;
}
int is_null(const int *p) { return p == 0; }
void twice(IntPtr p) { *p = *p * 2; }
int sum(int a[], int n) { int i, s = 0; for (i = 0; i < n; i++) { s += a[i]; } a[0] = s; return s; }
void halve(float *value, double *wide) { *wide = *value / 4.0; *value = *value / 2.0f; }
void reverse(int a[3]) { int t = a[0]; a[0] = a[2]; a[2] = t; }
int tagged(struct Tag *t, int n)
{
    int i, s = 0;
    for (i = 0; i < n; i++) { s += t[i].in.depth + t[i].fixed + (t[i].link != 0); t[i].ratio = 1.5f; }
    t[n - 1].in.depth = s;
    return s;
}
int raw(union Raw *r) { int was = (int)r->word; r->word = 7u; return was; }
int pick(const level_e *levels, level_e *out) { *out = levels[1]; return levels[0]; }
int opaque(void *p, int **pp) { return p == 0 && pp == 0; }
int plain(int x) { return x; }
"""


@pytest.fixture(params=["header", "no header"])
def pointers(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """An analysed unit of functions that take pointers, with and without a header of its own."""
    if request.param == "header":
        return _analysed(tmp_path, '#include "calc.h"\n' + POINTER_BODIES, POINTER_TYPES + POINTER_PROTOTYPES)
    return _analysed(tmp_path, POINTER_TYPES + POINTER_BODIES)


def _analysed(tmp_path: Path, unit: str, header: str | None = None) -> Path:
    root = tmp_path / "my project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.c").write_text(unit, encoding="utf-8")
    if header is not None:
        (root / "src" / "calc.h").write_text(header, encoding="utf-8")
    compdb = [{"directory": str(root), "file": "src/calc.c", "arguments": ["gcc", "-c", "src/calc.c"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    return tmp_path


def _pointer_case(
    case_id: str, function: str, parameters: dict[str, str], outputs: dict[str, str] | None = None, **expected: Any
) -> dict[str, Any]:
    return _case(
        case_id, function, inputs={"parameters": parameters}, expected={"out_parameters": outputs or {}, **expected}
    )


def _run_pointer_cases(base: Path, cases: list[dict[str, Any]], *extra: str) -> dict[str, dict[str, Any]]:
    path = _write_cases(base, cases)
    code, _, err = _generate(base, "--test-cases", str(path), *extra, stubs=False)
    assert code == EXIT_SUCCESS, err
    _code, out, err = _build_run(base)
    assert out, err
    return _results(out)


FILL = {"cfg": "[1]", "cfg[0].gain": "5", "buf": "[8]", "buf[0]": "1", "len": "8", "out": "[1]"}


def test_pointer_parameters_point_to_the_elements_given(pointers: Path) -> None:
    """verifies: TOOL-TCD-040, TOOL-TCD-050 - every kind of pointer a case can give elements to (#572)."""
    cases = [
        _pointer_case("fill", "fill", FILL, {"buf[1]": "5", "buf[7]": "5", "out[0]": "8"}, **{"return": "0"}),
        _pointer_case("out.plain", "fill", FILL, {"out": "8"}),
        # A zeroed element, and a count with nothing given at all.
        _pointer_case("zero", "fill", {**FILL, "cfg[0].gain": "0"}, {"buf[1]": "0"}),
        _pointer_case("empty", "fill", {"cfg": "[2]", "buf": "[1024]", "len": "2", "out": "[1]"}, {"buf[1]": "0"}),
        _pointer_case("null", "is_null", {"p": "NULL"}, **{"return": "1"}),
        _pointer_case("not.null", "is_null", {"p": "[1]"}, **{"return": "0"}),
        _pointer_case("typedef", "twice", {"p": " [ 1 ] ", "p[0]": "-4"}, {"p[0]": "-8"}),
        _pointer_case("incomplete", "sum", {"a": "[3]", "a[0]": "1", "a[2]": "4", "n": "3"}, {"a[0]": "5"}),
        _pointer_case("sized", "reverse", {"a[0]": "1", "a[2]": "3"}, {"a[0]": "3", "a[1]": "0", "a[2]": "1"}),
        _pointer_case(
            "float", "halve", {"value": "[1]", "value[0]": "3.0f", "wide": "[1]"}, {"value[0]": "1.5", "wide": "0.75"},
            comparison={"value[0]": {"absolute": "0.001"}, "wide": {"absolute": "0.001"}},
        ),
        _pointer_case(
            "tagged", "tagged",
            {"t": "[2]", "t[0].in.depth": "2", "t[1].fixed": "4", "t[1].link": "NULL", "n": "2"},
            {"t[1].in.depth": "6", "t[0].ratio": "1.5"},
            comparison={"t[0].ratio": {"absolute": "0.01"}}, **{"return": "6"},
        ),
        _pointer_case("tagged.empty", "tagged", {"t": "[1]", "n": "1"}, {"t[0].in.depth": "0"}),
        _pointer_case("union", "raw", {"r": "[1]", "r[0].word": "9"}, {"r[0].word": "7"}, **{"return": "9"}),
        _pointer_case("union.empty", "raw", {"r": "[1]"}, **{"return": "0"}),
        _pointer_case("enum", "pick", {"levels": "[2]", "levels[1]": "HIGH", "out": "[1]"}, {"out": "HIGH"}),
        _pointer_case("opaque", "opaque", {"p": "0", "pp": "0"}, **{"return": "1"}),
    ]
    results = _run_pointer_cases(pointers, cases)
    assert {name: (r["outcome"], r.get("failures")) for name, r in results.items()} == {c["id"]: ("pass", None) for c in cases}
    # As strict as a project may build it, a count with no elements included.
    done = subprocess.run(
        ["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", str(pointers / "my project"),
         "-fsyntax-only", str(_harness(pointers))],
        capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr


def test_wrong_outputs_fail_with_the_expected_and_the_actual_value(pointers: Path) -> None:
    """verifies: TOOL-TCD-040, TOOL-TCD-050 - a failed output names its path (#572)."""
    results = _run_pointer_cases(
        pointers,
        [
            _pointer_case("fill", "fill", FILL, {"buf[1]": "5", "buf[3]": "6", "out[0]": "9"}),
            _pointer_case("plain", "fill", FILL, {"out": "-8"}),
            _pointer_case(
                "float", "halve", {"value": "[1]", "value[0]": "3.0f", "wide": "[1]"}, {"value": "2.5"},
                comparison={"value": {"absolute": "0.5"}},
            ),
            _pointer_case("narrow", "fill", {**FILL, "buf[0]": "300"}),
        ],
    )
    assert {
        name: [(f["assertion"], f["expected"], f["actual"]) for f in r["failures"]] for name, r in results.items()
    } == {
        "fill": [("param.buf[3]", "6", "5"), ("param.out[0]", "9", "8")],
        "plain": [("param.out[0]", "-8", "8")],
        "float": [("param.value[0]", "2.5", "1.5")],
        "narrow": [("param_init.buf[0]", "300", "44")],
    }


@pytest.mark.parametrize(
    ("function", "parameters", "outputs", "comparison", "named"),
    [
        ("fill", {**FILL, "buf": None}, {}, {}, "'buf', which has elements but no element count"),
        ("fill", {**FILL, "out": None}, {"out[0]": "1"}, {}, "'out', which has elements but no element count"),
        ("fill", {**FILL, "buf": "[1025]"}, {}, {}, "1025 elements; the most is 1024"),
        ("fill", {**FILL, "buf": "[0]"}, {}, {}, "'[0]', which is no element count"),
        ("fill", {**FILL, "len": "[8]"}, {}, {}, "'len', which is given as '[8]', but is no pointer"),
        ("reverse", {"a": "[3]"}, {}, {}, "'a', which is given as '[3]', but is no pointer"),
        ("opaque", {"p": "[1]", "pp": "0"}, {}, {}, "'p', which is given as '[1]', but is no pointer"),
        ("fill", {**FILL, "buf[8]": "1"}, {}, {}, "'buf[8]' is no member or element"),
        ("fill", {**FILL, "buf": "0"}, {}, {}, "unknown ['buf[0]']"),
        ("fill", FILL, {"buf[8]": "1"}, {}, "'buf[8]', which is beyond the 8 element(s)"),
        ("reverse", {"a[0]": "1"}, {"a[3]": "1"}, {}, "'a[3]', which is beyond the 3 element(s)"),
        ("fill", FILL, {"cfg[0].gain": "5"}, {}, "'cfg[0].gain', which points to const"),
        ("is_null", {"p": "0"}, {"p": "5"}, {}, "'p', which points to const"),
        ("twice", {"p": "0"}, {"p[0]": "5"}, {}, "'p[0]', which belongs to a parameter given as a C expression"),
        ("reverse", {"a": "0"}, {"a[0]": "5"}, {}, "'a[0]', which belongs to a parameter given as a C expression"),
        ("fill", FILL, {"missing[0]": "5"}, {}, "'missing[0]', which is no parameter of 'fill'"),
        ("fill", FILL, {"out": "8", "out[0]": "8"}, {}, "'out', which is the same value as 'out[0]'"),
        ("fill", FILL, {"len": "8"}, {}, "'len', which is no array or pointer"),
        ("opaque", {"p": "0", "pp": "0"}, {"pp[0]": "0"}, {}, "'pp[0]', which is no array or pointer"),
        ("tagged", {"t": "[1]", "n": "1"}, {"t": "0"}, {}, "'t', which is of type 'struct Tag', not a scalar"),
        ("tagged", {"t": "[1]", "n": "1"}, {"t[0].link": "0"}, {}, "'t[0].link', which is of type 'pointer'"),
        ("tagged", {"t": "[1]", "n": "1"}, {"t[0].zz": "0"}, {}, "'t[0].zz', which is no member"),
        ("raw", {"r": "[1]"}, {"r[0].byte": "7", "r[0].word": "7"}, {}, "two members of the union 'r[0]'"),
        ("halve", {"value": "[1]", "wide": "[1]"}, {"value": "0"}, {}, "tolerance"),
        ("fill", FILL, {"out": "8"}, {"out": {"absolute": "1"}}, "tolerance"),
        ("fill", FILL, {"out": "8"}, {"buf[0]": {"absolute": "1"}}, "comparison.buf[0]"),
        ("fill", FILL, {"out": '"8"'}, {}, "quote"),
    ],
)
def test_pointer_values_that_cannot_be_used_are_refused_by_name(
    tmp_path: Path, function: str, parameters: dict[str, str | None], outputs: dict[str, str],
    comparison: dict[str, dict[str, str]], named: str,
) -> None:
    """verifies: TOOL-TCD-040, TOOL-TCD-050 - nothing is sized by guess or left unchecked (#572)."""
    base = _analysed(tmp_path, POINTER_TYPES + POINTER_BODIES)
    given = {name: value for name, value in parameters.items() if value is not None}
    path = _write_cases(base, [_pointer_case("tc.bad", function, given, outputs, comparison=comparison)])
    code, _, err = _generate(base, "--test-cases", str(path), stubs=False)
    assert code == EXIT_TOOL_ERROR
    assert named in err and "tc.bad" in err
    assert not _harness(base).exists()


def test_a_tolerance_naming_a_global_and_a_parameter_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-TCD-050 - a loose tolerance for one must not pass the other (#572)."""
    base = _analysed(tmp_path, "double level;\nvoid half(double *level) { *level /= 2.0; }\n")
    case = _pointer_case(
        "tc.both", "half", {"level": "[1]", "level[0]": "4.0"}, {"level": "2.0"},
        globals={"level": "0.0"}, comparison={"level": {"absolute": "0.5"}},
    )
    code, _, err = _generate(base, "--test-cases", str(_write_cases(base, [case])), stubs=False)
    assert code == EXIT_TOOL_ERROR
    assert "expected.comparison.level, which names both a global and a parameter" in err
    assert not _harness(base).exists()


def test_every_refused_pointer_value_is_reported_at_once(tmp_path: Path) -> None:
    """verifies: TOOL-TCD-040 - the refusals of all cases are gathered (#572)."""
    base = _analysed(tmp_path, POINTER_TYPES + POINTER_BODIES)
    path = _write_cases(
        base,
        [
            _pointer_case("tc.one", "fill", {**FILL, "buf": "[2000]"}, {"buf[1]": "1", "out[4]": "1", "no": "1"}),
            _pointer_case("tc.two", "twice", {"p[0]": "1"}),
        ],
    )
    code, _, err = _generate(base, "--test-cases", str(path), stubs=False)
    assert code == EXIT_TOOL_ERROR
    assert all(text in err for text in ("2000 elements", "'out[4]'", "'no'", "case 'tc.two' uses inputs.parameters 'p'"))
    assert "'buf[1]'" not in err  # its count is what is wrong


def test_a_headerless_harness_defines_the_struct_only_while_a_case_needs_it(tmp_path: Path) -> None:
    """verifies: TOOL-TCD-040, TOOL-HAR-040 - the definition follows the cases on regeneration (#572)."""
    base = _analysed(tmp_path, POINTER_TYPES + POINTER_BODIES)
    plain = _pointer_case("plain", "plain", {"x": "4"}, **{"return": "4"})
    _run_pointer_cases(base, [plain])
    before = _harness(base).read_text(encoding="utf-8")
    assert "struct Tag {" not in before
    tagged = _pointer_case("tagged", "tagged", {"t": "[1]", "n": "1"}, {"t[0].in.depth": "0"})
    results = _run_pointer_cases(base, [plain, tagged])
    assert {r["outcome"] for r in results.values()} == {"pass"}
    assert _harness(base).read_text(encoding="utf-8").count("struct Tag {") == 1
    _run_pointer_cases(base, [plain])
    assert _harness(base).read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    ("argument", "parameter", "extra"),
    [
        ("*t", "struct Tag", ()),
        ("t->in", "struct inner", ()),
        ("t", "const struct Tag *", ()),
        ("t", "const struct Tag *", ("--headers", '["src/types.h"]')),
    ],
)
def test_programmed_stubs_and_a_local_struct_are_defined_once(
    tmp_path: Path, argument: str, parameter: str, extra: tuple[str, ...]
) -> None:
    """verifies: TOOL-TCD-040, TOOL-STB-030 - ectt_stubs.h may define the struct, or a member of it (#572)."""
    types = "#ifndef TYPES_H\n#define TYPES_H\nstruct inner { int depth; };\nstruct Tag { struct inner in; int n; };\n#endif\n"
    unit = f"void hal_set({parameter} v);\nint use(struct Tag *t) {{ hal_set({argument}); t->n = 2; return t->in.depth; }}\n"
    base = _analysed(tmp_path, types + unit)
    (base / "my project" / "src" / "types.h").write_text(types, encoding="utf-8")
    case = _pointer_case("use", "use", {"t": "[1]", "t[0].in.depth": "3"}, {"t[0].n": "2"}, **{"return": "3"})
    case["stubs"] = {"hal_set": {"mode": "default", "expect_calls": "1"}}
    stubs = json.dumps([{"name": "hal_set", "return_type": "void", "parameters": [[parameter, "v"]]}])
    results = _run_pointer_cases(base, [case], "--stubs", stubs, *extra)
    assert results["use"]["outcome"] == "pass", results
