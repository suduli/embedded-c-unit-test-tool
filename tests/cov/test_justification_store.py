# implements: TOOL-COV-140, TOOL-COV-150, TOOL-UIX-290
"""Recording a coverage-by-analysis justification: the project store and ``justification-add``.

The end-to-end tests run the real commands over a real C unit built with the host GCC, and read the
real outputs back: ``coverage-annotate``, ``project-tree`` and the HTML report of ``coverage-run``.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ectt.bld.hostbuild import argument_files, kept_lines
from ectt.cli.build_run import _portable
from ectt.cli.dispatch import run
from ectt.cov.errors import CoverageError
from ectt.cov.justification import Justification, compute_source_digest
from ectt.cov.justification_store import STORE, add_justification, load_justifications
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.errors import CommentPreservationError
from ectt.prj.project import Project
from ectt.rep.tree import unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

UNIT = "src/calc.c"
SIGN = """\
int sign(int a)
{
    if (a < 0) {
        return -1;
    }
    return 1;
}
"""
BOTH = """\
int both(int a, int b)
{
    if (a > 0 && b > 0) {
        return 1;
    }
    return 0;
}
"""


def _gcc_major() -> int:
    if shutil.which("gcc") is None or shutil.which("gcov") is None:
        return 0
    version = subprocess.run(["gcc", "-dumpversion"], capture_output=True, text=True, check=False).stdout
    return int(version.split(".")[0] or 0)


needs_gcc = pytest.mark.skipif(not _gcc_major(), reason="needs gcc and gcov")
needs_gcc14 = pytest.mark.skipif(_gcc_major() < 14, reason="needs GCC 14 (-fcondition-coverage)")


def _record(**overrides: Any) -> Justification:
    values: dict[str, Any] = {
        "id": "J-1", "file": UNIT, "start_line": 4, "end_line": 4, "author": "A. Reviewer",
        "date": "2026-12-25", "rationale": "unreachable: the caller checks the sign\nsee the safety case",
        "source_digest": compute_source_digest(SIGN),
    }
    values.update(overrides)
    return Justification(**values)


def _plain_project(tmp_path: Path) -> Project:
    (tmp_path / "src").mkdir(parents=True)
    (tmp_path / UNIT).write_text(SIGN, encoding="utf-8", newline="\n")
    return Project.create(tmp_path, name="Demo")


# -- the store -------------------------------------------------------------------


def test_a_project_without_a_store_has_no_justifications(tmp_path: Path) -> None:
    project = _plain_project(tmp_path)

    assert load_justifications(project) == ()
    assert not (tmp_path / STORE).exists()


def test_a_record_is_read_back_as_written_with_lf_line_ends(tmp_path: Path) -> None:
    project = _plain_project(tmp_path)
    line = _record()
    condition = _record(id="J-2", expression="a > 0 && b > 0", condition=1, function="both")

    add_justification(project, line)
    add_justification(project, condition)

    assert load_justifications(project) == (line, condition)
    assert b"\r" not in (tmp_path / STORE).read_bytes()


def test_a_rationale_that_looks_like_yaml_survives_and_does_not_block_the_next_record(tmp_path: Path) -> None:
    """A ``#`` in the text is not a comment in the file: the store stays writable."""
    project = _plain_project(tmp_path)
    awkward = (
        'see #142: x # y, "quoted" \'single\' C:\\path é - { [ & * ! | > % @ `\n\n# not a comment\n'
        + "a very long sentence " * 20
        + "\n\tend # of it"
    )
    first = _record(rationale=awkward, author="# A: B")
    second = _record(id="J-2", rationale="#")

    add_justification(project, first)
    add_justification(project, second)
    add_justification(project, _record(id="J-3"))

    assert load_justifications(project)[:2] == (first, second)


def test_the_same_record_twice_is_refused_and_the_store_is_unchanged(tmp_path: Path) -> None:
    project = _plain_project(tmp_path)
    add_justification(project, _record())
    before = (tmp_path / STORE).read_bytes()

    with pytest.raises(CoverageError) as refused:
        add_justification(project, _record(rationale="again"))

    assert refused.value.reason == "already_justified"
    assert (tmp_path / STORE).read_bytes() == before


