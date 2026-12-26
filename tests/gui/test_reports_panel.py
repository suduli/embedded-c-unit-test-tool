# verifies: TOOL-UIX-300, TOOL-UIX-010, TOOL-REP-070
"""Reports of the latest results: made by ``report-generate``, shown in the window."""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QDesktopServices
from PySide6.QtPdf import QPdfDocument

from ectt.cli.dispatch import run
from ectt.gui.environments import EnvironmentForm
from ectt.gui.reportspanel import _why_partial
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)
from tests.gui.test_generate_report import UNIT, _wait, made, needs_gcc  # noqa: F401 - ``made`` is a fixture

KINDS = ("html", "pdf", "text", "junit", "lcov", "cobertura")


def _cases(root: Path, second: str = "99") -> None:
    cases = tuple(
        refresh_digest(DataDrivenTestCase(
            case_id=case_id, unit=UNIT, function="add", inputs=TestCaseInputs(parameters={"a": "1", "b": "2"}),
            expected=TestCaseExpected(return_value=wanted), stubs=(), content_digest="",
        ))
        for case_id, wanted in (("c.pass", "3"), ("c.fail", second))
    )
    (root / "tests").mkdir(exist_ok=True)
    save_test_cases_file(TestCasesFile("1", cases), root / "tests" / "calc.tests")


def _ran(window: Any, root: Path, analysis: str) -> None:
    """The two cases built and run through the window."""
    _cases(root)
    assert window.tree.load()
    window.tree.analysis.setText(analysis)
    window.tree.run_all()
    _wait(lambda: not window.tree.running and not window.tree.loading)
    assert list((root / "build").rglob("results.json")), window.tree.console.toPlainText()


