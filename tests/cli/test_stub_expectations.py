# verifies: TOOL-STB-050, TOOL-STB-060, TOOL-TCD-040
"""Argument checks and call order end to end: real libclang, generate-harness, host GCC (issue #135)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE, EXIT_TOOL_ERROR
from tests.cli.stub_project import UNIT, analyzed, cli

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

HEADER = """\
#ifndef DEP_H
#define DEP_H
#include <stdint.h>
struct pair { int a; int b; };
extern struct pair zero_pair;
extern struct pair pairs[2];
extern struct pair *pair_ptr;
struct holder { struct pair origin; };
extern struct holder held;
extern struct holder *held_ptr;
int get_value(int key);
void put(uint8_t level, unsigned long big);
void open_it(void);
void close_it(void);
struct pair make_pair(int k);
void use(const char *name, struct pair p, float gain);
#endif
"""

CODE = """\
#include "dep.h"
struct pair zero_pair;
struct pair pairs[2] = {{10, 0}, {11, 0}};
struct pair *pair_ptr = &pairs[1];
struct holder held = {{12, 0}};
struct holder *held_ptr = &held;
int calc(int a) { return get_value(a) + get_value(a + 1); }
void seq(int a) { open_it(); (void)get_value(a); close_it(); }
void many(int n) { int i; for (i = 0; i < n; i++) { (void)get_value(i); } }
void level(int a) { put((uint8_t)a, 4000000000ul); }
void idle(void) {}
int paired(int a) { use("x", make_pair(a), 1.0f); return make_pair(a).a; }
"""

UNIT_HEADER = """\
#include "dep.h"
int calc(int a);
void seq(int a);
void many(int n);
void level(int a);
void idle(void);
int paired(int a);
"""


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    base = tmp_path_factory.mktemp("expectations")
    # The unit's own header: without one the harness and the stubs would both declare the structs.
    (analyzed(base, CODE, HEADER) / "src" / "calc.h").write_text(UNIT_HEADER, encoding="utf-8")
    return base


def _case(
    case_id: str,
    function: str,
    stubs: dict[str, Any] | None = None,
    order: list[str] | None = None,
    **parameters: str,
) -> dict[str, Any]:
    return {
        "id": case_id,
        "unit": UNIT,
        "function": function,
        "inputs": {"parameters": parameters},
        "expected": {"call_order": order} if order else {},
        "stubs": stubs or {},
    }


def _args(**expected: list[str]) -> dict[str, Any]:
    return {"mode": "default", "expect_args": expected}


def _generate(project: Path, out: Path, cases: list[dict[str, Any]]) -> tuple[int, str]:
    out.mkdir(parents=True, exist_ok=True)
    tests = out / "calc.tests"
    tests.write_text(json.dumps({"schema_version": "1", "test_cases": cases}) + "\n", encoding="utf-8")
    code, _stdout, err = cli(
        "generate-harness", "--analysis", str(project / "ana" / "analysis.json"), "--unit", UNIT,
        "--output", str(out / "gen"), "--stubs", "auto", "--test-cases", str(tests),
    )
    return code, err


def _build_run(project: Path, out: Path) -> tuple[int, dict[str, list[tuple[str, str, str]]]]:
    code, stdout, err = cli(
        "build-run", "--root", str(project / "proj with space"), "--unit", UNIT,
        "--harness", str(out / "gen" / "calc"), "--output", str(out / "build"),
        "--test-cases", str(out / "calc.tests"),
    )
    assert code in (EXIT_SUCCESS, EXIT_TEST_FAILURE), err + stdout
    results = json.loads(stdout)["result_set"]["results"]
    return code, {
        r["test_id"]: [(f["assertion"], f["expected"], f["actual"]) for f in r.get("failures", [])]
        for r in results
    }


def _run_whole(out: Path) -> list[str]:
    """The built executable without a selection: every test in one process, sharing the stubs' state."""
    (executable,) = (p for p in (out / "build").rglob("ectt_tests*") if p.suffix in ("", ".exe"))
    whole = subprocess.run([str(executable)], capture_output=True, text=True, timeout=60, check=False)
    return [line for line in whole.stdout.splitlines() if line.startswith(("RESULT", "FAILURE"))]


def _run(project: Path, out: Path, cases: list[dict[str, Any]]) -> dict[str, list[tuple[str, str, str]]]:
    code, err = _generate(project, out, cases)
    assert code == EXIT_SUCCESS, err
    return _build_run(project, out)[1]


def test_argument_values_are_checked_per_call(project: Path, tmp_path: Path) -> None:
    failures = _run(project, tmp_path, [
        _case("a.right", "calc", {"get_value": _args(key=["5", "6"])}, a="5"),
        _case("a.second_only", "calc", {"get_value": _args(key=["", "6"])}, a="5"),
        _case("a.wrong", "calc", {"get_value": _args(key=["5", "9"])}, a="5"),
        _case("a.missing", "calc", {"get_value": _args(key=["5", "6", "7"])}, a="5"),
        _case("a.stdint", "level", {"put": _args(level=["200"], big=["4000000000u"])}, a="200"),
        _case("a.sign", "level", {"put": _args(level=["-56"])}, a="200"),
    ])

    assert failures == {
        "a.right": [],
        "a.second_only": [],
        "a.wrong": [("get_value_call2_key", "9", "6")],
        "a.missing": [("get_value_call3_key", "7", "not-called")],
        "a.stdint": [],
        "a.sign": [("put_call1_level", "-56", "200")],
    }