_GOOD = (
    'schema_version: "1"\njustifications:\n- id: "J-1"\n  file: "src/calc.c"\n  start_line: "4"\n  end_line: "4"\n'
    '  author: "a"\n  date: "2026-12-25"\n  rationale: "r"\n  source_digest: "' + "0" * 64 + '"\n'
)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not a mapping\n",
        'schema_version: "1"\n',
        'schema_version: "2"\njustifications: []\n',
        'schema_version: "1"\njustifications: "none"\n',
        'schema_version: "1"\njustifications: []\nother: "x"\n',
        _GOOD.replace('  author: "a"\n', ""),
        _GOOD.replace('  author: "a"\n', '  author: "a"\n  extra: "x"\n'),
        _GOOD.replace('start_line: "4"', 'start_line: "four"'),
        _GOOD.replace('start_line: "4"', 'start_line: "-4"'),
        _GOOD.replace('"2026-12-25"', '"2026-13-45"'),
        _GOOD.replace('"src/calc.c"', '"../outside.c"'),
        _GOOD + _GOOD.split("justifications:\n")[1],
        _GOOD + "  - {",
    ],
    ids=[
        "empty", "scalar", "no-list", "newer", "not-a-list", "unknown-key", "missing-field", "unknown-field",
        "word-line", "negative-line", "no-such-date", "outside-the-project", "duplicate-id", "bad-yaml",
    ],
)
def test_a_malformed_store_is_an_error_and_is_left_as_it_is(tmp_path: Path, text: str) -> None:
    """verifies: TOOL-COV-150 - a damaged store is never read as an empty one, and never overwritten."""
    project = _plain_project(tmp_path)
    (tmp_path / "coverage").mkdir()
    (tmp_path / STORE).write_text(text, encoding="utf-8", newline="\n")
    before = (tmp_path / STORE).read_bytes()

    with pytest.raises(Exception) as loading:
        load_justifications(project)
    with pytest.raises(Exception):  # noqa: B017 - whatever refused to read it refuses to add to it
        add_justification(project, _record(id="J-9"))

    from ectt.core.errors import EcttError

    assert isinstance(loading.value, EcttError)
    assert (tmp_path / STORE).read_bytes() == before


def test_the_good_store_of_the_cases_above_loads(tmp_path: Path) -> None:
    project = _plain_project(tmp_path)
    (tmp_path / "coverage").mkdir()
    (tmp_path / STORE).write_text(_GOOD, encoding="utf-8", newline="\n")

    assert [j.id for j in load_justifications(project)] == ["J-1"]


