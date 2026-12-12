# implements: TOOL-UIX-080, TOOL-ING-140, TOOL-ING-180
"""scope-preview, scope-create and scope-list through the command line entry point."""

from __future__ import annotations

import io
import json
from pathlib import Path

from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.persist import assemble_analysis_model, write_analysis_model
from ectt.cli.dispatch import run
from ectt.cli.exit_codes import EXIT_SUCCESS
from ectt.core.determinism import FixedClock
from ectt.core.fs import OutputRoot


def _ectt(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _analysis(tmp_path: Path) -> Path:
    sources = {"a.c": b"int b(int);\nint e(int);\nint a(int v) { return b(v) + e(v); }\n", "b.c": b"int b(int v) { return v; }\n"}
    units = []
    for name, code in sources.items():
        ptu = parse(name, args=["-std=gnu89"], unsaved_files=[(name, code)])
        units.append(extract_interfaces(ptu))
    model = assemble_analysis_model(
        units, clock=FixedClock("2026-11-18T00:00:00Z"), input_digests=dict.fromkeys(sources, "0" * 64),
        tool_version="test", front_end="libclang",
    )
    return write_analysis_model(OutputRoot(tmp_path / "out", source_roots=[tmp_path / "src"]), "analysis.json", model)


def test_preview_then_create_then_list(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - the classification is shown first, then the scope is saved."""
    analysis = _analysis(tmp_path)
    code, out, err = _ectt("scope-preview", "--analysis", str(analysis), "--members", '["a.c","b.c"]')
    assert code == EXIT_SUCCESS, err
    view = json.loads(out)
    assert view["intra_scope"] == [{"callee": "b", "callers": ["a.c"]}]
    assert view["external"] == [{"symbol": "e", "callers": ["a.c"]}]
    assert view["conflicts"] == [] and view["unanalysed"] == []
    assert view["available"] == ["a.c", "b.c"] and view["failed"] == []

    root = tmp_path / "p"
    assert _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')[0] == EXIT_SUCCESS
    assert _ectt("scope-create", "--root", str(root), "--name", "drv", "--members", '["src/a.c","src/b.c"]')[0] == EXIT_SUCCESS
    listing = json.loads(_ectt("scope-list", "--root", str(root))[1])["scopes"]
    assert listing == [{"members": ["src/a.c", "src/b.c"], "name": "drv", "problem": ""}]


def test_refusals_name_the_reason(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080"""
    root = tmp_path / "p"
    _ectt("project-create", "--root", str(root), "--source-roots", '["src"]')
    code, _, err = _ectt("scope-create", "--root", str(root), "--name", "one", "--members", '["src/a.c"]')
    assert code != EXIT_SUCCESS and "scope_too_small" in err
    code, _, err = _ectt("scope-create", "--root", str(root), "--name", "x", "--members", "not json")
    assert code != EXIT_SUCCESS and "invalid_json_list" in err
    code, _, err = _ectt("scope-preview", "--analysis", str(tmp_path / "missing.json"), "--members", '["a.c"]')
    assert code != EXIT_SUCCESS and err.startswith("ectt: error:")


def test_preview_reads_members_as_project_relative_posix_paths(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - Windows and ./ spellings give the same preview as the plain one."""
    analysis = _analysis(tmp_path)
    plain = _ectt("scope-preview", "--analysis", str(analysis), "--members", '["a.c","b.c"]')[1]
    for members in ('["./a.c","b.c"]', '["a.c","./b.c"]'):
        assert _ectt("scope-preview", "--analysis", str(analysis), "--members", members)[1] == plain


def test_preview_refuses_a_bad_or_repeated_member_and_flags_a_scope_that_is_too_small(tmp_path: Path) -> None:
    """verifies: TOOL-UIX-080 - the preview never shows a scope that could not be saved without saying so."""
    analysis = _analysis(tmp_path)
    for members, reason in (('["/abs.c","b.c"]', "invalid_member_path"), ('["a.c","A.C"]', "duplicate_member"),
                            ('["a.c","a.c"]', "duplicate_member")):
        code, out, err = _ectt("scope-preview", "--analysis", str(analysis), "--members", members)
        assert code != EXIT_SUCCESS and out == "" and reason in err
    assert json.loads(_ectt("scope-preview", "--analysis", str(analysis), "--members", '["a.c"]')[1])["too_small"] is True
    assert json.loads(_ectt("scope-preview", "--analysis", str(analysis), "--members", '["a.c","b.c"]')[1])["too_small"] is False
