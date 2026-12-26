# verifies: TOOL-TRC-020, TOOL-TRC-030, TOOL-TRC-040, TOOL-TRC-110
"""``trace-matrix``: the project's requirements, the cases linked to them and their latest results.

The results are real: each project is analysed, its harness generated and built, and its tests run.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ectt.cli.dispatch import run
from ectt.prj.environments import (
    ENVIRONMENT_FRAMEWORKS,
    Environment,
    create_environment,
)
from ectt.prj.project import Project
from ectt.prj.scopes import Scope, create_scope
from ectt.rep.tree import unit_key
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCaseOrigin,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

A, B = "src/a.c", "src/sub dir/b.c"
A_SOURCE = """\
int add(int a, int b)
{
#ifdef BROKEN
    return a - b;
#else
    return a + b;
#endif
}
"""
B_SOURCE = "int twice(int x)\n{\n    return x * 2;\n}\n"
REQUIREMENTS = "id,title\nR1,adds\nR2,adds wrongly\nR3,nobody tests this\nR4,doubles\nR5,generated only\n"

needs_gcc = pytest.mark.skipif(shutil.which("gcc") is None or shutil.which("gcov") is None, reason="needs gcc and gcov")


def case(case_id: str, unit: str, function: str, inputs: dict[str, str], expected: str,
         requirements: tuple[str, ...] = (), origin: TestCaseOrigin | None = None) -> DataDrivenTestCase:
    return refresh_digest(DataDrivenTestCase(
        case_id=case_id, unit=unit, function=function, inputs=TestCaseInputs(parameters=inputs),
        expected=TestCaseExpected(return_value=expected), stubs=(), content_digest="",
        requirements=requirements, origin=origin or TestCaseOrigin(),
    ))


def _cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _ok(*argv: str) -> Any:
    code, out, err = _cli(*argv)
    assert code == 0, err + out
    return json.loads(out) if out.strip().startswith("{") else out


class Made:
    """Two units (one under a folder with a space), two environments and a requirements file."""

    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path
        self.root = tmp_path / "my project é"
        for unit, text in ((A, A_SOURCE), (B, B_SOURCE)):
            (self.root / unit).parent.mkdir(parents=True, exist_ok=True)
            (self.root / unit).write_text(text, encoding="utf-8", newline="\n")
        project = Project.create(self.root, name="Demo", source_roots=["src"])
        for name in ("host", "other"):
            create_environment(
                project, Environment(name, "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(A, B))
            )
        (self.root / "tests").mkdir()
        self.tests("a", [
            case("c.1", A, "add", {"a": "1", "b": "2"}, "3", ("R1",)),
            case("c.2", A, "add", {"a": "1", "b": "1"}, "5", ("R2", "R9")),
            case("c.3", A, "add", {"a": "0", "b": "0"}, "0"),
            case("c.4", A, "add", {"a": "2", "b": "2"}, "4", ("R5",),
                 TestCaseOrigin(author="atg", engine="boundary", review_state="unreviewed")),
        ])
        self.tests("b", [case("c.1", B, "twice", {"x": "4"}, "8", ("R4",))])
        self.requirements = tmp_path / "reqs.csv"
        self.requirements.write_text(REQUIREMENTS, encoding="utf-8")
        compdb = [{"directory": str(self.root), "file": unit, "arguments": ["gcc", "-c", unit]} for unit in (A, B)]
        (tmp_path / "compile_commands.json").write_text(json.dumps(compdb), encoding="utf-8")

    def tests(self, name: str, cases: list[DataDrivenTestCase]) -> None:
        save_test_cases_file(TestCasesFile("1", tuple(cases)), self.root / "tests" / f"{name}.tests")

    @property
    def analysis(self) -> str:
        return str(self.base / "ana" / "analysis.json")

    def analyze(self) -> None:
        _ok("analyze", "--compdb", str(self.base / "compile_commands.json"), "--root", str(self.root),
            "--output", str(self.base / "ana"), "--system-headers-from", "gcc")

    def run(self, environment: str, unit: str, name: str, *extra: str) -> None:
        generated = self.root / "build/ectt" / environment / "generated" / unit_key(unit)
        cases = str(self.root / "tests" / f"{name}.tests")
        _ok("generate-harness", "--analysis", self.analysis, "--unit", unit, "--output", str(generated),
            "--test-cases", cases)
        results = self.root / "build/ectt" / environment / "results" / unit_key(unit)
        code, out, err = _cli("build-run", "--root", str(self.root), "--unit", unit,
                              "--harness", str(generated / Path(unit).stem), "--output", str(results),
                              "--test-cases", cases, *extra)
        assert (results / "results.json").is_file(), (code, out, err)

    def matrix(self, *extra: str) -> dict[str, Any]:
        return _ok("trace-matrix", "--root", str(self.root), *extra)


def rows(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["requirement_id"]: row for row in answer["rows"]}


def test_without_results_every_requirement_is_unverified_and_gaps_are_listed(tmp_path: Path) -> None:
    made = Made(tmp_path)

    answer = made.matrix("--requirements", str(made.requirements))

    by_id = rows(answer)
    assert sorted(by_id) == ["R1", "R2", "R3", "R4", "R5", "R9"]
    assert {row["verdict"] for row in by_id.values()} == {"unverified"}
    assert answer["unlinked_requirements"] == ["R3"]
    assert answer["unknown_requirements"] == ["R9"] and by_id["R9"]["in_requirements_file"] is False
    assert (by_id["R1"]["title"], by_id["R1"]["in_requirements_file"]) == ("adds", True)
    assert [t["test_id"] for t in answer["unlinked_tests"]] == ["c.3"]
    # c.1 names two tests, one of each unit: they are never merged.
    assert [link["test_id"] for link in by_id["R1"]["links"]] == ["c.1@src/a.c"]
    assert [link["test_id"] for link in by_id["R4"]["links"]] == ["c.1@src/sub%20dir/b.c"]
    (location, _other) = by_id["R4"]["links"][0]["locations"]
    assert (location["case_id"], location["unit"], location["function"]) == ("c.1", B, "twice")
    assert (location["file"], location["line"] > 0) == ("tests/b.tests", True)
    assert by_id["R5"]["links"][0]["unreviewed"] is True


def test_without_a_requirements_file_unlinked_requirements_are_not_claimed(tmp_path: Path) -> None:
    answer = Made(tmp_path).matrix()

    assert answer["requirements_file"] is None
    assert answer["unlinked_requirements"] == [] and answer["unknown_requirements"] == []
    assert sorted(rows(answer)) == ["R1", "R2", "R4", "R5", "R9"]
    assert rows(answer)["R1"]["in_requirements_file"] is None


@needs_gcc
def test_verdicts_follow_the_real_results_and_outdated_ones_never_pass(tmp_path: Path) -> None:
    made = Made(tmp_path)
    made.analyze()
    made.run("host", A, "a")
    made.run("host", B, "b")

    answer = made.matrix("--requirements", str(made.requirements), "--analysis", made.analysis)

    by_id = rows(answer)
    assert {name: row["verdict"] for name, row in by_id.items()} == {
        "R1": "pass", "R2": "failed", "R3": "unverified", "R4": "pass", "R5": "unverified", "R9": "failed",
    }
    (link,) = by_id["R1"]["links"]
    assert link["status"] == "pass"
    # One environment ran it, the other did not: both are shown, the executed one decides.
    assert [(at["environment"], at["outcome"]) for at in link["locations"]] == [("host", "pass"), ("other", "not_run")]
    assert link["locations"][0]["function_line"] == 1
    assert by_id["R5"]["links"][0]["status"] == "pass"  # recorded, but unreviewed does not verify
    assert answer["verdict_figures"]["verdicts"] == {"failed": 2, "pass": 2, "unverified": 2}

    made.run("other", A, "a", "--cflags", '["-DBROKEN"]')
    (link,) = rows(made.matrix())["R1"]["links"]
    assert (link["status"], rows(made.matrix())["R1"]["verdict"]) == ("fail", "failed")  # the worst executed

    (made.root / A).write_text(A_SOURCE + "/* changed */\n", encoding="utf-8", newline="\n")
    answer = made.matrix()

    by_id = rows(answer)
    assert (by_id["R1"]["verdict"], by_id["R2"]["verdict"], by_id["R4"]["verdict"]) == (
        "unverified", "unverified", "pass"
    )
    (link,) = by_id["R1"]["links"]
    assert link["status"] == "not_run"
    assert all(at["stale"] and at["outcome"] == "not_run" for at in link["locations"])
    assert any("changed" in note for note in link["locations"][0]["notes"])


def test_a_requirement_id_that_cannot_be_linked_is_named_not_dropped(tmp_path: Path) -> None:
    made = Made(tmp_path)
    made.tests("b", [case("c.1", B, "twice", {"x": "4"}, "8", ("R 4", "R4"))])

    answer = made.matrix()

    assert "R4" in rows(answer) and "R 4" not in rows(answer)
    assert any("R 4" in problem and "tests/b.tests" in problem for problem in answer["problems"])


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("reqs.csv", "name,title\nR1,x\n"),
        ("reqs.txt", "no colon here\n"),
        ("reqs.reqif", "<broken"),
        ("reqs.csv", b"\xff\xfe\x00"),
        ("missing.csv", None),
    ],
    ids=["header", "text", "xml", "not-utf-8", "missing"],
)
def test_a_bad_requirements_file_is_an_error(tmp_path: Path, name: str, text: str | bytes | None) -> None:
    made = Made(tmp_path)
    path = tmp_path / "given" / name
    path.parent.mkdir()
    if text is not None:
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    code, out, err = _cli("trace-matrix", "--root", str(made.root), "--requirements", str(path))

    assert code != 0 and not out and err.startswith("ectt: error:"), err


def test_a_title_the_code_page_cannot_hold_still_gives_the_matrix(tmp_path: Path) -> None:
    """A redirected output takes the code page on Windows, and requirement texts hold signs such as ``≤``."""
    made = Made(tmp_path)
    reqs = tmp_path / "signs.txt"
    reqs.write_text("R1: the sum is ≤ the limit → 範囲\n", encoding="utf-8")

    done = subprocess.run(
        [sys.executable, "-m", "ectt.cli", "trace-matrix", "--root", str(made.root), "--requirements", str(reqs)],
        capture_output=True, env=os.environ | {"PYTHONIOENCODING": "cp1252"}, check=False,
    )

    assert done.returncode == 0, done.stderr.decode("cp1252", "replace")
    assert rows(json.loads(done.stdout))["R1"]["title"] == "the sum is ≤ the limit → 範囲"


def test_a_reqif_file_that_links_requirements_to_each_other_is_read(tmp_path: Path) -> None:
    """Requirement tools write such relations; they are not used, so they must not stop the matrix."""
    made = Made(tmp_path)
    objects = "".join(f'<SPEC-OBJECT IDENTIFIER="{name}" LONG-NAME="x"/>' for name in ("R1", "R7"))
    relation = (
        "<SPEC-RELATION><SOURCE><SPEC-OBJECT-REF>R7</SPEC-OBJECT-REF></SOURCE>"
        "<TARGET><SPEC-OBJECT-REF>R1</SPEC-OBJECT-REF></TARGET></SPEC-RELATION>"
    )
    reqif = tmp_path / "linked.reqif"
    reqif.write_text(
        f"<REQ-IF><SPEC-OBJECTS>{objects}</SPEC-OBJECTS><SPEC-RELATIONS>{relation}</SPEC-RELATIONS></REQ-IF>",
        encoding="utf-8",
    )

    answer = _ok("trace-matrix", "--root", str(made.root), "--requirements", str(reqif))

    assert answer["unlinked_requirements"] == ["R7"]


@needs_gcc
def test_an_unreadable_test_file_never_leaves_its_requirement_passing(tmp_path: Path) -> None:
    """A typo while linking by hand hides that file's failing test; the matrix must not be given without it."""
    made = Made(tmp_path)
    made.tests("a", [case("ok", A, "add", {"a": "1", "b": "1"}, "2", ("R1",))])
    made.tests("b", [case("bad", B, "twice", {"x": "4"}, "9", ("R1",))])
    made.analyze()
    made.run("host", A, "a")
    made.run("host", B, "b")
    assert rows(made.matrix())["R1"]["verdict"] == "failed"
    (made.root / "tests" / "b.tests").write_text("oops: [", encoding="utf-8")

    code, out, err = _cli("trace-matrix", "--root", str(made.root))

    assert code != 0 and not out and "tests/b.tests" in err, out + err


