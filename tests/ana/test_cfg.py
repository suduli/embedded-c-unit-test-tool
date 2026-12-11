"""CFG capability and cyclomatic complexity tests (WP-ANA-05).

Verifies: TOOL-PAR-070 (DSN-ANA-040 degrade contract),
TOOL-PAR-120 (complexity computation).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ectt.ana.cfg import (
    CFG_UNAVAILABLE_REASON,
    CfgCapability,
    cyclomatic_complexity,
)
from ectt.ana.errors import AnalysisModelError
from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.model import (
    AnalysisModel,
    AnalysisUnit,
    FunctionModel,
    SourceLocation,
)
from ectt.ana.persist import (
    assemble_analysis_model,
    read_analysis_model,
)
from ectt.core.determinism import FixedClock

_SIMPLE = "int plain(void) { return 1; }\n"

_BRANCHY = """
int branchy(int x, int y) {
    if (x > 0) {
        return 1;
    }
    for (int i = 0; i < 10; i = i + 1) {
        while (y > 0) {
            y = y - 1;
        }
    }
    switch (x) {
    case 1:
        return 2;
    case 2:
        return 3;
    default:
        break;
    }
    return (x && y) ? 4 : 5;
}
"""


def test_capability_reason_names_the_open_decision() -> None:
    """verifies: TOOL-PAR-070 (DSN-ANA-040)

    The unavailability reason records the open ADR-001 §2.4 decision — the
    degrade reason is data, not prose.
    """
    capability = CfgCapability.cfg_unavailable()
    assert capability.available is False
    assert "ADR-001" in capability.reason
    assert capability.reason == CFG_UNAVAILABLE_REASON


def test_cfg_capability_unavailable_with_named_reason() -> None:
    """verifies: TOOL-PAR-070 (DSN-ANA-040)

    Nothing in this build claims a CFG exists: the capability record is the
    degrade contract consumers rely on.
    """
    capability = CfgCapability.cfg_unavailable()
    assert capability.available is False
    assert "libclang supplies no CFG" in capability.reason


def test_complexity_formula() -> None:
    """verifies: TOOL-PAR-120

    MCC = decision points + 1; a straight-line function has complexity 1.
    """
    assert cyclomatic_complexity(0) == 1
    assert cyclomatic_complexity(4) == 5


def _extract(tmp_path: Path) -> AnalysisUnit:
    return extract_interfaces(parse(tmp_path / "unit.c", args=["-std=gnu11"]), working_directory=tmp_path)


def _model(tmp_path: Path) -> AnalysisModel:
    unit = replace(_extract(tmp_path), path="unit.c")
    return assemble_analysis_model([unit], source_root=tmp_path, clock=FixedClock("2026-12-11T00:00:00Z"))


def _complexities(tmp_path: Path, source: str) -> dict[str, int | None]:
    path = tmp_path / "unit.c"
    path.write_text(source, encoding="utf-8")
    unit = _extract(tmp_path)
    return {function.name: function.complexity for function in unit.functions}


def test_complexity_of_known_source(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-120

    A straight-line function is 1; the branchy one is 8 (if + for + while +
    2 case + the two operands of ``x && y`` controlling the ternary).
    """
    assert _complexities(tmp_path, _SIMPLE + _BRANCHY) == {"plain": 1, "branchy": 8}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("int f(int a, int b) { int c = a && b; return c; }", 2),
        ("int f(int a, int b, int c) { if (!(a && b) || c) return 1; return 0; }", 4),
        ("int f(int a) { do { a--; } while (a); return a; }", 2),
        ("int f(int a) { for (;;) { return a; } }", 1),
        ("int f(int a) {\n#if 0\n if (a) return 1;\n#endif\n return a; }", 1),
        ("#define CHECK(x) if (x) return 1\nint f(int a) { CHECK(a); return 0; }", 2),
    ],
)
def test_complexity_counts_what_the_compiler_sees(tmp_path: Path, body: str, expected: int) -> None:
    """verifies: TOOL-PAR-120"""
    assert _complexities(tmp_path, body + "\n") == {"f": expected}


def test_a_function_the_walk_cannot_read_has_no_complexity(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-120 -- GNU ``a ?: b`` is not guessed at."""
    assert _complexities(tmp_path, "int f(int a, int b) { return a ?: b; }\n") == {"f": None}


def test_complexity_survives_a_save_and_load(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-120 -- the persisted model exposes it."""
    (tmp_path / "unit.c").write_text(_SIMPLE + _BRANCHY, encoding="utf-8")
    model = _model(tmp_path)
    loaded = read_analysis_model(json.loads(model.to_json()))
    assert {f.name: f.complexity for f in loaded.units[0].functions} == {"plain": 1, "branchy": 8}


def test_function_model_carries_complexity_when_computed() -> None:
    """verifies: TOOL-PAR-120

    The in-memory model exposes complexity when a value is computed.
    """
    model = FunctionModel(
        name="f",
        linkage="external",
        storage_class="none",
        location=SourceLocation("f.c", 1),
        return_type="int",
        complexity=7,
    )
    assert model.to_dict()["complexity"] == 7


def test_function_model_without_complexity_omits_key() -> None:
    """verifies: TOOL-PAR-120 (shape stability)

    Without a computed value the key is omitted entirely: the persisted
    field is optional in the persisted shape (schema 1.8).
    """
    model = FunctionModel(
        name="f",
        linkage="external",
        storage_class="none",
        location=SourceLocation("f.c", 1),
        return_type="int",
    )
    assert "complexity" not in model.to_dict()
    restored = FunctionModel.from_dict(model.to_dict())
    assert restored.complexity is None


@pytest.mark.parametrize("value", [0, -1, "2", True])
def test_the_reader_refuses_an_invalid_complexity(tmp_path: Path, value: object) -> None:
    """verifies: TOOL-PAR-120 -- fail closed on a malformed value."""
    (tmp_path / "unit.c").write_text(_SIMPLE, encoding="utf-8")
    model = _model(tmp_path)
    doc = json.loads(model.to_json())
    doc["units"][0]["functions"][0]["complexity"] = value
    with pytest.raises(AnalysisModelError):
        read_analysis_model(doc)
