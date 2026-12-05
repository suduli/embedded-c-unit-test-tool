# implements: TOOL-HAR-040, TOOL-STB-010, TOOL-STB-020
"""Write a unit's harness and its external stubs into an output root (WP-GEN-A3).

The harness comes from the analysis model through the regeneration contract:
an existing harness keeps its user regions byte-for-byte, and an interface
change is refused rather than overwritten (``HarnessRegenerationConflictError``).

The stub file is conservative. It is written when absent or when the file on
disk is byte-identical to what would be generated; an existing file that
differs (for example a user edit inside a stub) is refused with the named
reason ``existing_edited_file``, never overwritten.

The model records each call's classification but not the callee's prototype,
so the stub signatures are supplied by the caller. A supplied stub must be an
external direct callee of the unit (``stub_not_external`` otherwise); external
callees without a supplied signature are reported as unstubbed, never guessed.

Satisfies: TOOL-HAR-040, TOOL-STB-010, TOOL-STB-020.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ectt.ana.model import AnalysisModel, AnalysisUnit
from ectt.core.determinism import canonical_text
from ectt.core.fs import OutputRoot
from ectt.gen.errors import GenError
from ectt.gen.harness import HarnessGenerator
from ectt.gen.regen import STATUS_CONFLICT, regenerate
from ectt.gen.stubs import FunctionSignature, generate_stubs

__all__ = [
    "HarnessRunResult",
    "external_direct_callees",
    "write_harness_and_stubs",
]

HARNESS_FILE = "harness.c"
STUBS_FILE = "stubs.c"

_USER_REGION = re.compile(
    r"(/\* ectt:user-region: (?P<name>\S+) begin \*/\n)"
    r"(?P<content>.*?)"
    r"(/\* ectt:user-region: (?P=name) end \*/)",
    re.DOTALL,
)


def _outside_user_regions(text: str) -> str:
    """The text with every user-region body emptied: what the generator owns."""
    return _USER_REGION.sub(lambda m: m.group(1) + m.group(4), canonical_text(text))


@dataclass(frozen=True)
class HarnessRunResult:
    """What one run wrote, in deterministic order."""

    unit: str
    directory: str
    written: tuple[str, ...]
    harness_regenerated: bool
    stubbed: tuple[str, ...] = ()
    unstubbed: tuple[str, ...] = ()


def external_direct_callees(model: AnalysisModel, unit_path: str) -> tuple[str, ...]:
    """Sorted names of the unit's external, directly called functions."""
    unit = _unit(model, unit_path)
    names = {
        call.callee
        for function in unit.functions
        for call in function.calls
        if call.classification == "external" and call.via == "direct" and call.callee
    }
    return tuple(sorted(names))


def _unit(model: AnalysisModel, unit_path: str) -> AnalysisUnit:
    matches = [unit for unit in model.units if unit.path == unit_path]
    if not matches:
        raise GenError(
            f"unit '{unit_path}' is not in the analysis model",
            reason="unknown_unit",
        )
    return matches[0]


def write_harness_and_stubs(
    model: AnalysisModel,
    *,
    unit_path: str,
    output: OutputRoot,
    stubs: tuple[FunctionSignature, ...] = (),
    headers: tuple[str, ...] = (),
    tool_version: str = "0.1.0",
) -> HarnessRunResult:
    """Write ``<stem>/harness.c`` and, when stubs are requested, ``<stem>/stubs.c``.

    Nothing is written when any check fails: every check runs before the first
    write, so a refusal leaves the output root as it was.
    """
    _unit(model, unit_path)  # raises unknown_unit before any work
    externals = set(external_direct_callees(model, unit_path))
    for signature in stubs:
        if signature.name not in externals:
            raise GenError(
                f"cannot stub '{signature.name}': it is not an external direct callee of '{unit_path}'",
                reason="stub_not_external",
            )

    stem = Path(unit_path).stem
    directory = stem
    harness_rel = f"{directory}/{HARNESS_FILE}"
    stubs_rel = f"{directory}/{STUBS_FILE}"

    harness = HarnessGenerator(model, uut_path=unit_path, tool_version=tool_version).generate()
    stub_text: str | None = None
    if stubs:
        stub_text = canonical_text(
            generate_stubs(
                tuple(sorted(stubs, key=lambda s: s.name)),
                types=model.types,
                headers=headers,
            ).source
        )

    # Checks first: nothing is written unless every file passes.
    harness_text = harness.source
    preserved_harness = False
    if output.exists(harness_rel):
        existing = output.read_text(harness_rel)
        result = regenerate(existing, harness)
        if result.status == STATUS_CONFLICT or result.text is None:
            raise GenError(
                "harness regeneration conflict; nothing written: "
                + "; ".join(result.conflicts),
                reason="harness_regeneration_conflict",
            )
        # The contract keeps user regions; anything else the user changed
        # would be lost by the rewrite, so it is refused instead.
        if _outside_user_regions(existing) != _outside_user_regions(result.text):
            raise GenError(
                f"'{harness_rel}' was edited outside its user regions; "
                "refusing to overwrite",
                reason="existing_edited_file",
            )
        harness_text = result.text
        preserved_harness = True

    if (
        stub_text is not None
        and output.exists(stubs_rel)
        and canonical_text(output.read_text(stubs_rel)) != stub_text
    ):
        raise GenError(
            f"'{stubs_rel}' exists and differs from the generated stubs "
            "(user edits?); refusing to overwrite",
            reason="existing_edited_file",
        )

    written: list[str] = [harness_rel]
    output.write_text(harness_rel, harness_text)
    if stub_text is not None:
        output.write_text(stubs_rel, stub_text)
        written.append(stubs_rel)

    return HarnessRunResult(
        unit=unit_path,
        directory=directory,
        written=tuple(written),
        harness_regenerated=preserved_harness,
        stubbed=tuple(sorted(signature.name for signature in stubs)),
        unstubbed=tuple(sorted(externals - {signature.name for signature in stubs})),
    )
