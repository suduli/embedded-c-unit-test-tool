# implements: TOOL-UIX-060, TOOL-UIX-070, TOOL-UIX-100
"""The project and environment commands: what the desktop application calls."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS


def _ectt(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _env_args(root: Path, name: str, *extra: str) -> tuple[str, ...]:
    return ("--root", str(root), "--name", name, "--toolchain", "gcc", "--target", "host",
            "--framework", "unity", "--sources", '["src/a.c"]', *extra)


def test_create_open_edit_select_and_delete_through_the_commands(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-060 - create, open, save and close; TOOL-UIX-100 - several environments, a subset."""
    root = tmp_path / "p"
    code, out, _ = _ectt("project-create", "--root", str(root), "--name", "demo", "--source-roots", '["src"]')
    assert code == EXIT_SUCCESS and json.loads(out)["name"] == "demo"
    assert json.loads(_ectt("project-show", "--root", str(root))[1])["source_roots"] == ["src"]

    for name in ("b.host", "a.host"):
        assert _ectt("environment-create", *_env_args(root, name))[0] == EXIT_SUCCESS
    assert _ectt("environment-update", *_env_args(root, "a.host", "--coverage", "line"))[0] == EXIT_SUCCESS

    listing = json.loads(_ectt("environment-list", "--root", str(root))[1])["environments"]
    assert [e["name"] for e in listing] == ["a.host", "b.host"]
    assert listing[0]["environment"]["coverage"] == "line"

    code, out, _ = _ectt("environment-list", "--root", str(root), "--names", '["b.host","a.host"]')
    assert code == EXIT_SUCCESS and [e["name"] for e in json.loads(out)["environments"]] == ["a.host", "b.host"]

    code, out, err = _ectt("environment-list", "--root", str(root), "--names", '["a.host","nope"]')
    assert code != EXIT_SUCCESS and out == "" and "unknown_environment" in err

    assert _ectt("environment-delete", "--root", str(root), "--name", "a.host")[0] == EXIT_SUCCESS
    assert [e["name"] for e in json.loads(_ectt("environment-list", "--root", str(root))[1])["environments"]] == ["b.host"]


def test_refusals_exit_non_zero_with_the_reason(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-070 - the window shows the same reason a terminal does."""
    root = tmp_path / "p"
    _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')
    code, _, err = _ectt("project-create", "--root", str(root))
    assert code != EXIT_SUCCESS and "project_already_exists" in err
    code, _, err = _ectt("environment-create", "--root", str(root), "--name", "x", "--toolchain", "tcc",
                         "--target", "host", "--framework", "unity", "--sources", '["src/a.c"]')
    assert code != EXIT_SUCCESS and "unknown_toolchain" in err
    code, _, err = _ectt("environment-create", "--root", str(root), "--name", "x", "--toolchain", "gcc",
                         "--target", "host", "--framework", "unity", "--sources", "not json")
    assert code != EXIT_SUCCESS and "invalid_json_list" in err


def test_environment_check_is_unchanged_and_the_new_names_are_distinct() -> None:
    """verifies: TOOL-UIX-010 - the host probe keeps its name and meaning."""
    from ectt.api.catalogue import default_catalogue

    names = set(default_catalogue().names())
    assert {"environment-check", "environment-create", "environment-update", "environment-delete",
            "environment-list", "project-create", "project-show"} <= names
    assert [a.name for a in default_catalogue().get("environment-check").arguments] == []


def test_an_empty_selection_is_refused_not_turned_into_a_full_listing(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-100 - deselecting everything never runs everything."""
    root = tmp_path / "p"
    _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')
    _ectt("environment-create", *_env_args(root, "a.host"))
    for names in ("[]", ""):
        code, out, err = _ectt("environment-list", "--root", str(root), "--names", names)
        assert code != EXIT_SUCCESS and out == "" and "empty_selection" in err
    code, _, err = _ectt("environment-list", "--root", str(root), "--names", '["a.host","a.host"]')
    assert code != EXIT_SUCCESS and "duplicate_selection" in err


def test_update_can_discard_comments_when_asked(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-060 - the window can repair a hand-annotated file through the same command."""
    root = tmp_path / "p"
    _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')
    _ectt("environment-create", *_env_args(root, "a.host"))
    path = root / "environments" / "a.host.env"
    path.write_text(path.read_text(encoding="utf-8") + "# note\n", encoding="utf-8")
    assert _ectt("environment-update", *_env_args(root, "a.host"))[0] != EXIT_SUCCESS
    assert _ectt("environment-update", *_env_args(root, "a.host", "--discard-comments"))[0] == EXIT_SUCCESS


def test_the_sanitizers_are_saved_and_an_environment_without_them_reads_as_before(tmp_path: Path) -> None:
    """Plan 4.6 (#505): the choice is kept in the environment file, and only when it is on."""
    root = tmp_path / "p"
    _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')
    assert _ectt("environment-create", *_env_args(root, "a"))[0] == EXIT_SUCCESS
    path = root / "environments" / "a.env"
    assert "sanitize" not in path.read_text(encoding="utf-8")

    assert _ectt("environment-update", *_env_args(root, "a", "--sanitize"))[0] == EXIT_SUCCESS
    assert '"sanitize": "true"' in path.read_text(encoding="utf-8")
    (entry,) = json.loads(_ectt("environment-list", "--root", str(root))[1])["environments"]
    assert entry["environment"]["sanitize"] is True

    code, _, err = _ectt("environment-create", "--root", str(root), "--name", "m", "--toolchain", "msvc",
                         "--target", "host", "--framework", "unity", "--sources", '["src/a.c"]', "--sanitize")
    assert code != EXIT_SUCCESS and "sanitize_needs_host_gcc" in err

    path.write_text(path.read_text(encoding="utf-8").replace('"sanitize": "true"', '"sanitize": "yes"'), encoding="utf-8")
    (entry,) = json.loads(_ectt("environment-list", "--root", str(root))[1])["environments"]
    assert entry["problem"] == "invalid_sanitize"
