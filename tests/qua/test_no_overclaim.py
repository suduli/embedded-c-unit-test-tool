"""No published document claims more than the qualification-scope statement (WP-QUA-07).

Verifies: TOOL-QUA-090.

Scope: README.md and docs/, without the historical records under docs/glm-night,
docs/reviews and docs/proposals. ADR, SRS and plan files are analysis and
requirement text, not product documentation, and are not scanned.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from ectt.qua.qualification_scope import default_scope, render

ROOT = pathlib.Path(__file__).resolve().parents[2]
HISTORICAL = ("glm-night", "reviews", "proposals")
SCOPE_DOC = ROOT / "docs" / "qualification-scope.md"

_STANDARD = r"(ISO[ -]?26262|IEC[ -]?61508|IEC[ -]?62304|EN[ -]?50128|DO-?178)"
_CLAIMS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(is|are|been)\s+(\w+ly\s+)?(certified|qualified|compliant)\b",
        r"\b(certified|qualified|compliant)\s+(for|to|with|against|under|by)\b",
        r"\bevidence\s+suitable\s+for\b",
        r"\b(suitable|ready|approved)\s+for\b[^.]*\b" + _STANDARD,
        r"\b(TCL|TQL)[ -]?[1-5]\b",
    )
)
_NEGATION = re.compile(r"\b(not|no|never|nor|cannot)\b", re.IGNORECASE)


def overclaims(text: str) -> list[str]:
    """Sentences that claim a certification or qualification without negating it."""
    found: list[str] = []
    # A block is a paragraph, list item or table row; wrapped lines are joined.
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*#|>]|\d+\.)\s)", text):
        sentences = re.split(r"(?<=[.!?])\s+", " ".join(block.split()))
        found.extend(
            s for s in sentences
            if not _NEGATION.search(s) and any(c.search(s) for c in _CLAIMS)
        )
    return found


def _documents() -> list[pathlib.Path]:
    docs = (
        path
        for path in (ROOT / "docs").rglob("*.md")
        if path.relative_to(ROOT / "docs").parts[0] not in HISTORICAL
    )
    return [ROOT / "README.md", *sorted(docs)]


def test_no_document_claims_more_than_the_scope_statement() -> None:
    """verifies: TOOL-QUA-090"""
    found = [
        f"{path.relative_to(ROOT).as_posix()}: {sentence}"
        for path in _documents()
        for sentence in overclaims(path.read_text(encoding="utf-8"))
    ]
    assert found == []


@pytest.mark.parametrize(
    "claim",
    [
        "The tool is certified.",
        "ectt is qualified for use at ASIL D.",
        "- **Reporting** â€” evidence suitable for ISO 26262,\n  IEC 61508",
        "Reports are ready for\nDO-178C audits.",
        "Classified as TCL3.",
    ],
)
def test_the_scan_catches_a_planted_claim(claim: str) -> None:
    """verifies: TOOL-QUA-090 (the scan can fail)"""
    assert overclaims(claim)


def test_the_scan_accepts_a_non_claim() -> None:
    """verifies: TOOL-QUA-090"""
    assert not overclaims("The tool is not certified and is not qualified for any use.")


def test_published_statement_is_the_rendered_one() -> None:
    """verifies: TOOL-QUA-090 (documentation states it in one place)"""
    assert render(default_scope()) in SCOPE_DOC.read_text(encoding="utf-8")
