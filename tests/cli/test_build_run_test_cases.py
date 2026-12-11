# verifies: TOOL-TCD-020, TOOL-TCD-040, TOOL-EXE-010, TOOL-EXE-020
"""``.tests`` cases end to end: analyze, generate-harness, host GCC, run (issue #434).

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
extern int calc_total;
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
    edited = harness.read_text(encoding="utf-8").replace("(long)(5)", "(long)(7)")
    harness.write_text(edited, encoding="utf-8", newline="\n")
    code, _, err = _generate(base, "--test-cases", str(base / "calc.tests"))
    assert code == EXIT_TOOL_ERROR
    assert "edited outside its user regions" in err
    assert harness.read_text(encoding="utf-8") == edited


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("(long)(5)", "(long)(7)"),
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
        ({"inputs": {"parameters": {"a": "1", "b": "2"}, "globals": {"calc_total": "1"}}}, "inputs.globals"),
        ({"expected": {"globals": {"calc_total": "1"}}}, "expected.globals"),
        ({"expected": {"out_parameters": {"a": "1"}}}, "expected.out_parameters"),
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
