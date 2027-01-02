# implements: TOOL-UIX-080
"""Scope creation and the dependency preview through the engine operations, without Qt."""

from __future__ import annotations

from pathlib import Path

from ectt.gui.engine import call
from ectt.gui.scopes import ScopeSession, render_preview
from tests.cli.test_scope_commands import _analysis


def test_loading_lists_units_ticking_changes_the_preview_and_saving_writes_the_scope(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - the stubbing consequence is shown before the scope is saved."""
    analysis = _analysis(tmp_path)
    root = tmp_path / "p"
    assert call(["project-create", "--root", str(root), "--source-roots", '["src"]']).ok

    session = ScopeSession()
    assert session.load(str(analysis)).ok and session.available == ["a.c", "b.c"]
    session.tick("a.c", True)
    assert [s["symbol"] for s in session.preview().data["external"]] == ["b", "e"]
    session.tick("b.c", True)
    view = session.preview().data
    assert [s["symbol"] for s in view["external"]] == ["e"] and view["intra_scope"][0]["callee"] == "b"
    text = render_preview(view)
    assert "Needs a stub (external) (1)\n  e  <- a.c" in text and "Linked from members (intra-scope) (1)" in text

    refused = session.save(str(root), "drv")  # a.c, b.c are not under the project's source root "src"
    assert not refused.ok and "member_outside_source_roots" in refused.error


def test_a_bad_analysis_file_is_reported_not_raised(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080"""
    session = ScopeSession()
    result = session.load(str(tmp_path / "missing.json"))
    assert not result.ok and session.available == [] and result.error.startswith("The analysis could not be done.")


def test_a_scope_of_ticked_units_is_saved_and_listed(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - save writes scopes/<name>.scope through scope-create."""
    analysis = _analysis(tmp_path)
    root = tmp_path / "p"
    assert call(["project-create", "--root", str(root)]).ok
    session = ScopeSession()
    session.load(str(analysis))
    session.tick("b.c", True)
    session.tick("a.c", True)
    assert session.save(str(root), " drv ").ok
    assert [(s["name"], s["members"]) for s in ScopeSession.existing(str(root))] == [("drv", ["a.c", "b.c"])]
    session.tick("a.c", False)
    assert not session.save(str(root), "one").ok


def test_ticks_are_dropped_when_another_analysis_is_loaded_and_kept_on_a_reload(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - a selection made on one analysis is never saved against another."""
    first = _analysis(tmp_path / "one")
    second = _analysis(tmp_path / "two")
    session = ScopeSession()
    session.load(str(first))
    session.tick("a.c", True)
    session.load(str(first))
    assert session.ticked == {"a.c"}
    session.load(str(second))
    assert session.ticked == set()