def _failing_in_other(made: Made) -> Path:
    """R1 passes in ``host`` and fails in ``other``; the folder of the failing results is returned."""
    made.analyze()
    made.run("host", A, "a")
    made.run("other", A, "a", "--cflags", '["-DBROKEN"]')
    assert rows(made.matrix())["R1"]["verdict"] == "failed"
    return made.root / "build/ectt/other/results" / unit_key(A)


@needs_gcc
@pytest.mark.parametrize("damaged", ["results", "inputs", "no inputs", "journal", "journal only", "environment", "scope"])
def test_no_matrix_while_a_recorded_failure_could_be_missing(tmp_path: Path, damaged: str) -> None:
    made = Made(tmp_path)
    if damaged == "scope":
        project = Project.open(made.root)
        create_scope(project, Scope("both", (A, B)))
        (made.root / "environments" / "other.env").unlink()
        create_environment(project, Environment("other", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], scope="both"))
    folder = _failing_in_other(made)
    if damaged == "results":
        (folder / "results.json").write_text("{", encoding="utf-8")
    elif damaged == "inputs":
        (folder / "inputs.json").write_text("{", encoding="utf-8")
    elif damaged == "no inputs":
        (folder / "inputs.json").unlink()
    elif damaged == "journal only":
        (folder / "inputs.json").unlink()
        (folder / "results.json").rename(folder / "results.partial.jsonl")
    elif damaged == "journal":
        inputs = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
        (folder / "inputs.json").write_text(json.dumps({**inputs, "status": "incomplete"}), encoding="utf-8")
        (folder / "results.partial.jsonl").write_text("not a result\n", encoding="utf-8")
    elif damaged == "environment":
        (made.root / "environments" / "other.env").write_text("name: [", encoding="utf-8")
    else:
        (made.root / "scopes" / "both.scope").write_text("name: [", encoding="utf-8")

    code, out, err = _cli("trace-matrix", "--root", str(made.root))

    assert code != 0 and not out, out
    assert "no matrix" in err and "other" in err, err


