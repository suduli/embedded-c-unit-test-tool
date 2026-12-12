# implements: TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100
"""The environment store: shape checks, files, listing, selection, deletion."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.prj.environments import (
    ENVIRONMENT_COVERAGE,
    ENVIRONMENT_FRAMEWORKS,
    ENVIRONMENT_TARGETS,
    ENVIRONMENT_TOOLCHAINS,
    Environment,
    EnvironmentRefusal,
    create_environment,
    delete_environment,
    list_environments,
    read_environment,
    select_environments,
    update_environment,
)
from ectt.prj.errors import (
    ProjectError,
    ProjectLocationError,
    UnsupportedSchemaVersionError,
)
from ectt.prj.project import Project


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project.create(tmp_path / "p", name="demo", source_roots=["src"], output_root="build/ectt")


def _env(name: str = "adc.host", **overrides: object) -> Environment:
    fields: dict[str, object] = {
        "name": name, "toolchain": "gcc", "target": "host", "framework": "unity",
        "coverage": "branch", "sources": ("src/adc.c",),
    }
    fields.update(overrides)
    return Environment(**fields)  # type: ignore[arg-type]


def test_vocabulary_matches_the_packages_it_copies() -> None:
    """verifies: TOOL-UIX-070 - prj may not import these packages, so the copies are pinned."""
    from ectt.cli.coverage_run import REQUESTED_KINDS
    from ectt.gen.backends import CMOCKA_BACKEND_ID, UNITY_BACKEND_ID
    from ectt.ing.linkplan import KNOWN_TOOLCHAINS

    assert set(ENVIRONMENT_TOOLCHAINS) == set(KNOWN_TOOLCHAINS)
    assert set(ENVIRONMENT_FRAMEWORKS) == {UNITY_BACKEND_ID, CMOCKA_BACKEND_ID}
    assert set(ENVIRONMENT_COVERAGE) == {"none", *REQUESTED_KINDS}
    assert set(ENVIRONMENT_TARGETS) == {"host", "embedded"}


def test_create_writes_the_canonical_file_and_reads_back(project: Project) -> None:
    """verifies: TOOL-UIX-070 - all five choices are stored, in the same bytes every time."""
    create_environment(project, _env())
    path = project.root / "environments" / "adc.host.env"
    assert path.read_text(encoding="utf-8") == (
        '"schema_version": "1"\n"name": "adc.host"\n"sources":\n  - "src/adc.c"\n'
        '"toolchain": "gcc"\n"target": "host"\n"coverage": "branch"\n"framework": "unity"\n'
    )
    assert read_environment(project, "adc.host") == _env()


def test_a_scope_environment_round_trips(project: Project) -> None:
    """verifies: TOOL-UIX-070 - a test scope can stand in for the source list."""
    create_environment(project, _env("scoped", sources=(), scope="adc"))
    assert read_environment(project, "scoped").scope == "adc"


def test_update_is_a_byte_no_op_when_nothing_changes(project: Project) -> None:
    """verifies: TOOL-UIX-060 - saving without a change leaves the file alone."""
    create_environment(project, _env())
    path = project.root / "environments" / "adc.host.env"
    before = path.read_bytes()
    update_environment(project, _env())
    assert path.read_bytes() == before
    update_environment(project, _env(coverage="mcdc"))
    assert read_environment(project, "adc.host").coverage == "mcdc"


def test_refusals_name_every_problem_at_once(project: Project) -> None:
    """verifies: TOOL-UIX-070 - the wizard can show all problems in one go."""
    bad = _env("x", toolchain="tcc", target="moon", framework="junit", coverage="all", sources=("/abs", "src/a.c", "src/a.c"))
    with pytest.raises(EnvironmentRefusal) as refused:
        create_environment(project, bad)
    fields = {(f, r) for f, r in refused.value.problems}
    assert {("toolchain", "unknown_toolchain"), ("target", "unknown_target"), ("framework", "unknown_framework"),
            ("coverage", "unknown_coverage"), ("sources", "invalid_source_path"), ("sources", "duplicate_source")} <= fields
    assert not (project.root / "environments").exists()


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"sources": ()}, "source_selection_missing"),
        ({"scope": "adc"}, "source_selection_ambiguous"),
        ({"sources": ("other/adc.c",)}, "source_outside_source_roots"),
    ],
)
def test_source_selection_rules(project: Project, overrides: dict[str, object], reason: str) -> None:
    """verifies: TOOL-UIX-070"""
    with pytest.raises(EnvironmentRefusal) as refused:
        create_environment(project, _env(**overrides))
    assert refused.value.reason == reason


@pytest.mark.parametrize(
    ("name", "reason"),
    [("a\n", "invalid_environment_name"), ("", "invalid_environment_name"), ("../x", "invalid_environment_name"),
     ("a b", "invalid_environment_name"), ("x" * 65, "invalid_environment_name"), ("trail.", "invalid_environment_name"),
     ("NUL", "reserved_environment_name"), ("com1.host", "reserved_environment_name")],
)
def test_names_are_refused_by_name(project: Project, name: str, reason: str) -> None:
    """verifies: TOOL-UIX-060 - a trailing newline, a path or a Windows device name never reaches disk."""
    with pytest.raises(EnvironmentRefusal) as refused:
        create_environment(project, _env(name))
    assert refused.value.reason == reason


def test_a_name_that_exists_or_differs_only_in_case_is_refused(project: Project) -> None:
    """verifies: TOOL-UIX-100 - two environments never share a directory on a case-insensitive disk."""
    create_environment(project, _env())
    with pytest.raises(EnvironmentRefusal) as same:
        create_environment(project, _env())
    assert same.value.reason == "environment_exists"
    with pytest.raises(EnvironmentRefusal) as twin:
        create_environment(project, _env("ADC.host"))
    assert twin.value.reason == "environment_name_collision"


def test_update_and_delete_of_an_unknown_environment_are_refused(project: Project) -> None:
    """verifies: TOOL-UIX-100"""
    for action in (lambda: update_environment(project, _env()), lambda: delete_environment(project, "adc.host")):
        with pytest.raises(EnvironmentRefusal) as refused:
            action()
        assert refused.value.reason == "unknown_environment"


def test_listing_keeps_a_bad_file_visible_and_sorted(project: Project) -> None:
    """verifies: TOOL-UIX-100 - one unreadable file does not hide the others."""
    create_environment(project, _env("b.host"))
    create_environment(project, _env("a.host"))
    (project.root / "environments" / "c.env").write_text('"schema_version": "2"\n"name": "c"\n', encoding="utf-8")
    (project.root / "environments" / "d.env").write_text('"schema_version": "1"\n"name": "other"\n', encoding="utf-8")
    entries = list_environments(project)
    assert [e.name for e in entries] == ["a.host", "b.host", "c", "d"]
    assert [bool(e.environment) for e in entries] == [True, True, False, False]
    assert entries[2].problem == "unsupported_schema_version"
    assert entries[3].problem == "name_mismatch"
    with pytest.raises(UnsupportedSchemaVersionError):
        read_environment(project, "c")


def test_an_unknown_field_is_refused_by_name(project: Project) -> None:
    """verifies: TOOL-UIX-070 - nothing is silently dropped."""
    (project.root / "environments").mkdir()
    (project.root / "environments" / "x.env").write_text(
        '"schema_version": "1"\n"name": "x"\n"bogus": "1"\n', encoding="utf-8"
    )
    with pytest.raises(EnvironmentRefusal) as refused:
        read_environment(project, "x")
    assert refused.value.reason == "unknown_field"


def test_selection_is_fail_closed_and_ordered(project: Project) -> None:
    """verifies: TOOL-UIX-100 - a run over a subset never starts partially, in a fixed order."""
    for name in ("b.host", "a.host", "c.host"):
        create_environment(project, _env(name))
    assert [e.name for e in select_environments(project, ["c.host", "a.host"])] == ["a.host", "c.host"]
    with pytest.raises(EnvironmentRefusal) as bad:
        select_environments(project, ["a.host", "nope", "b.host"])
    assert bad.value.problems == (("nope", "unknown_environment"),)
    with pytest.raises(EnvironmentRefusal) as empty:
        select_environments(project, [])
    assert empty.value.reason == "empty_selection"
    with pytest.raises(EnvironmentRefusal) as dup:
        select_environments(project, ["a.host", "a.host"])
    assert ("names", "duplicate_selection") in dup.value.problems


def test_delete_removes_only_the_file_and_rolls_back(project: Project) -> None:
    """verifies: TOOL-UIX-060 - deleting is journalled; build outputs are not touched."""
    create_environment(project, _env())
    outputs = project.root / "build" / "ectt" / "adc.host" / "build"
    outputs.mkdir(parents=True)
    (outputs / "keep.o").write_bytes(b"x")
    path = project.root / "environments" / "adc.host.env"
    before = path.read_bytes()
    with pytest.raises(RuntimeError), project.transaction():
        delete_environment(project, "adc.host")
        assert not path.exists()
        raise RuntimeError("fail after the delete")
    assert path.read_bytes() == before
    delete_environment(project, "adc.host")
    assert not path.exists() and (outputs / "keep.o").exists()


def test_delete_file_refuses_user_source_directories_and_links(project: Project, tmp_path: Path) -> None:
    """verifies: TOOL-UIX-060 - the project store never removes user source."""
    (project.root / "src").mkdir()
    (project.root / "src" / "a.c").write_text("int a;", encoding="utf-8")
    with pytest.raises(ProjectLocationError):
        project.delete_file("src/a.c")
    (project.root / "environments").mkdir()
    (project.root / "environments" / "d.env").mkdir()
    with pytest.raises(ProjectError) as is_dir:
        project.delete_file("environments/d.env")
    assert is_dir.value.reason == "is_directory"
    target = tmp_path / "outside.txt"
    target.write_text("keep", encoding="utf-8")
    link = project.root / "environments" / "l.env"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("no symlink privilege")
    with pytest.raises(ProjectError) as is_link:
        project.delete_file("environments/l.env")
    assert is_link.value.reason == "is_symlink" and target.read_text(encoding="utf-8") == "keep"


def test_a_project_root_dotenv_is_not_treated_as_an_environment(project: Project) -> None:
    """verifies: TOOL-UIX-060 - the kind is not registered by suffix, so a .env of the user's own is left alone."""
    (project.root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    assert project.registry.find_by_filename(".env") is None
    assert list_environments(project) == []
