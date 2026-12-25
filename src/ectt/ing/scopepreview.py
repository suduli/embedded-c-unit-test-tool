# implements: DSN-ING-090, DSN-ING-100
"""What a scope would link and what it would need stubbed, before anything is built.

Given the analysis of the members, every call is classified: defined by another member (intra-scope,
linked real), a call into a system header (library, never stubbed), an indirect call through a function
pointer (the target is never guessed), or external (a stub candidate), with the members that call it.
Symbol conflicts between members are reported too, so the user sees the consequences of the choice while
changing it is still cheap (TOOL-UIX-080, TOOL-ING-140, -170, -180).

Satisfies: TOOL-UIX-080, TOOL-ING-140, TOOL-ING-180.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ectt.ana.model import AnalysisModel
from ectt.ing.conflicts import (
    StubRequirement,
    SymbolConflict,
    SymbolDeclaration,
    detect_symbol_conflicts,
    stub_requirements,
)

__all__ = ["ScopePreview", "preview_scope"]


@dataclass(frozen=True)
class ScopePreview:
    members: tuple[str, ...]
    unanalysed: tuple[str, ...]  # chosen but absent from, or failed in, the analysis
    intra_scope: tuple[tuple[str, tuple[str, ...]], ...]  # (callee, callers) defined by a member
    external: tuple[StubRequirement, ...]
    library: tuple[str, ...]
    indirect_calls: int
    conflicts: tuple[SymbolConflict, ...]


def preview_scope(model: AnalysisModel, members: Sequence[str]) -> ScopePreview:
    """Classify the calls of ``members`` against each other, using the analysis ``model``."""
    chosen = tuple(sorted(dict.fromkeys(members)))
    units = {unit.path: unit for unit in model.units if unit.status != "failed"}
    analysed = [m for m in chosen if m in units]
    unanalysed = tuple(m for m in chosen if m not in units)

    defined = {m: tuple(f.name for f in units[m].functions) for m in analysed}
    definitions = {
        m: tuple(SymbolDeclaration(f.name, f.linkage) for f in units[m].functions) for m in analysed
    }
    # A static function cannot be called from another unit, so only external linkage satisfies a caller
    # in a different member; the member's own static functions satisfy its own calls.
    exported = {f.name for m in analysed for f in units[m].functions if f.linkage == "external"}

    calls: dict[str, list[str]] = {}
    library: set[str] = set()
    intra: dict[str, set[str]] = {}
    indirect = 0
    for m in analysed:
        own = set(defined[m])
        for function in units[m].functions:
            for call in function.calls:
                if not call.callee:
                    indirect += 1
                elif call.callee in own or call.callee in exported or call.classification == "internal":
                    # A member's definition wins over a system-header declaration of the same name.
                    intra.setdefault(call.callee, set()).add(m)
                elif call.classification == "library":
                    library.add(call.callee)
                else:
                    calls.setdefault(m, []).append(call.callee)
    return ScopePreview(
        members=chosen,
        unanalysed=unanalysed,
        intra_scope=tuple((callee, tuple(sorted(callers))) for callee, callers in sorted(intra.items())),
        external=stub_requirements({m: tuple(c) for m, c in calls.items()}, dict.fromkeys(analysed, ())),
        library=tuple(sorted(library)),
        indirect_calls=indirect,
        conflicts=detect_symbol_conflicts(definitions),
    )