@needs_gcc
def test_damage_that_cannot_hide_a_failure_leaves_the_matrix(tmp_path: Path) -> None:
    """An older run a newer full run replaced, and coverage, say nothing about pass or fail."""
    made = Made(tmp_path)
    folder = _failing_in_other(made)
    old = folder.parent / "older run"
    shutil.copytree(folder, old)
    (old / "results.json").write_text("{", encoding="utf-8")
    os.utime(old / "inputs.json", ns=(1, 1))
    for document in folder.rglob("*.gcov.json*"):
        document.write_bytes(b"not coverage")

    answer = made.matrix()

    assert rows(answer)["R1"]["verdict"] == "failed"
    assert any("older run" in problem for problem in answer["problems"])


def _link(target: Path, link: Path) -> None:
    """A folder that is really somewhere else: a junction on Windows, which needs no rights."""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _spell_the_same_file(made: Made, spelled: str) -> None:
    """Have ``spelled`` name the file ``A``, or skip where it cannot."""
    if spelled == "src/link.c":
        try:
            (made.root / spelled).symlink_to(made.root / A)
        except OSError:
            pytest.skip("symbolic links need rights here")
    elif not (made.root / spelled).exists():
        pytest.skip("needs a file system that ignores case")


@pytest.mark.parametrize("spelled", ["src/A.c", "src/link.c"])
def test_no_matrix_while_test_cases_spell_a_unit_unlike_the_file(tmp_path: Path, spelled: str) -> None:
    """No environment builds these cases, though one builds their file."""
    made = Made(tmp_path)
    _spell_the_same_file(made, spelled)
    made.tests("a", [case("c.1", spelled, "add", {"a": "1", "b": "2"}, "3", ("R1",))])

    code, out, err = _cli("trace-matrix", "--root", str(made.root))

    assert code != 0 and not out, out
    assert "no matrix" in err and spelled in err and A in err, err


