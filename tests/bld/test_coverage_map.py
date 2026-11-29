# implements: TOOL-COV-050
"""Unit-path to gcov file-name mapping: absolute, relative, collisions refused."""

from __future__ import annotations

import pytest

from ectt.bld.coverage_map import GcovFileMapError, map_unit_path_to_gcov_file
from ectt.bld.errors import BldError
from ectt.cov.model import GcovDocument, GcovFile


def _document(names: list[str], working_directory: str | None = None) -> GcovDocument:
    return GcovDocument(
        format_version="708r",
        gcc_version="14.4.0",
        data_file="run.gcda",
        files=tuple(GcovFile(file=name) for name in names),
        current_working_directory=working_directory,
    )


def test_a_relative_name_matching_the_unit_path_is_selected() -> None:
    """The captured gcc14 form: the compiler was invoked with a bare name."""
    document = _document(["helper.c", "mcdc.c"], working_directory="/w")
    assert map_unit_path_to_gcov_file("mcdc.c", document) == "mcdc.c"


def test_an_absolute_name_is_resolved_through_the_recorded_working_directory() -> None:
    document = _document(["/w/src/uut.c"], working_directory="/w")
    assert map_unit_path_to_gcov_file("src/uut.c", document) == "/w/src/uut.c"


def test_an_absolute_name_is_resolved_through_the_project_root() -> None:
    document = _document(["/w/proj/src/uut.c"], working_directory=None)
    assert map_unit_path_to_gcov_file("src/uut.c", document, root="/w/proj") == "/w/proj/src/uut.c"


def test_normalization_collapses_dot_segments_and_backslashes() -> None:
    document = _document(["./src/uut.c"])
    assert map_unit_path_to_gcov_file("src\\./uut.c", document) == "./src/uut.c"


def test_windows_drive_letters_are_stripped_on_both_sides() -> None:
    """A Windows-authored unit path and root still resolve; without a root it refuses."""
    document = _document(["E:/proj/src/uut.c"])
    assert map_unit_path_to_gcov_file("src\\uut.c", document, root="E:/proj") == "E:/proj/src/uut.c"
    with pytest.raises(GcovFileMapError):
        map_unit_path_to_gcov_file("src\\uut.c", document)


def test_a_basename_collision_with_other_paths_is_refused_never_guessed() -> None:
    """util.c is recorded under src/b; the unit is src/a/util.c — no match."""
    document = _document(["src/b/util.c", "other.c"])
    with pytest.raises(GcovFileMapError) as refused:
        map_unit_path_to_gcov_file("src/a/util.c", document)
    assert refused.value.reason == "no_match"
    assert "src/b/util.c" in refused.value.message


def test_two_ambiguous_matches_are_refused() -> None:
    """One document listing the same unit relatively and absolutely cannot be told apart."""
    document = _document(["mcdc.c", "/w/mcdc.c"], working_directory="/w")
    with pytest.raises(GcovFileMapError) as refused:
        map_unit_path_to_gcov_file("mcdc.c", document)
    assert refused.value.reason == "ambiguous_match"


def test_no_match_at_all_names_the_unit() -> None:
    with pytest.raises(GcovFileMapError) as refused:
        map_unit_path_to_gcov_file("mcdc.c", _document(["other.c"]))
    assert refused.value.reason == "no_match"
    assert refused.value.unit == "mcdc.c"


def test_an_unresolvable_absolute_name_without_cwd_or_root_is_no_match() -> None:
    document = _document(["/elsewhere/src/uut.c"], working_directory=None)
    with pytest.raises(GcovFileMapError) as refused:
        map_unit_path_to_gcov_file("src/uut.c", document)
    assert refused.value.reason == "no_match"


def test_an_empty_unit_path_is_refused() -> None:
    with pytest.raises(GcovFileMapError) as refused:
        map_unit_path_to_gcov_file("", _document(["mcdc.c"]))
    assert refused.value.reason == "no_match"


def test_the_refusal_is_a_named_build_error() -> None:
    with pytest.raises(BldError):
        map_unit_path_to_gcov_file("mcdc.c", _document(["other.c"]))