def test_a_write_that_fails_leaves_the_old_store_and_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _plain_project(tmp_path)
    add_justification(project, _record())
    before = (tmp_path / STORE).read_bytes()

    def fail(source: object, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        add_justification(project, _record(id="J-2"))

    assert (tmp_path / STORE).read_bytes() == before
    assert [p.name for p in (tmp_path / "coverage").iterdir()] == ["justifications.yaml"]


def test_a_comment_in_the_store_is_not_silently_lost(tmp_path: Path) -> None:
    project = _plain_project(tmp_path)
    add_justification(project, _record())
    store = tmp_path / STORE
    store.write_text("# reviewed by the safety team\n" + store.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(CommentPreservationError):
        add_justification(project, _record(id="J-2"))


# -- end to end ------------------------------------------------------------------


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _ok(*argv: str) -> Any:
    code, out, err = _cli(*argv)
    assert code == 0, err + out
    return json.loads(out) if out.strip().startswith("{") else out


class _Made:
    """A project whose path has a space, one unit and its cases; ``measure`` builds and runs it with coverage."""

    def __init__(self, tmp_path: Path, source: str, function: str, inputs: list[tuple[dict[str, str], str]]) -> None:
        self.base = tmp_path
        self.root = tmp_path / "my project é"
        (self.root / "src").mkdir(parents=True)
        self.write(source)
        project = Project.create(self.root, name="Demo", source_roots=["src"])
        create_environment(
            project, Environment("host", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT,))
        )
        cases = tuple(
            refresh_digest(DataDrivenTestCase(
                case_id=f"c.{number}", unit=UNIT, function=function, inputs=TestCaseInputs(parameters=given),
                expected=TestCaseExpected(return_value=expected), stubs=(), content_digest="",
            ))
            for number, (given, expected) in enumerate(inputs)
        )
        (self.root / "tests").mkdir()
        save_test_cases_file(TestCasesFile("1", cases), self.root / "tests" / "calc.tests")

    def write(self, source: str) -> None:
        (self.root / UNIT).write_text(source, encoding="utf-8", newline="\n")

    @property
    def analysis(self) -> str:
        return str(self.base / "ana" / "analysis.json")

    def results(self, environment: str = "host") -> Path:
        return self.root / "build/ectt" / environment / "results" / unit_key(UNIT)

    @property
    def gcov(self) -> str:
        return str(self.results() / "ectt-coverage.gcov.json")

    def measure(self, *, environment: str = "host", cflags: tuple[str, ...] = (), statics: bool = False) -> None:
        compdb = [{"directory": str(self.root), "file": UNIT, "arguments": ["gcc", "-Iinc", "-c", UNIT]}]
        (self.base / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")
        _ok("analyze", "--compdb", str(self.base / "compile_commands.json"), "--root", str(self.root),
            "--output", str(self.base / "ana"), "--system-headers-from", "gcc")
        # Each mode has its own folder: the generator does not overwrite a harness of the other.
        generated = self.root / "build/ectt" / environment / ("generated-statics" if statics else "generated")
        cases = str(self.root / "tests" / "calc.tests")
        _ok("generate-harness", "--analysis", self.analysis, "--unit", UNIT, "--output", str(generated),
            "--test-cases", cases, *(["--expose-statics"] if statics else []))
        _ok("build-run", "--root", str(self.root), "--unit", UNIT, "--harness", str(generated / "calc"),
            "--output", str(self.results(environment)), "--test-cases", cases, "--coverage",
            *(["--cflags", json.dumps(list(cflags))] if cflags else []))

    def annotate(self, environment: str = "host") -> dict[str, Any]:
        return _ok("coverage-annotate", "--root", str(self.root), "--environment", environment, "--unit", UNIT)

    def status(self, line: int) -> str:
        return next(entry["status"] for entry in self.annotate()["lines"] if entry["line_number"] == line)

    def counts(self) -> tuple[int, int]:
        tree = _ok("project-tree", "--root", str(self.root), "--node", f"env:host/unit:{UNIT}")
        node = tree.get("tree", tree)
        return node["coverage"]["covered"], node["coverage"]["total"]

    def add(self, *extra: str, line: int = 4, author: str = "A. Reviewer",
            rationale: str = "the caller never passes <0 & that is checked") -> tuple[int, str, str]:
        return _cli("justification-add", "--root", str(self.root), "--environment", "host", "--unit", UNIT,
                    "--line", str(line), f"--author={author}", "--date", "2026-12-25",
                    f"--rationale={rationale}", *extra)

    def report(self) -> tuple[dict[str, Any], str]:
        html = self.base / "report.html"
        view = _ok("coverage-run", "--config", "gcc", "--source", UNIT, "--root", str(self.root),
                   "--gcov", self.gcov, "--analysis", self.analysis, "--version-text", f"gcc {_gcc_major()}.1.0",
                   "--html", str(html))
        return view, html.read_text(encoding="utf-8")


def _rows(html: str) -> list[str]:
    """The coverage figure rows of the report."""
    return re.findall(r"<tr><td>src/calc\.c</td><td>[^<]+</td><td>\d+</td><td>[^<]+</td><td>[^<]+</td></tr>", html)


@needs_gcc
def test_a_justified_line_is_shown_as_justified_never_counted_and_stale_after_an_edit(tmp_path: Path) -> None:
    """verifies: TOOL-COV-140, TOOL-COV-150, TOOL-UIX-290 - real build, real reports."""
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()
    assert made.status(4) == "uncovered"
    counts = made.counts()
    _view, plain = made.report()
    assert "Justifications" not in plain

    code, out, err = made.add()
    assert code == 0, err
    written = json.loads(out)["justification"]

    answer = made.annotate()
    (line,) = [entry for entry in answer["lines"] if entry["line_number"] == 4]
    assert (line["status"], line["justification_id"], line["count"]) == ("justified", written["id"], 0)
    assert answer["justifications"] == "recorded" and answer["invalidated"] == []
    assert made.counts() == counts  # justified is not covered: the tree's figure does not move
    view, html = made.report()
    assert _rows(html) and _rows(html) == _rows(plain)
    assert f'<span class="justified" title="{written["id"]}">' in html
    assert "A. Reviewer" in html and "&lt;0 &amp; that is checked" in html and "2026-12-25" in html
    assert [(entry["id"], entry["state"]) for entry in view["justifications"]] == [(written["id"], "valid")]

    again = made.add()
    assert again[0] != 0 and "already" in again[2]

    made.write(SIGN.replace("return 1;", "return 1; /* changed */"))
    stale = made.annotate()
    assert (stale["reason"], stale["invalidated"]) == ("stale", [written["id"]])
    made.measure()
    assert made.status(4) == "uncovered"
    assert made.annotate()["invalidated"] == [written["id"]]
    view, html = made.report()
    assert 'class="justified"' not in html and "no longer applies" in html
    assert [(entry["id"], entry["state"]) for entry in view["justifications"]] == [(written["id"], "invalidated")]

    code, _out, err = made.add()  # the changed source can be justified afresh
    assert code == 0, err
    assert made.status(4) == "justified"


@needs_gcc
def test_covered_wins_over_a_justification(tmp_path: Path) -> None:
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()
    assert made.add()[0] == 0
    cases = made.root / "tests" / "calc.tests"
    negative = refresh_digest(DataDrivenTestCase(
        case_id="c.neg", unit=UNIT, function="sign", inputs=TestCaseInputs(parameters={"a": "-1"}),
        expected=TestCaseExpected(return_value="-1"), stubs=(), content_digest="",
    ))
    save_test_cases_file(TestCasesFile("1", (negative,)), cases)

    made.measure()

    assert made.status(4) == "covered"
    assert 'class="justified"' not in made.report()[1]


@needs_gcc
@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"line": 6}, "not uncovered"),
        ({"line": 2}, "not in the coverage"),
        ({"line": 400}, "not in the coverage"),
        ({"line": 0}, "positive"),
        ({"author": "  "}, "author"),
        ({"rationale": ""}, "rationale"),
    ],
    ids=["covered", "not-instrumented", "past-the-end", "line-zero", "blank-author", "blank-rationale"],
)
def test_what_is_not_an_uncovered_construct_or_is_blank_is_refused_and_nothing_is_written(
    tmp_path: Path, options: dict[str, Any], message: str
) -> None:
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()

    code, _out, err = made.add(**options)

    assert code != 0 and message in err
    assert not (made.root / STORE).exists()


