"""The id consistency checker (TASK-020)."""

from __future__ import annotations

from pathlib import Path

from id_check import check

PLAN = "PLAN-001-specification-analysis-and-work-breakdown.md"


def _tree(root: Path, files: dict[str, str]) -> list[str]:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return sorted(files)


def test_defined_ids_pass_and_unknown_ones_dangle(tmp_path: Path) -> None:
    files = _tree(
        tmp_path,
        {
            "SRS-001-requirements.md": "**TOOL-ABC-010** *(M, P1, T)* - text\n",
            PLAN: "| `WP-ABC-01` | A | CMP-ABC |\n",
            "ADR-001-x.md": "# ADR-001\n### ADR-002 - later\n",
            "notes.md": "TOOL-ABC-010 WP-ABC-01 WP-SPIKE-01 ADR-002 but TOOL-ABC-020 and ADR-009\n",
            "tests/invented.py": "# TOOL-ZZZ-999\n",
        },
    )
    dangling, duplicates = check(tmp_path, files)
    assert dangling == ["ADR-009 <- notes.md", "TOOL-ABC-020 <- notes.md"]
    assert duplicates == []


def test_a_requirement_defined_twice_is_reported(tmp_path: Path) -> None:
    files = _tree(tmp_path, {"SRS-001-requirements.md": "**TOOL-ABC-010** a\n**TOOL-ABC-010** b\n"})
    assert check(tmp_path, files) == ([], ["TOOL-ABC-010 is defined 2 times"])
