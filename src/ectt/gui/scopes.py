"""Scope creation and the dependency preview without Qt (DSN-GUI-030, TOOL-UIX-080).

Every step is one engine operation: ``scope-preview`` classifies what the ticked units call and
``scope-create`` saves the scope. The preview is recomputed on each change, so the stubbing
consequence of a choice is visible while it is still cheap to change.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ectt.ana.fallback import navigation_symbols
from ectt.gui.engine import EngineResult, call

__all__ = ["ScopeSession", "render_preview"]


def render_preview(view: dict[str, Any]) -> str:
    """The preview as text a person can read, in a fixed order."""
    lines: list[str] = []

    def section(title: str, rows: list[str]) -> None:
        lines.append(f"{title} ({len(rows)})")
        lines.extend(f"  {row}" for row in rows)

    section("Linked from members (intra-scope)", [f"{c['callee']}  <- {', '.join(c['callers'])}" for c in view["intra_scope"]])
    section("Needs a stub (external)", [f"{c['symbol']}  <- {', '.join(c['callers'])}" for c in view["external"]])
    section("System library calls (not stubbed)", list(view["library"]))
    lines.append(f"Indirect calls through function pointers: {view['indirect_calls']}")
    section("Symbol conflicts", [c["detail"] for c in view["conflicts"]])
    if view["unanalysed"]:
        section("Not in the analysis", list(view["unanalysed"]))
    return "\n".join(lines)


@dataclass
class ScopeSession:
    """The analysis being browsed, the units ticked, and the latest preview."""

    analysis: str = ""
    available: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    ticked: set[str] = field(default_factory=set)

    def load(self, analysis: str) -> EngineResult:
        """Read the units of an analysis file (the preview of an empty selection lists them)."""
        result = call(["scope-preview", "--analysis", analysis, "--members", "[]"])
        if result.ok and isinstance(result.data, dict):
            if analysis != self.analysis:
                self.ticked = set()  # a selection made on another analysis is not carried over
            self.analysis = analysis
            self.available = list(result.data["available"])
            self.failed = list(result.data["failed"])
            self.ticked &= set(self.available)
        return result

    def tick(self, unit: str, on: bool) -> None:
        (self.ticked.add if on else self.ticked.discard)(unit)

    def preview(self) -> EngineResult:
        return call(["scope-preview", "--analysis", self.analysis, "--members", json.dumps(sorted(self.ticked))])

    def navigation(self, root: str) -> list[tuple[str, str, int]]:
        """``(file, function, line)`` found by text scan in the files that did not parse; never model data."""
        if not root:
            return []
        top = Path(root).resolve()
        found: list[tuple[str, str, int]] = []
        for unit in self.failed:
            path = (top / unit).resolve()
            if path.is_relative_to(top) and path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                found.extend((unit, name, line) for name, line in navigation_symbols(text))
        return found

    def save(self, root: str, name: str) -> EngineResult:
        return call(["scope-create", "--root", root, "--name", name.strip(), "--members", json.dumps(sorted(self.ticked))])

    @staticmethod
    def existing(root: str) -> list[dict[str, Any]]:
        result = call(["scope-list", "--root", root])
        return list(result.data["scopes"]) if result.ok and result.data else []
