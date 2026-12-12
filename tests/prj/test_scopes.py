# implements: TOOL-UIX-080
"""The scope store: shape checks, files, listing, hostile input."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.prj.environments import EnvironmentRefusal
from ectt.prj.project import Project
from ectt.prj.scopes import Scope, create_scope, list_scopes, read_scope


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project.create(tmp_path / "p", name="demo", source_roots=["src"])


def test_a_scope_is_written_canonically_and_read_back(project: Project) -> None:
    """verifies: TOOL-UIX-080"""
    create_scope(project, Scope("drv", ("src/b.c", "src/a.c")))
    assert (project.root / "scopes" / "drv.scope").read_text(encoding="utf-8") == (
        '"schema_version": "1"\n"name": "drv"\n"members":\n  - "src/b.c"\n  - "src/a.c"\n'
    )
    assert read_scope(project, "drv") == Scope("drv", ("src/b.c", "src/a.c"))


@pytest.mark.parametrize(
    ("scope", "reason"),
    [
        (Scope("one", ("src/a.c",)), "scope_too_small"),
        (Scope("dup", ("src/a.c", "src/a.c")), "duplicate_member"),
        (Scope("out", ("src/a.c", "other/b.c")), "member_outside_source_roots"),
        (Scope("abs", ("src/a.c", "/etc/passwd")), "invalid_member_path"),
        (Scope("bad name", ("src/a.c", "src/b.c")), "invalid_scope_name"),
        (Scope("a\n", ("src/a.c", "src/b.c")), "invalid_scope_name"),
        (Scope("NUL", ("src/a.c", "src/b.c")), "reserved_scope_name"),
    ],
)
def test_bad_scopes_are_refused_by_name(project: Project, scope: Scope, reason: str) -> None:
    """verifies: TOOL-UIX-080 - nothing malformed reaches disk."""
    with pytest.raises(EnvironmentRefusal) as refused:
        create_scope(project, scope)
    assert refused.value.reason == reason
    assert not (project.root / "scopes").exists()


def test_an_existing_scope_or_case_twin_is_refused(project: Project) -> None:
    """verifies: TOOL-UIX-080"""
    create_scope(project, Scope("drv", ("src/a.c", "src/b.c")))
    for name, reason in (("drv", "scope_exists"), ("DRV", "scope_name_collision")):
        with pytest.raises(EnvironmentRefusal) as refused:
            create_scope(project, Scope(name, ("src/a.c", "src/b.c")))
        assert refused.value.reason == reason


def test_listing_keeps_a_bad_file_visible(project: Project) -> None:
    """verifies: TOOL-UIX-080"""
    create_scope(project, Scope("b", ("src/a.c", "src/b.c")))
    (project.root / "scopes" / "a.scope").write_text('"schema_version": "2"\n"name": "a"\n', encoding="utf-8")
    (project.root / "scopes" / "c.scope").write_bytes(b"\xff\xfe\x00")
    entries = list_scopes(project)
    assert [e.name for e in entries] == ["a", "b", "c"]
    assert [e.problem for e in entries] == ["unsupported_schema_version", "", "unreadable"]


def test_a_hand_edited_file_with_a_too_small_member_list_is_refused(project: Project) -> None:
    """verifies: TOOL-UIX-080 - reading re-checks what writing checks."""
    (project.root / "scopes").mkdir()
    (project.root / "scopes" / "x.scope").write_text(
        '"schema_version": "1"\n"name": "x"\n"members":\n  - "src/a.c"\n', encoding="utf-8"
    )
    with pytest.raises(EnvironmentRefusal) as refused:
        read_scope(project, "x")
    assert refused.value.reason == "scope_too_small"


def test_case_variants_a_dotted_suffix_and_an_oversized_list_are_refused(project: Project) -> None:
    """verifies: TOOL-UIX-080 - what writing accepts, reading accepts."""
    cases = [
        (Scope("ct", ("src/a.c", "src/A.c")), "duplicate_member"),
        (Scope("a.scope", ("src/a.c", "src/b.c")), "invalid_scope_name"),
        (Scope("big", tuple(f"src/{'x' * 180}{i}.c" for i in range(400))), "scope_too_large"),
    ]
    for scope, reason in cases:
        with pytest.raises(EnvironmentRefusal) as refused:
            create_scope(project, scope)
        assert reason in {r for _, r in refused.value.problems}
    assert not (project.root / "scopes").exists()