@needs_gcc
def test_a_unit_without_current_coverage_cannot_be_justified(tmp_path: Path) -> None:
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])

    code, _out, err = made.add()

    assert code != 0 and "no_coverage_data" in err
    assert not (made.root / STORE).exists()


@needs_gcc14
def test_a_condition_is_justified_by_its_expression_and_index(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-290 - one unshown condition of a decision, on a line that itself ran."""
    made = _Made(tmp_path, BOTH, "both", [({"a": "1", "b": "2"}, "1"), ({"a": "0", "b": "2"}, "0")])
    made.measure()
    decision = "a > 0 && b > 0"
    view, plain = made.report()
    (measured,) = view["measurement"]["decisions"]
    shown = [(c["seen_true"], c["seen_false"]) for c in measured["conditions"]]
    assert shown == [(True, True), (True, False)]

    def add(index: int, expression: str = decision, *, analysis: str = made.analysis) -> tuple[int, str, str]:
        options = ["--condition", str(index), "--expression", expression]
        return made.add(*options, *(["--analysis", analysis] if analysis else []), line=3)

    for refused, message in (
        (add(0), "not uncovered"),
        (add(2), "not in the coverage"),
        (add(1, "b > 0"), "not in the coverage"),
        (add(1, analysis=""), "--analysis"),
        (made.add("--condition", "1", line=3), "--expression"),
    ):
        assert refused[0] != 0 and message in refused[2], refused[2]
    assert not (made.root / STORE).exists()

    code, out, err = add(1)
    assert code == 0, err
    written = json.loads(out)["justification"]
    assert (written["condition"], written["expression"], written["function"]) == (1, decision, "both")

    answer = made.annotate()
    assert all(entry["status"] != "justified" for entry in answer["lines"])  # the line itself ran
    assert answer["justifications"] == "recorded"
    view, html = made.report()
    assert view["measurement"]["covered"] == 3 and view["measurement"]["total"] == 4
    assert [entry["state"] for entry in view["justifications"]] == ["valid"]
    assert _rows(html) == _rows(plain)
    assert "b &gt; 0 [justified]</td>" in html and "a &gt; 0 [justified]" not in html
    assert add(1)[0] != 0

    made.write(BOTH + "/* changed */\n")
    made.measure()
    view, html = made.report()
    assert [entry["state"] for entry in view["justifications"]] == ["invalidated"]
    assert "[justified]</td>" not in html


@needs_gcc
def test_an_analysis_of_other_source_is_refused_for_a_condition(tmp_path: Path) -> None:
    made = _Made(tmp_path, BOTH, "both", [({"a": "1", "b": "2"}, "1")])
    made.measure()
    old = made.base / "old.json"
    shutil.copy(made.analysis, old)
    made.write(BOTH + "/* changed */\n")
    made.measure()

    code, _out, err = made.add(
        "--condition", "0", "--expression", "a > 0 && b > 0", "--analysis", str(old), line=3
    )

    assert code != 0 and "source changed since" in err
    assert not (made.root / STORE).exists()


@needs_gcc
def test_a_damaged_store_stops_the_annotation_and_the_report(tmp_path: Path) -> None:
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()
    (made.root / "coverage").mkdir()
    (made.root / STORE).write_text('schema_version: "1"\n', encoding="utf-8")

    for argv in (
        ["coverage-annotate", "--root", str(made.root), "--environment", "host", "--unit", UNIT],
        ["coverage-run", "--config", "gcc", "--source", UNIT, "--root", str(made.root), "--gcov", made.gcov],
        ["report-generate", "--root", str(made.root), "--environment", "host", "--kind", "html"],
    ):
        code, out, err = _cli(*argv)
        assert code != 0 and not out and "justifications.yaml" in err, err


@needs_gcc
def test_text_the_store_cannot_hold_as_written_is_recorded_and_read_back(tmp_path: Path) -> None:
    """A pasted control character (U+0092 is a mis-decoded apostrophe) must not leave the store unreadable."""
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()

    for odd in ("\x7f", "\x85", "\x92", "\ufffe"):
        (made.root / STORE).unlink(missing_ok=True)
        code, _out, err = made.add(author=f"A{odd}B", rationale=f"it{odd}s unreachable")

        assert code == 0, err
        assert made.status(4) == "justified"
        (record,) = load_justifications(Project.open(made.root))
        assert (record.author, record.rationale) == (f"A{odd}B", f"it{odd}s unreachable")


@needs_gcc
def test_a_recorded_justification_is_reported_even_when_the_output_cannot_hold_its_text(tmp_path: Path) -> None:
    """A redirected output takes the code page on Windows: the command must not fail after it has written."""
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()
    rationale = "n ≤ 0 → never (到達不能)"

    done = subprocess.run(
        [sys.executable, "-m", "ectt.cli", "justification-add", "--root", str(made.root), "--environment", "host",
         "--unit", UNIT, "--line", "4", "--author=山田", "--date", "2026-12-25", f"--rationale={rationale}"],
        capture_output=True, env=os.environ | {"PYTHONIOENCODING": "cp1252"}, check=False,
    )

    assert done.returncode == 0, done.stderr.decode("cp1252", "replace")
    assert json.loads(done.stdout)["justification"]["rationale"] == rationale
    assert made.status(4) == "justified"


@needs_gcc14
def test_justifying_a_condition_of_a_line_that_did_not_run_leaves_the_line_uncovered(tmp_path: Path) -> None:
    """verifies: TOOL-COV-140 - one condition with a reason does not account for the whole line."""
    nested = "int both(int a, int b)\n{\n    if (a > 9)\n        if (a > 10 && b > 0)\n            return 1;\n    return 0;\n}\n"
    made = _Made(tmp_path, nested, "both", [({"a": "1", "b": "2"}, "0")])
    made.measure()
    assert made.status(4) == "uncovered"

    code, _out, err = made.add(
        "--condition", "0", "--expression", "a > 10 && b > 0", "--analysis", made.analysis, line=4
    )

    assert code == 0, err
    assert made.status(4) == "uncovered"
    assert made.annotate()["justifications"] == "recorded"


# -- what else the code was compiled from ----------------------------------------

LIMITED = """\
#include "limit.h"

int sign(int a)
{
    if (a < LIMIT) {
        return -1;
    }
    return 1;
}
"""


def _limited(tmp_path: Path) -> tuple[_Made, str]:
    """A unit that takes its limit from a header, measured, with line 6 justified."""
    made = _Made(tmp_path, LIMITED, "sign", [({"a": "1"}, "1")])
    (made.root / "inc").mkdir()
    (made.root / "inc" / "limit.h").write_bytes(b"#define LIMIT 0\n")
    made.measure(cflags=("-Iinc",))
    code, out, err = made.add(line=6)
    assert code == 0, err
    return made, json.loads(out)["justification"]["id"]


def _line(made: _Made, environment: str = "host") -> tuple[str, list[str], list[str]]:
    answer = made.annotate(environment)
    status = next(entry["status"] for entry in answer["lines"] if entry["line_number"] == 6)
    return status, answer["invalidated"], answer["unverifiable"]


@needs_gcc
@pytest.mark.parametrize(
    ("header", "cflags"),
    [(b"#define LIMIT -5\n", ("-Iinc",)), (b"#define LIMIT 0\n", ("-Iinc", "-DCALIBRATION=2"))],
    ids=["an-included-file", "a-define"],
)
def test_a_justification_lapses_when_the_code_is_compiled_from_something_else(
    tmp_path: Path, header: bytes, cflags: tuple[str, ...]
) -> None:
    """verifies: TOOL-COV-150 - the unit's own text is unchanged."""
    made, record = _limited(tmp_path)
    assert _line(made) == ("justified", [], [])

    (made.root / "inc" / "limit.h").write_bytes(header)
    made.measure(cflags=cflags)

    assert _line(made) == ("uncovered", [record], [])
    view, html = made.report()
    assert [entry["state"] for entry in view["justifications"]] == ["invalidated"]
    assert 'class="justified"' not in html and "no longer applies" in html

    code, _out, err = made.add(line=6)  # what is compiled now can be justified afresh
    assert code == 0, err
    assert _line(made) == ("justified", [record], [])


@needs_gcc
def test_the_same_build_anywhere_keeps_a_justification(tmp_path: Path) -> None:
    """verifies: TOOL-COV-150 - a clean rebuild, CRLF, another environment and another checkout."""
    made, _record_id = _limited(tmp_path)

    shutil.rmtree(made.root / "build")
    (made.root / "inc" / "limit.h").write_bytes(b"#define LIMIT 0\r\n")
    made.measure(cflags=("-Iinc",))
    assert _line(made) == ("justified", [], [])

    create_environment(
        Project.open(made.root),
        Environment("second", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(UNIT,)),
    )
    made.measure(environment="second", cflags=("-Iinc",))
    assert _line(made, "second") == ("justified", [], [])

    # A flag that spells out the project folder says the same thing in every checkout.
    made.measure(cflags=(f"-I{made.root.as_posix()}/inc",))
    (made.root / STORE).unlink()
    assert made.add(line=6)[0] == 0
    elsewhere = tmp_path / "other checkout"
    shutil.copytree(made.root, elsewhere, ignore=shutil.ignore_patterns("build"))
    made.root = elsewhere
    made.measure(cflags=(f"-I{elsewhere.as_posix()}/inc",))
    assert _line(made) == ("justified", [], [])


@needs_gcc
def test_the_environment_report_shows_a_justification_as_the_unit_report_does(tmp_path: Path) -> None:
    """verifies: TOOL-COV-140, TOOL-UIX-300 - valid, unverifiable and lapsed; the figures do not move."""
    made, record = _limited(tmp_path)
    add_justification(Project.open(made.root), _record(id="J-elsewhere", file="src/other.c"))

    def page() -> str:
        answer = _ok("report-generate", "--root", str(made.root), "--environment", "host", "--kind", "html")
        return Path(answer["report"]).read_text(encoding="utf-8")

    def figures(html: str) -> list[str]:
        return re.findall(r"<tr><td>src/calc\.c</td>.*?</tr>", html)

    valid = page()
    assert 'class="justified"' in valid and record in valid and "applies to this build" in valid
    assert "J-elsewhere" not in valid
    store = (made.root / STORE).read_bytes()
    (made.root / STORE).unlink()
    without = page()
    assert 'class="justified"' not in without and record not in without
    assert figures(valid) and figures(valid) == figures(without)
    (made.root / STORE).write_bytes(store)

    _forget_the_build(made)
    unverifiable = page()
    assert 'class="justified"' not in unverifiable and "cannot be told" in unverifiable

    made.measure(cflags=("-Iinc", "-DCALIBRATION=2"))
    lapsed = page()
    assert 'class="justified"' not in lapsed and record in lapsed and "no longer applies" in lapsed


def _forget_the_build(made: _Made) -> None:
    record = made.results() / "inputs.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    del data["compiled"]
    record.write_text(json.dumps(data), encoding="utf-8")


def _copy_the_document(made: _Made) -> None:
    shutil.copy(made.gcov, made.results().parent / "by-hand.gcov.json")


def _run_one_test_built_differently(made: _Made) -> None:
    generated = made.root / "build/ectt/host/generated"
    _ok("build-run", "--root", str(made.root), "--unit", UNIT, "--harness", str(generated / "calc"),
        "--output", str(made.results() / "select-1"), "--test-cases", str(made.root / "tests" / "calc.tests"),
        "--coverage", "--select", '["c.0"]', "--cflags", '["-Iinc", "-DOTHER"]')


@needs_gcc
@pytest.mark.parametrize(
    "lose", [_forget_the_build, _copy_the_document, _run_one_test_built_differently],
    ids=["a-run-that-did-not-record-it", "a-document-without-a-run", "runs-built-differently"],
)
def test_a_justification_does_not_count_when_the_build_cannot_be_told(tmp_path: Path, lose: Any) -> None:
    """verifies: TOOL-COV-140 - fail safe, and it says why."""
    made, record = _limited(tmp_path)

    lose(made)

    assert _line(made) == ("uncovered", [], [record])
    assert any(record in problem and "cannot be told" in problem for problem in made.annotate()["problems"])
    code, _out, err = made.add(line=6)
    assert code != 0 and "cannot be told" in err, err
    assert [j.id for j in load_justifications(Project.open(made.root))] == [record]


@needs_gcc
def test_the_report_of_a_document_without_its_run_does_not_count_a_justification(tmp_path: Path) -> None:
    made, _record_id = _limited(tmp_path)
    assert [entry["state"] for entry in made.report()[0]["justifications"]] == ["valid"]
    elsewhere = tmp_path / "ectt-coverage.gcov.json"  # the published name, but no run beside it
    shutil.copy(made.gcov, elsewhere)

    html = tmp_path / "moved.html"
    view = _ok("coverage-run", "--config", "gcc", "--source", UNIT, "--root", str(made.root),
               "--gcov", str(elsewhere), "--html", str(html))

    assert [entry["state"] for entry in view["justifications"]] == ["unverifiable"]
    page = html.read_text(encoding="utf-8")
    assert 'class="justified"' not in page and "cannot be told" in page


@needs_gcc
def test_coverage_of_a_header_since_put_back_is_not_justified(tmp_path: Path) -> None:
    """The document measured other code, though every file on disk now reads as when it was justified."""
    made, _record_id = _limited(tmp_path)
    (made.root / "inc" / "limit.h").write_bytes(b"#define LIMIT -5\n")
    made.measure(cflags=("-Iinc",))
    (made.root / "inc" / "limit.h").write_bytes(b"#define LIMIT 0\n")

    assert [entry["state"] for entry in made.report()[0]["justifications"]] == ["invalidated"]


@needs_gcc
def test_a_file_changed_behind_the_coverage_cannot_be_justified_against(tmp_path: Path) -> None:
    """A copy that keeps its timestamp leaves the coverage looking current."""
    made, _record_id = _limited(tmp_path)
    (made.root / STORE).unlink()
    header = made.root / "inc" / "limit.h"
    header.write_bytes(b"#define LIMIT -5\n")
    before = Path(made.gcov).stat().st_mtime - 60
    os.utime(header, (before, before))
    assert made.status(6) == "uncovered"

    code, _out, err = made.add(line=6)

    assert code != 0 and "changed since" in err, err
    assert not (made.root / STORE).exists()


# -- files of compiler arguments, __has_include, --expose-statics -----------------

DEFAULTED = """\
#ifndef LIMIT
#define LIMIT 0
#endif

int sign(int a)
{
    if (a < LIMIT) {
        return -1;
    }
    return 1;
}
"""


def _state(made: _Made, line: int) -> tuple[str, list[str], list[str]]:
    answer = made.annotate()
    status = next(entry["status"] for entry in answer["lines"] if entry["line_number"] == line)
    return status, answer["invalidated"], answer["unverifiable"]


def _justified(made: _Made, line: int) -> str:
    code, out, err = made.add(line=line)
    assert code == 0, err
    assert _state(made, line)[0] == "justified"
    return str(json.loads(out)["justification"]["id"])


@needs_gcc
@pytest.mark.parametrize(
    ("flags", "files", "changed"),
    [
        ("@build.flags", {"build.flags": "@more.flags\n", "more.flags": "-DLIMIT=0\n"}, "more.flags"),
        ("-specs=my.specs", {"my.specs": "*cpp:\n+ -DLIMIT=0\n\n"}, "my.specs"),
    ],
    ids=["nested-response-file", "specs-file"],
)
def test_a_justification_lapses_when_a_file_of_arguments_changes(
    tmp_path: Path, flags: str, files: dict[str, str], changed: str
) -> None:
    """verifies: TOOL-COV-150 - the flags read the same, what the compiler reads from them does not."""
    made = _Made(tmp_path, DEFAULTED, "sign", [({"a": "1"}, "1")])
    for name, content in files.items():
        (made.root / name).write_text(content, encoding="utf-8", newline="\n")
    made.measure(cflags=(flags,))
    record = _justified(made, 8)

    (made.root / changed).write_text(files[changed].replace("LIMIT=0", "LIMIT=-5"), encoding="utf-8", newline="\n")
    answer = made.annotate()  # the document measured the old arguments: left out, as after a changed header
    assert (answer["reason"], answer["invalidated"]) == ("stale", [record])
    made.measure(cflags=(flags,))

    assert _state(made, 8) == ("uncovered", [record], [])


@needs_gcc
def test_a_file_of_arguments_that_cannot_be_read_leaves_a_record_unverifiable(tmp_path: Path) -> None:
    made = _Made(tmp_path, DEFAULTED, "sign", [({"a": "1"}, "1")])
    (made.root / "build.flags").write_text("-DLIMIT=0\n", encoding="utf-8")
    made.measure(cflags=("@build.flags",))
    record = _justified(made, 8)

    (made.root / "build.flags").unlink()

    assert _state(made, 8) == ("uncovered", [], [record])


def test_every_file_of_arguments_is_found_and_the_ones_that_cannot_be_told_are_marked(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    for name, content in {
        "a.flags": "-DX=1 '@sub/b c.flags' @a.flags\n",
        "sub/b c.flags": "-specs my.specs --specs=gone.specs -Wp,-DY,@w.flags\n",
        "my.specs": "%include <other.specs>\n",
        "w.flags": "@mi\\ssing\n",  # a backslash escapes, as GCC reads it
    }.items():
        (tmp_path / name).write_text(content, encoding="utf-8")

    found = argument_files(["-Iinc", "@a.flags"], cwd=tmp_path)

    assert {path.relative_to(tmp_path).as_posix(): told for path, told in found.items()} == {
        "a.flags": True, "sub/b c.flags": True, "my.specs": False, "gone.specs": False, "w.flags": True,
        "missing": False,
    }


def test_only_the_project_folder_itself_is_written_as_a_dot(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    at = root.as_posix()
    for flag, written in (
        (f"-I{at}", "-I."),
        (f"-I{at}/inc", "-I./inc"),
        (f"-I{root}{os.sep}inc{os.sep}x", "-I./inc/x"),
        (at, "."),
        (f"@{at}/b.flags", "@./b.flags"),
        (f'-DDIR="{at}"', '-DDIR="."'),
        (f"-fdebug-prefix-map={at}=.", "-fdebug-prefix-map=.=."),
        (f"-Wp,-I,{at}/inc", "-Wp,-I,./inc"),
    ):
        assert _portable(flag, root) == written, flag
    for other in (f"-I{at}-common", f"-I{at}-common/inc", f"-I{at} 2", f"-I/outer{at}", f"outer{at}"):
        assert _portable(other, root) == other
    if os.name == "nt":  # the file system does not tell the cases apart
        assert _portable(f"-I{at.swapcase()}/inc", root) == "-I./inc"


PROBED = """\
#include <assert.h>
#include <limits.h>

#if __has_include("feature.h")
#define LIMIT -5
#else
#define LIMIT 0
#endif

int sign(int a)
{
    assert(a < INT_MAX);
    if (a < LIMIT) {
        return -1;
    }
    return 1;
}
"""


@needs_gcc
def test_a_header_that_is_only_asked_for_with_has_include_lapses_a_justification(tmp_path: Path) -> None:
    """verifies: TOOL-COV-150 - no listed file changes; the same build elsewhere keeps the record."""
    made = _Made(tmp_path, PROBED, "sign", [({"a": "1"}, "1")])
    made.measure()
    record = _justified(made, 14)

    elsewhere = tmp_path / "other checkout"
    shutil.copytree(made.root, elsewhere, ignore=shutil.ignore_patterns("build"))
    made.root = elsewhere
    (elsewhere / UNIT).write_bytes(PROBED.replace("\n", "\r\n").encode("utf-8"))
    made.measure()
    assert _state(made, 14) == ("justified", [], [])

    (elsewhere / "src" / "feature.h").write_text("/* switches the limit */\n", encoding="utf-8")
    made.measure()

    assert _state(made, 14) == ("uncovered", [record], [])


@needs_gcc
def test_an_include_that_has_include_switches_lapses_a_justification(tmp_path: Path) -> None:
    """Only which outside header is taken changes: no listed file and no other project line does."""
    source = '#if __has_include("feature.h")\n#include <limits.h>\n#else\n#include <ctype.h>\n#endif\n' + SIGN
    made = _Made(tmp_path, source, "sign", [({"a": "1"}, "1")])
    made.measure()
    record = _justified(made, 9)

    (made.root / "src" / "feature.h").write_text("/* switches the include */\n", encoding="utf-8")
    made.measure()

    assert _state(made, 9) == ("uncovered", [record], [])


@needs_gcc
def test_a_build_with_statics_exposed_is_another_build(tmp_path: Path) -> None:
    made = _Made(tmp_path, SIGN, "sign", [({"a": "1"}, "1")])
    made.measure()
    record = _justified(made, 4)

    made.measure(statics=True)

    assert _state(made, 4) == ("uncovered", [record], [])


@needs_gcc
def test_a_header_the_unit_takes_only_inside_the_harness_is_bound(tmp_path: Path) -> None:
    """With statics exposed the harness has ``<stdio.h>`` in before the unit, so ``EOF`` is defined there."""
    source = '#ifdef EOF\n#include "inside.h"\n#else\n#include "alone.h"\n#endif\n' + SIGN.replace("a < 0", "a < LIMIT")
    made = _Made(tmp_path, source, "sign", [({"a": "1"}, "1")])
    for name, content in (("inside.h", "#define LIMIT -5\n"), ("alone.h", "#define LIMIT 0\n")):
        (made.root / "src" / name).write_text(content, encoding="utf-8")
    made.measure(statics=True)
    record = _justified(made, 9)

    (made.root / "src" / "inside.h").write_text("#define LIMIT -6\n", encoding="utf-8")
    made.measure(statics=True)

    assert _state(made, 9) == ("uncovered", [record], [])


@needs_gcc
def test_without_coverage_no_record_is_called_unverifiable(tmp_path: Path) -> None:
    made, record = _limited(tmp_path)

    shutil.rmtree(made.root / "build")

    answer = made.annotate()
    assert (answer["reason"], answer["justifications"]) == ("no_coverage_data", "recorded")
    assert (answer["invalidated"], answer["unverifiable"]) == ([], [])
    assert not any(record in problem for problem in answer["problems"])
    view = _ok("coverage-run", "--config", "gcc", "--source", UNIT, "--root", str(made.root))
    assert "justifications" not in view


@needs_gcc
def test_a_specs_file_that_includes_another_is_recorded_as_one_that_cannot_be_told(tmp_path: Path) -> None:
    """It builds, so only the run's record can say that what it compiled is not known."""
    made = _Made(tmp_path, DEFAULTED, "sign", [({"a": "1"}, "1")])
    specs = made.root / "my.specs"
    specs.write_text("*cpp:\n+ -DLIMIT=0\n\n", encoding="utf-8", newline="\n")
    made.measure(cflags=("-specs=my.specs",))
    record = _justified(made, 8)

    specs.write_text("%include_noerr <nothing.specs>\n\n" + specs.read_text(encoding="utf-8"), encoding="utf-8")
    made.measure(cflags=("-specs=my.specs",))

    inputs = json.loads((made.results() / "inputs.json").read_text(encoding="utf-8"))
    assert inputs["compiled"]["files"][UNIT]["my.specs"] is None
    assert _state(made, 8) == ("uncovered", [], [record])
    code, _out, err = made.add(line=8)
    assert code != 0 and "cannot be told" in err, err


@needs_gcc
@pytest.mark.parametrize("warning", ["-Wunused-macros", "-Werror=unused-macros"])
def test_a_warning_that_mode_of_the_preprocessor_refuses_does_not_hide_the_kept_lines(
    tmp_path: Path, warning: str
) -> None:
    unit = tmp_path / "u.c"
    unit.write_text('#if __has_include("x.h")\nint a;\n#else\nint b;\n#endif\n', encoding="utf-8")

    assert kept_lines(unit, cwd=tmp_path, cflags=(warning,), files={unit.resolve()}) == ["int b;"]
