# implements: TOOL-PAR-080
"""``generate-harness --expose-statics`` then ``build-run``: a static function is tested for real.

Nothing is faked: the real commands run over a real C project and host GCC.
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TEST_FAILURE

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")

UNIT = """\
static int twice(int x) { return x * 2; }
int run_twice(int x) { return twice(x) + 1; }
"""

PASSING = """\
void ectt_test_static_twice(void)
{
    if (twice(21) != 42) {
        ectt_fail("twice", "42", ectt_number_token((unsigned long)twice(21)), "t.c", 1u);
    }
}
void ectt_test_public_still_works(void)
{
    if (run_twice(4) != 9) {
        ectt_fail("run_twice", "9", ectt_number_token((unsigned long)run_twice(4)), "t.c", 2u);
    }
}
"""

FAILING = """\
void ectt_test_static_wrong(void)
{
    if (twice(2) != 5) {
        ectt_fail("twice", "5", ectt_number_token((unsigned long)twice(2)), "t.c", 3u);
    }
}
"""

_END = "/* ectt:user-region: test-cases end */"


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _project(tmp_path: Path, *, expose: bool) -> Path:
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "calc.c").write_text(UNIT, encoding="utf-8")
    compdb = [{"directory": str(root), "file": "src/calc.c", "arguments": ["gcc", "-c", "src/calc.c"]}]
    (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
    code, _, err = _cli(
        "analyze", "--compdb", str(tmp_path / "compile_commands.json"), "--root", str(root),
        "--output", str(tmp_path / "ana"), "--system-headers-from", "gcc",
    )
    assert code == EXIT_SUCCESS, err
    args = [
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"),
    ]
    code, _, err = _cli(*args, *(["--expose-statics"] if expose else []))
    assert code == EXIT_SUCCESS, err
    return root


def _add_tests(tmp_path: Path, text: str) -> None:
    harness = tmp_path / "gen" / "calc" / "harness.c"
    harness.write_text(harness.read_text(encoding="utf-8").replace(_END, text + _END, 1), encoding="utf-8")


def _build_run(tmp_path: Path, root: Path) -> tuple[int, dict]:
    code, out, err = _cli(
        "build-run", "--root", str(root), "--unit", "src/calc.c", "--harness", str(tmp_path / "gen" / "calc"),
        "--output", str(tmp_path / "build"),
    )
    return code, json.loads(out) if out.strip() else {"stderr": err}


def test_a_static_function_is_called_by_a_real_test(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-080 - the test calls a static function; build-run does not link the unit twice."""
    root = _project(tmp_path, expose=True)
    _add_tests(tmp_path, PASSING)
    harness = (tmp_path / "gen" / "calc" / "harness.c").read_text(encoding="utf-8")
    assert '#include "src/calc.c"' in harness
    assert "ectt:exposes-static: int twice(int x)" in harness
    code, report = _build_run(tmp_path, root)
    assert code == EXIT_SUCCESS, report
    assert report["outcome"] == "pass"
    names = {entry["test_id"] for entry in report["result_set"]["results"]}
    assert {"static_twice", "public_still_works"} <= names


def test_a_failing_static_test_is_reported_as_a_failure(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-080 - a wrong expectation on a static function fails the run."""
    root = _project(tmp_path, expose=True)
    _add_tests(tmp_path, FAILING)
    code, report = _build_run(tmp_path, root)
    assert code == EXIT_TEST_FAILURE, report
    assert report["outcome"] == "failed"


def test_without_the_flag_a_static_function_is_not_reachable(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-080 - the default harness is unchanged and cannot see the static function."""
    root = _project(tmp_path, expose=False)
    harness = (tmp_path / "gen" / "calc" / "harness.c").read_text(encoding="utf-8")
    assert '#include "src/calc.c"' not in harness
    assert "ectt:exposes-static" not in harness
    _add_tests(tmp_path, PASSING)
    code, report = _build_run(tmp_path, root)
    assert code != EXIT_SUCCESS
    assert report["outcome"] == "build_failed"


def test_switching_the_option_on_an_existing_harness_is_refused(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-080 - the include line is generator text; changing it is not a silent overwrite."""
    _project(tmp_path, expose=False)
    code, _, err = _cli(
        "generate-harness", "--analysis", str(tmp_path / "ana" / "analysis.json"),
        "--unit", "src/calc.c", "--output", str(tmp_path / "gen"), "--expose-statics",
    )
    assert code != EXIT_SUCCESS
    assert "refusing to overwrite" in err or "conflict" in err
