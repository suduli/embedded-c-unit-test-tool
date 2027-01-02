# verifies: TOOL-TCD-020, TOOL-TCD-040, TOOL-EXE-010, TOOL-EXE-020, TOOL-HAR-040
"""``.tests`` cases end to end: analyze, generate-harness, host GCC, run (issues #434, #436).

Nothing is faked: the cases are a real ``.tests`` file and the harness and
programmable stubs are compiled with the host GCC.
"""

from __future__ import annotations

import io
import json
import shutil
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
