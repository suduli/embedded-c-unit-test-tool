# implements: TOOL-UIX-080, TOOL-ING-140, TOOL-ING-180
"""The scope preview: what members link, what needs a stub, what conflicts (DSN-ING-090/100)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.model import AnalysisModel
from ectt.ana.persist import assemble_analysis_model
from ectt.core.determinism import FixedClock
from ectt.ing.scopepreview import preview_scope

SOURCES = {
    "a.c": b"""#include <vendor/vendor.h>
extern int ext_fn(int);
int b(int);
int hidden(int);
int (*fp)(int);
int a(int v) { int r = b(v); r += ext_fn(v); r += vendor_fn(v); r += fp(v); r += hidden(v); return r; }
""",
    "b.c": b"""extern int ext_fn(int);
static int hidden(int x) { return x; }
int b(int v) { return hidden(v) + ext_fn(v); }
""",
    "c.c": b"""int b(int v) { return v; }
""",
}


@pytest.fixture
def model(tmp_path: Path) -> AnalysisModel:
    vendor = tmp_path / "sys" / "vendor"
    vendor.mkdir(parents=True)
    (vendor / "vendor.h").write_text("int vendor_fn(int);\n", encoding="utf-8")
    units = []
    for name, code in SOURCES.items():
        ptu = parse(name, args=["-std=gnu89", "-isystem", str(tmp_path / "sys")], unsaved_files=[(name, code)])
        assert ptu.status == "parsed", [str(d) for d in ptu.diagnostics]
        units.append(extract_interfaces(ptu))
    return assemble_analysis_model(
        units, clock=FixedClock("2026-11-18T00:00:00Z"), input_digests=dict.fromkeys(SOURCES, "0" * 64),
        tool_version="test", front_end="libclang",
    )


def test_calls_are_classified_against_the_chosen_members(model: AnalysisModel) -> None:
    """verifies: TOOL-UIX-080 - the stubbing consequence is visible before the build."""
    preview = preview_scope(model, ["b.c", "a.c"])
    assert preview.members == ("a.c", "b.c")
    assert preview.intra_scope == (("b", ("a.c",)), ("hidden", ("b.c",)))
    assert [(s.symbol, s.callers) for s in preview.external] == [("ext_fn", ("a.c", "b.c")), ("hidden", ("a.c",))]
    assert preview.library == ("vendor_fn",)
    assert preview.indirect_calls == 1
    assert preview.conflicts == ()


def test_choosing_fewer_members_moves_a_call_to_external(model: AnalysisModel) -> None:
    """verifies: TOOL-ING-140 - drop the callee's unit and the call becomes a stub candidate."""
    preview = preview_scope(model, ["a.c"])
    assert "b" in [s.symbol for s in preview.external]
    assert preview.intra_scope == ()


def test_a_static_function_of_another_member_does_not_satisfy_a_call(model: AnalysisModel) -> None:
    """verifies: TOOL-ING-180 - a.c calls hidden(), which only b.c defines, and only as static."""
    preview = preview_scope(model, ["a.c", "b.c"])
    assert ("hidden", ("a.c",)) in [(s.symbol, s.callers) for s in preview.external]


def test_duplicate_definitions_are_reported_with_both_members(model: AnalysisModel) -> None:
    """verifies: TOOL-ING-170 - the two b() definitions surface now, not as a link error later."""
    preview = preview_scope(model, ["b.c", "c.c"])
    assert [(c.kind, c.symbol, c.members) for c in preview.conflicts] == [("duplicate_definition", "b", ("b.c", "c.c"))]


def test_an_unknown_member_is_reported_not_guessed(model: AnalysisModel) -> None:
    """verifies: TOOL-UIX-080"""
    preview = preview_scope(model, ["a.c", "nope.c"])
    assert preview.unanalysed == ("nope.c",)


def test_a_member_definition_wins_over_a_system_header_declaration(tmp_path: Path) -> None:
    """verifies: TOOL-ING-140 - one name is never both a library call and a linked member."""
    (tmp_path / "sys").mkdir()
    (tmp_path / "sys" / "v.h").write_text("int vstr(int);\n", encoding="utf-8")
    sources = {
        "d.c": b'#include <v.h>\nint d(int x) { return vstr(x); }\n',
        "b.c": b"int vstr(int x) { return x; }\n",
    }
    units = []
    for name, code in sources.items():
        ptu = parse(name, args=["-std=gnu89", "-isystem", str(tmp_path / "sys")], unsaved_files=[(name, code)])
        units.append(extract_interfaces(ptu))
    model = assemble_analysis_model(
        units, clock=FixedClock("2026-11-18T00:00:00Z"), input_digests=dict.fromkeys(sources, "0" * 64),
        tool_version="test", front_end="libclang",
    )
    both = preview_scope(model, ["b.c", "d.c"])
    assert both.library == () and both.intra_scope == (("vstr", ("d.c",)),)
    alone = preview_scope(model, ["d.c"])
    assert alone.library == ("vstr",)