def test_links_that_lead_back_up_are_not_walked_again(tmp_path: Path) -> None:
    made = Made(tmp_path)
    for name in ("again", "more"):
        _link(made.root / "tests", made.root / "tests" / name)

    assert sorted(rows(made.matrix())) == ["R1", "R2", "R4", "R5", "R9"]


@needs_gcc
@pytest.mark.parametrize("spelled", ["src/A.c", "src/link.c"])
def test_no_matrix_while_an_environment_spells_a_unit_unlike_its_results(tmp_path: Path, spelled: str) -> None:
    """``build-run`` records the file as it is on disk, so these results would be left out."""
    made = Made(tmp_path)
    _spell_the_same_file(made, spelled)
    _failing_in_other(made)
    (made.root / "environments" / "other.env").unlink()
    create_environment(
        Project.open(made.root),
        Environment("other", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(spelled, B)),
    )

    code, out, err = _cli("trace-matrix", "--root", str(made.root))

    assert code != 0 and not out, out
    assert "no matrix" in err and spelled in err and A in err, err


@needs_gcc
@pytest.mark.parametrize(
    "left_out",
    [
        "unlistable results", "unlistable tests", "too many results", "linked results", "linked tests",
        "linked results gone", "linked tests gone", "linked output gone",
    ],
)
def test_no_matrix_while_part_of_the_results_or_tests_is_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, left_out: str
) -> None:
    made = Made(tmp_path)
    folder = _failing_in_other(made)
    closed = ""
    if left_out == "unlistable results":
        closed = f"other/results/{unit_key(A)}"
    elif left_out == "unlistable tests":
        (made.root / "tests" / "more").mkdir()
        closed = "tests/more"
    elif left_out == "too many results":
        for copy in ("older", "oldest"):
            shutil.copytree(folder, folder.parent / copy)
        monkeypatch.setattr("ectt.rep.tree._MAX_FILES", 2)
    else:
        place = {
            "linked results": folder,
            "linked tests": made.root / "tests" / "shared",
            "linked output": folder.parents[1],
        }[left_out.removesuffix(" gone")]
        if place.name == "shared":
            place.mkdir()
            made.tests("shared/extra", [case("c.9", B, "twice", {"x": "1"}, "3", ("R1",))])
        outside = tmp_path / "elsewhere"
        shutil.move(place, outside)
        _link(outside, place)
        if left_out.endswith(" gone"):
            outside.rename(tmp_path / "gone")
    if closed:
        scandir = os.scandir

        def refuse(path: Any = ".") -> Any:
            if str(path).replace("\\", "/").endswith(closed):
                raise PermissionError(13, "Permission denied", str(path))
            return scandir(path)

        monkeypatch.setattr(os, "scandir", refuse)

    code, out, err = _cli("trace-matrix", "--root", str(made.root))

    assert code != 0 and not out, out
    assert "no matrix" in err, err
    if left_out.endswith(" gone"):  # the tree says it too, not only drops what was there
        assert _ok("project-tree", "--root", str(made.root))["problems"]


@needs_gcc
def test_what_holds_no_result_or_test_leaves_the_matrix(tmp_path: Path) -> None:
    """A linked data folder, a unit no environment builds any more, and results left under an old spelling."""
    made = Made(tmp_path)
    _failing_in_other(made)
    made.run("other", B, "b")
    results = made.root / "build/ectt/other/results"
    old = results / "old spelling"  # as left by a rename that changed only the case of the name
    shutil.copytree(results / unit_key(A), old)
    inputs = json.loads((old / "inputs.json").read_text(encoding="utf-8"))
    (old / "inputs.json").write_text(json.dumps({**inputs, "unit": "src/A.c"}), encoding="utf-8")
    outside = tmp_path / "vectors"
    outside.mkdir()
    (outside / "vectors.csv").write_text("1,2\n", encoding="utf-8")
    _link(outside, made.root / "tests" / "vectors")
    (made.root / "environments" / "other.env").unlink()
    create_environment(
        Project.open(made.root), Environment("other", "gcc", "host", ENVIRONMENT_FRAMEWORKS[0], sources=(A,))
    )

    assert rows(made.matrix())["R1"]["verdict"] == "failed"

