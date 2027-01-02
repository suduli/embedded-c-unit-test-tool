# implements: TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100
"""Project and environment management through the engine operations, without Qt."""

from __future__ import annotations

from pathlib import Path

from ectt.gui.engine import call
from ectt.gui.environments import CHOICES, EnvironmentForm, ProjectSession
from ectt.prj import environments as engine_vocabulary


def test_dropdowns_offer_exactly_the_engine_vocabulary() -> None:
    """verifies: TOOL-UIX-070 - a choice the window offers is one the engine accepts."""
    assert CHOICES["toolchain"] == engine_vocabulary.ENVIRONMENT_TOOLCHAINS
    assert CHOICES["framework"] == engine_vocabulary.ENVIRONMENT_FRAMEWORKS
    assert "mcdc" in CHOICES["coverage"] and "embedded" in CHOICES["target"]


def test_form_builds_the_command_the_engine_expects() -> None:
    """verifies: TOOL-UIX-070"""
    form = EnvironmentForm(name=" a.host ", sources_text="src/a.c\n\n  src/b.c  \n", coverage="branch")
    assert form.sources() == ["src/a.c", "src/b.c"]
    argv = form.argv("/p")
    assert argv[argv.index("--name") + 1] == "a.host"
    assert argv[argv.index("--sources") + 1] == '["src/a.c", "src/b.c"]'
    assert "--scope" not in argv


def test_create_open_close_and_edit_a_project_with_two_environments(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-060 - create, open, save, close; TOOL-UIX-100 - several environments."""
    session = ProjectSession()
    assert session.create(str(tmp_path / "p"), "demo", ["src"]).ok and session.is_open
    for name in ("b.host", "a.host"):
        assert session.save(EnvironmentForm(name=name, sources_text="src/a.c"), existing=False).ok
    assert [e["name"] for e in session.environments()] == ["a.host", "b.host"]

    assert session.save(EnvironmentForm(name="a.host", sources_text="src/a.c", coverage="line"), existing=True).ok
    reopened = ProjectSession()
    assert reopened.open(str(tmp_path / "p")).ok and reopened.name == "demo" and reopened.source_roots == ["src"]
    first = reopened.environments()[0]
    assert EnvironmentForm.from_environment(first["environment"]).coverage == "line"  # type: ignore[arg-type]

    session.close()
    assert not session.is_open and session.environments() == []


def test_a_refusal_shows_the_engine_reason_and_leaves_the_project_alone(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-070 - the same reason a terminal prints."""
    session = ProjectSession()
    session.create(str(tmp_path / "p"), "", ["src"])
    bad = session.save(EnvironmentForm(name="x", toolchain="tcc", sources_text="src/a.c"), existing=False)
    assert not bad.ok and "unknown_toolchain" in bad.error
    assert session.environments() == []
    assert not session.create(str(tmp_path / "p")).ok


def test_ticked_subset_is_checked_by_the_engine_and_a_bad_one_refuses_all(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-100 - a selection is all usable or refused with every problem named."""
    session = ProjectSession()
    session.create(str(tmp_path / "p"), "", ["src"])
    for name in ("a.host", "b.host"):
        session.save(EnvironmentForm(name=name, sources_text="src/a.c"), existing=False)
    session.tick("b.host", True)
    session.tick("a.host", True)
    ok = session.check_selection()
    assert ok.ok and [e["name"] for e in ok.data["environments"]] == ["a.host", "b.host"]
    assert session.delete("a.host").ok and "a.host" not in session.ticked
    session.tick("gone", True)
    refused = session.check_selection()
    assert not refused.ok and "unknown_environment" in refused.error


def test_engine_call_reports_a_refusal_without_raising() -> None:
    """verifies: TOOL-UIX-010"""
    result = call(["project-show", "--root", "no-such-dir-for-ectt-test"])
    assert not result.ok and result.data is None and result.error.startswith("The project could not be used.")