def test_a_call_an_earlier_case_made_does_not_satisfy_a_check(project: Path, tmp_path: Path) -> None:
    check = {"get_value": _args(key=["5"])}

    failures = _run(project, tmp_path, [
        _case("b.1", "calc", check, a="5"),
        _case("b.2", "idle", check),
        _case("b.3", "seq", order=["open_it", "get_value", "close_it"], a="1"),
        _case("b.4", "idle", order=["open_it", "get_value", "close_it"]),
    ])

    assert failures == {
        "b.1": [],
        "b.2": [("get_value_call1_key", "5", "not-called")],
        "b.3": [],
        "b.4": [("stub_call_order", "open_it,get_value,close_it", "0")],
    }
    # build-run gives each case its own process; only here does the earlier call still sit in the journal.
    assert _run_whole(tmp_path) == [
        "RESULT b.1 pass",
        "FAILURE b.2 get_value_call1_key 5 not-called ectt-generated 1",
        "RESULT b.2 fail",
        "RESULT b.3 pass",
        "FAILURE b.4 stub_call_order open_it,get_value,close_it 0 ectt-generated 1",
        "RESULT b.4 fail",
    ]


def test_a_call_the_journal_could_not_keep_never_passes(project: Path, tmp_path: Path) -> None:
    # The journal holds 16 calls; reading entry 17 gives entry 1's value, 0.
    failures = _run(project, tmp_path, [
        _case("j.kept", "many", {"get_value": _args(key=[""] * 15 + ["15"])}, n="17"),
        _case("j.past", "many", {"get_value": _args(key=[""] * 16 + ["0"])}, n="17"),
        _case("j.order", "many", order=["get_value"] * 65, n="65"),
    ])

    assert failures == {
        "j.kept": [],
        "j.past": [("get_value_call17_key", "0", "not-recorded")],
        "j.order": [("stub_call_order", ",".join(["get_value"] * 65), "not-recorded")],
    }


def test_call_order_across_stubs_is_the_exact_sequence(project: Path, tmp_path: Path) -> None:
    failures = _run(project, tmp_path, [
        _case("o.right", "seq", order=["open_it", "get_value", "close_it"], a="1"),
        _case("o.swapped", "seq", order=["close_it", "get_value", "open_it"], a="1"),
        _case("o.short", "seq", order=["open_it", "close_it"], a="1"),
    ])

    assert failures == {
        "o.right": [],
        "o.swapped": [("stub_call_order", "close_it,get_value,open_it", "other-order")],
        "o.short": [("stub_call_order", "open_it,close_it", "3")],
    }


def test_calls_of_a_hand_written_test_are_not_in_the_first_cases_order(project: Path, tmp_path: Path) -> None:
    code, err = _generate(project, tmp_path, [_case("h.1", "seq", order=["open_it", "get_value", "close_it"], a="1")])
    assert code == EXIT_SUCCESS, err
    harness = tmp_path / "gen" / "calc" / "harness.c"
    begin = "/* ectt:user-region: test-cases begin */\n"
    text = harness.read_text(encoding="utf-8")
    harness.write_text(
        text.replace(begin, begin + "void seq(int a);\nvoid ectt_test_warm(void) { seq(3); }\n"), encoding="utf-8"
    )

    assert _build_run(project, tmp_path) == (EXIT_SUCCESS, {"warm": [], "h.1": []})
    assert _run_whole(tmp_path) == ["RESULT warm pass", "RESULT h.1 pass"]


@pytest.mark.parametrize(
    "case, why",
    [
        (_case("r.1", "calc", {"get_value": _args(nothing=["1"])}, a="1"), "no parameter 'nothing'"),
        (_case("r.2", "paired", {"use": _args(name=["1"])}, a="1"), "cannot be compared by value"),
        (_case("r.3", "paired", {"use": _args(p=["1"])}, a="1"), "cannot be compared by value"),
        (_case("r.4", "paired", {"use": _args(gain=["1"])}, a="1"), "tolerance"),
        (_case("r.5", "calc", {"get_value": _args(key=["1); abort(("])}, a="1"), "not a plain C value"),
        (_case("r.6", "calc", {"get_value": _args(key=['"1"'])}, a="1"), "quote or backslash"),
        (_case("r.7", "calc", {"get_value": _args(key=["1.5"])}, a="1"), "floating value"),
        (_case("r.8", "calc", order=["nobody"], a="1"), "not in the stub set"),
        (_case("r.9", "paired", {"make_pair": {"mode": "fixed", "returns": ["0"]}}, a="1"), "struct or union"),
        (_case("r.10", "paired", {"make_pair": {"mode": "sequence", "returns": ["0", "0"]}}, a="1"), "struct or union"),
    ],
)
def test_what_cannot_be_generated_is_refused_and_nothing_is_written(
    project: Path, tmp_path: Path, case: dict[str, Any], why: str
) -> None:
    code, err = _generate(project, tmp_path, [case])

    assert code == EXIT_TOOL_ERROR and why in err, err
    assert not (tmp_path / "gen" / "calc" / "harness.c").exists()


def test_a_struct_return_given_as_any_object_expression_still_builds(project: Path, tmp_path: Path) -> None:
    values = {"zero_pair": "0", "(zero_pair)": "0", "pairs[0]": "10", "*pair_ptr": "11", "held.origin": "12", "held_ptr->origin": "12"}
    cases = [
        {
            **_case(f"s.{index}", "paired", {"make_pair": {"mode": "fixed", "returns": [value]}}, a="1"),
            "expected": {"return": member},
        }
        for index, (value, member) in enumerate(values.items())
    ]

    assert _run(project, tmp_path, cases) == {case["id"]: [] for case in cases}