def _call(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _report(root: Path, kind: str, *extra: str) -> dict[str, Any]:
    code, out, err = _call("report-generate", "--root", str(root), "--environment", "host", "--kind", kind, *extra)
    assert code == 0, err
    return json.loads(out)  # type: ignore[no-any-return]


def _pdf_text(data: bytes) -> str:
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    document = QPdfDocument()
    document.load(buffer)
    return "\n".join(document.getAllText(page).text() for page in range(document.pageCount()))


@needs_gcc
def test_every_kind_reports_what_the_project_tree_shows(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _ran(window, root, analysis)
    code, out, err = _call("project-tree", "--root", str(root))
    assert code == 0, err
    environment = json.loads(out)["tree"]["children"][0]

    written: dict[str, bytes] = {}
    for kind in KINDS:
        result = _report(root, kind)
        assert result["tests"] == environment["counts"], kind
        assert result["partial"] is False and result["notes"] == []
        path = Path(result["report"])
        assert path.parent.name == "reports" and path.parent.parent.name == "host"
        written[kind] = path.read_bytes()
        assert _report(root, kind)["report"] == str(path) and path.read_bytes() == written[kind], kind

    text = written["text"].decode("utf-8")
    assert "partial: no" in text and "tests: 2 fail=1 pass=1" in text
    assert f"TEST {UNIT}:c.pass pass" in text and f"TEST {UNIT}:c.fail fail" in text
    assert "tool_version: " in text and "compiler: " in text and "executed_at: unknown" not in text
    suite = ElementTree.fromstring(written["junit"]).find("testsuite")
    assert suite is not None and (suite.get("tests"), suite.get("failures")) == ("2", "1")
    assert f"SF:{UNIT}" in written["lcov"].decode() and "\nDA:" in written["lcov"].decode()
    cobertura = ElementTree.fromstring(written["cobertura"])
    assert (cobertura.get("lines-covered"), cobertura.get("lines-valid"), cobertura.get("line-rate")) == ("3", "4", "0.75")
    assert [found.get("filename") for found in cobertura.iter("class")] == [UNIT]
    html = written["html"].decode("utf-8")
    assert UNIT in html and "return a + b;" in html and "c.fail" in html
    pdf = _pdf_text(written["pdf"])
    assert "c.fail fail" in pdf and "c.pass pass" in pdf
    for kind, data in written.items():
        shown = data.decode("utf-8", errors="replace") if kind != "pdf" else pdf
        assert "projekt" not in shown, kind  # the local folder of the project is in no report


@needs_gcc
def test_a_unit_with_no_test_or_no_coverage_is_not_left_out_in_silence(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _ran(window, root, analysis)
    (root / "src" / "other.c").write_text("int other(int x) { return x; }\n", encoding="utf-8")
    assert window.project.save_environment(  # added to the environment, never tested
        EnvironmentForm(name="host", sources_text=f"{UNIT}\nsrc/other.c", coverage="line"), existing=True
    ), window.project.status.text()

    for kind in KINDS:
        result = _report(root, kind)
        assert result["partial"] is True, (kind, result)
        assert any(note.startswith("src/other.c: no test") for note in result["notes"]), (kind, result)
        measured = any(note.startswith("src/other.c: no current coverage") for note in result["notes"])
        assert measured is (kind != "junit"), (kind, result)  # JUnit holds no coverage
    assert "partial: yes" in Path(_report(root, "text")["report"]).read_text(encoding="utf-8")
    assert not any(note.startswith(f"{UNIT}: ") for note in _report(root, "text")["notes"])
    assert _report(root, "text", "--unit", UNIT)["partial"] is False  # the other unit is not in this scope

    (root / UNIT).write_text((root / UNIT).read_text(encoding="utf-8") + "/* changed */\n", encoding="utf-8")
    notes = _report(root, "text")["notes"]
    # The window shows only the first few notes: what a run said must not be pushed out by what was never run.
    first_missing = next(i for i, note in enumerate(notes) if note.startswith("src/other.c: no test"))
    assert any("changed" in note for note in notes[:first_missing]), notes


@needs_gcc
def test_a_result_older_than_its_case_is_not_reported_as_run(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _ran(window, root, analysis)
    _cases(root, second="3")  # edited since the run

    result = _report(root, "text")

    assert result["partial"] is True and result["tests"]["not_run"] == 1 and result["tests"]["fail"] == 0
    text = Path(result["report"]).read_text(encoding="utf-8")
    assert "partial: yes" in text and f"TEST {UNIT}:c.fail not_run" in text


@needs_gcc
def test_what_cannot_be_read_makes_the_report_partial(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _ran(window, root, analysis)
    (root / "tests" / "broken.tests").write_text("not a test file", encoding="utf-8")

    result = _report(root, "text")

    assert result["partial"] is True and any("broken.tests" in note for note in result["notes"]), result
    assert "partial: yes" in Path(result["report"]).read_text(encoding="utf-8")


@needs_gcc
def test_a_source_deleted_since_the_run_is_listed_as_not_available(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    _ran(window, root, analysis)
    (root / UNIT).unlink()

    result = _report(root, "html")

    assert result["partial"] is True and result["tests"]["not_run"] == 2
    assert "source not available" in Path(result["report"]).read_text(encoding="utf-8").lower()


def test_scope_and_refusals(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    _window, root, _analysis = made
    base = ("report-generate", "--root", str(root), "--kind", "text", "--environment")
    for argv, word in (
        ((*base, "target"), "target"),
        ((*base, "host", "--unit", "src/other.c"), "src/other.c"),
        ((*base, "host"), "nothing"),  # never run, no cases: not an empty clean report
    ):
        code, _out, err = _call(*argv)
        assert code != 0 and word in err.lower(), err
    assert not list((root / "build").rglob("*.txt"))

    _cases(root)
    for kind in ("lcov", "cobertura"):  # tests but no coverage: an empty file would look like a clean one
        code, _out, err = _call(*base[:-3], "--kind", kind, "--environment", "host")
        assert code != 0 and "nothing" in err.lower(), err
    result = _report(root, "text", "--unit", UNIT)
    assert result["partial"] is True and result["tests"]["not_run"] == 2
    assert "TEST c.fail not_run" in Path(result["report"]).read_text(encoding="utf-8")


def _choose(combo: Any, value: str) -> None:
    index = combo.findData(value)
    assert index >= 0, [combo.itemData(i) for i in range(combo.count())]
    combo.setCurrentIndex(index)


def _generate(window: Any, kind: str) -> None:
    _choose(window.reports.kind, kind)
    window.reports.generate_button.click()
    _wait(lambda: not window.reports.running)


@needs_gcc
def test_the_panel_generates_shows_and_lists_each_kind(made, monkeypatch) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, analysis = made
    opened: list[str] = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    _ran(window, root, analysis)
    panel = window.reports
    assert window.tabs.indexOf(panel) >= 0 and panel.environment.currentText() == "host"

    for kind in ("text", "junit", "lcov", "cobertura"):
        _generate(window, kind)
        assert panel.shown is not None and panel.viewer.currentWidget() is panel.browser, panel.message.text()
        assert panel.browser.toPlainText().strip() == panel.shown.read_text(encoding="utf-8").strip()
    _generate(window, "html")
    assert panel.viewer.currentWidget() is panel.browser and "return a + b;" in panel.browser.toPlainText()
    missed = panel.browser.document().find("return 0;").charFormat()
    assert missed.background().color().name() == "#ffcccc"  # the line the cases never ran
    _generate(window, "pdf")
    assert panel.viewer.currentWidget() is panel.pdf_view and panel.document.pageCount() >= 1
    assert "c.fail" in panel.document.getAllText(0).text()
    _generate(window, "pdf")  # again, while it is shown
    assert panel.document.pageCount() >= 1, panel.message.text()

    listed = [panel.recent.item(i).text() for i in range(panel.recent.count())]
    assert len(listed) == 6 and listed[0].endswith(".pdf")
    panel.recent.setCurrentRow(next(i for i, name in enumerate(listed) if name.endswith(".txt")))
    assert panel.viewer.currentWidget() is panel.browser and "partial: no" in panel.browser.toPlainText()
    panel.open_outside.click()
    assert [Path(p).name for p in opened] == ["environment.txt"]

    _choose(panel.unit, UNIT)
    _generate(window, "text")
    assert "TEST c.pass pass" in panel.browser.toPlainText() and panel.recent.count() == 7


def test_a_partial_report_says_why_without_listing_every_reason() -> None:
    said = _why_partial([f"note {number}" for number in range(8)])
    assert "note 4" in said and "note 5" not in said and "3 more" in said
    assert "current result" in _why_partial([])


def test_a_report_that_is_refused_shows_nothing_old(made) -> None:  # type: ignore[no-untyped-def]  # noqa: F811
    window, root, _analysis = made
    _cases(root)
    assert window.tree.load()
    panel = window.reports
    _generate(window, "text")
    assert "not_run" in panel.browser.toPlainText() and panel.shown is not None

    (root / "environments" / "host.env").unlink()
    _generate(window, "text")

    assert panel.shown is None and panel.browser.toPlainText() == "" and "host" in panel.message.text()
    assert not panel.open_outside.isEnabled()
