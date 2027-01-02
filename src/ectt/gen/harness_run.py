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

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from ectt.ana.model import AnalysisModel, AnalysisUnit
from ectt.core.determinism import canonical_text
from ectt.core.fs import OutputRoot
from ectt.gen.datacase import stubbed_cases
from ectt.gen.errors import GenError
from ectt.gen.harness import HarnessGenerator
from ectt.gen.regen import STATUS_CONFLICT, regenerate
from ectt.gen.stubctl import generate_programmable_stubs
from ectt.gen.stubs import FunctionSignature, generate_stubs
from ectt.tcm.datacases import DataDrivenTestCase

__all__ = [
    "HarnessRunResult",
    "case_section_is_intact",
    "external_direct_callees",
    "write_harness_and_stubs",
]

HARNESS_FILE = "harness.c"
STUBS_FILE = "stubs.c"
STUBS_HEADER_FILE = "ectt_stubs.h"

_USER_REGION = re.compile(
    r"(/\* ectt:user-region: (?P<name>\S+) begin \*/\n)"
    r"(?P<content>.*?)"
    r"(/\* ectt:user-region: (?P=name) end \*/)",
    re.DOTALL,
)


_CASE_SECTION = re.compile(
    r"\n/\* ectt:generated-cases begin \*/\n"
    r"/\* ectt:case-section sha256 (?P<digest>[0-9a-f]{64}) \*/\n"
    r"(?P<body>.*?\n)"
    r"/\* ectt:generated-cases end \*/",
    re.DOTALL,
)


_UUT_HEADER = re.compile(
    r"/\* ectt:uut-header begin \*/\n"
    r"/\* ectt:uut-header sha256 (?P<digest>[0-9a-f]{64}) \*/\n"
    r"(?P<body>.*?)\n"
    r"/\* ectt:uut-header end \*/",
    re.DOTALL,
)


def _plain_include(match: re.Match[str]) -> str:
    """An unedited header block as the one include line older harnesses have."""
    body = match.group("body")
    if hashlib.sha256(canonical_text(body).encode("utf-8")).hexdigest() != match.group("digest"):
        return match.group(0)
    return body.rsplit("\n", 2)[-2]  # the include in the no-__has_include branch


def _outside_user_regions(text: str) -> str:
    """The text with every user-region body emptied: what the generator owns."""
    return _USER_REGION.sub(lambda m: m.group(1) + m.group(4), canonical_text(text))


def _intact_case_section(outside: str) -> re.Match[str] | None:
    """The case section in ``outside``, only if it still matches its recorded hash."""
    match = _CASE_SECTION.search(outside)
    if match is None:
        return None
    body = canonical_text(match.group("body"))
    if hashlib.sha256(body.encode("utf-8")).hexdigest() != match.group("digest"):
        return None
    return match


def case_section_is_intact(harness_text: str) -> bool:
    """True when the harness ends in a case section nobody has edited."""
    outside = _outside_user_regions(harness_text)
    match = _intact_case_section(outside)
    return match is not None and not outside[match.end() :].strip()


def _fixed_text(text: str) -> str:
    """What must not differ between the file on disk and a regeneration.

    An unedited case section (its recorded hash still matches) follows the test
    cases, with the stub include that comes with it, so both are left out. An
    edited section stays in and makes the comparison fail.
    """
    outside = _UUT_HEADER.sub(_plain_include, _outside_user_regions(text))
    match = _intact_case_section(outside)
    if match is not None:
        outside = outside[: match.start()] + outside[match.end() :]
    elif _CASE_SECTION.search(outside) is not None:
        return outside
    return outside.replace('#include "ectt_stubs.h"\n', "", 1)


@dataclass(frozen=True)
class HarnessRunResult:
    """What one run wrote, in deterministic order."""

    unit: str
    directory: str
    written: tuple[str, ...]
    harness_regenerated: bool
    stubbed: tuple[str, ...] = ()
    unstubbed: tuple[str, ...] = ()
    cases: tuple[str, ...] = ()
    #: Cases whose recorded digest is missing or no longer matches the content.
    stale_digests: tuple[str, ...] = ()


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
    cases: tuple[DataDrivenTestCase, ...] = (),
    expose_statics: bool = False,
) -> HarnessRunResult:
    """Write ``<stem>/harness.c`` and, when stubs are requested, ``<stem>/stubs.c``.

    ``expose_statics`` makes the harness include the unit source, so tests can call
    the unit's file-static functions; the unit must then not be compiled again.
    ``cases`` are rendered into the harness. When any of them sets stub
    behaviour the stubs are the programmable ones and ``<stem>/ectt_stubs.h``
    is written beside them.

    Nothing is written when any check fails: every check runs before the first
    write, so a refusal leaves the output root as it was.
    """
    uut = _unit(model, unit_path)  # raises unknown_unit before any work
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

    harness = HarnessGenerator(
        model, uut_path=unit_path, tool_version=tool_version, expose_statics=expose_statics
    ).generate()
    ordered_stubs = tuple(sorted(stubs, key=lambda s: s.name))
    programmable = any(case.stubs or case.expected.call_order for case in cases)
    if cases:
        harness = HarnessGenerator(
            model,
            uut_path=unit_path,
            tool_version=tool_version,
            cases=stubbed_cases(
                cases,
                unit_path=unit_path,
                functions=harness.functions,
                variables=harness.global_exposures,
                types=model.types,
                parameter_types={f.name: {p.name: p.type for p in f.parameters} for f in uut.functions},
                global_types={g.name: g.type for g in uut.global_variables},
            ),
            stub_signatures={s.name: s for s in ordered_stubs} if programmable else None,
            stub_types=model.types,
            expose_statics=expose_statics,
        ).generate()

    def plain_stubs() -> str:
        return canonical_text(generate_stubs(ordered_stubs, types=model.types, headers=headers).source)

    stub_text: str | None = None
    header_text: str | None = None
    other_stub_text = None
    if stubs and programmable:
        unit = generate_programmable_stubs(ordered_stubs, types=model.types, headers=headers)
        # The harness includes ectt_stubs.h next to the unit header, so an enum written there is a redefinition.
        enums = [d.rsplit("} ", 1)[1].rstrip(";") for d in unit.type_declarations if d.startswith(("typedef enum {", "typedef enum __attribute__"))]
        if enums:
            raise GenError(
                f"cannot program stubs that use the anonymous enum type(s) {', '.join(enums)}: "
                "ectt_stubs.h would define them a second time; give the unit a header that includes them "
                "and name it with --headers",
                reason="anonymous_enum_in_programmed_stubs",
            )
        stub_text = canonical_text(unit.source)
        header_text = canonical_text(unit.header)
        other_stub_text = plain_stubs
        # harness.c includes ectt_stubs.h, so a tagless type the harness already has is a redefinition.
        # A written-back layout puts a pragma before the typedef or an attribute before its name.
        # The unit header is only #included, so the model, not the source text, says what it holds (#585).
        in_uut_header = {
            t.name
            for t in model.types.values()
            if t.kind == "typedef" and t.location is not None and t.location.file == harness.uut_header
        }
        twice = [
            m.group(1)
            for d in unit.type_declarations
            if (m := re.search(r"^typedef (?:struct|union) \{.*^\}[^\n]*?(\w+);$", d, re.MULTILINE | re.DOTALL))
            and (expose_statics or d in harness.source or m.group(1) in in_uut_header)
        ]
        if twice:
            raise GenError(
                f"cannot program stubs that use the anonymous struct/union type(s) {', '.join(twice)}: "
                "ectt_stubs.h would define them a second time; give the unit a header, with an include guard, that "
                "includes them and name it with --headers",
                reason="anonymous_aggregate_in_programmed_stubs",
            )
    elif stubs:
        stub_text = plain_stubs()

        def other_stub_text() -> str:
            return canonical_text(
                generate_programmable_stubs(ordered_stubs, types=model.types, headers=headers).source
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
        if _fixed_text(existing) != _fixed_text(result.text):
            raise GenError(
                f"'{harness_rel}' was edited outside its user regions; "
                "refusing to overwrite",
                reason="existing_edited_file",
            )
        harness_text = result.text
        preserved_harness = True

    # An unedited file of the other stub form is replaced; anything else that
    # differs is refused.
    header_rel = f"{directory}/{STUBS_HEADER_FILE}"
    for relpath, text, other in ((stubs_rel, stub_text, other_stub_text), (header_rel, header_text, None)):
        if text is None or not output.exists(relpath):
            continue
        existing_text = canonical_text(output.read_text(relpath))
        if existing_text != text and (other is None or existing_text != other()):
            raise GenError(
                f"'{relpath}' exists and differs from the generated stubs "
                "(user edits?); refusing to overwrite",
                reason="existing_edited_file",
            )

    written: list[str] = [harness_rel]
    # All or nothing: a write that fails (or is cancelled) after the first leaves the
    # output root as it was, not half a harness.
    with output.transaction():
        output.write_text(harness_rel, harness_text)
        if stub_text is not None:
            output.write_text(stubs_rel, stub_text)
            written.append(stubs_rel)
        if header_text is not None:
            output.write_text(header_rel, header_text)
            written.append(header_rel)

    return HarnessRunResult(
        unit=unit_path,
        directory=directory,
        written=tuple(written),
        harness_regenerated=preserved_harness,
        stubbed=tuple(sorted(signature.name for signature in stubs)),
        unstubbed=tuple(sorted(externals - {signature.name for signature in stubs})),
        cases=tuple(case.case_id for case in cases),
        stale_digests=tuple(case.case_id for case in cases if case.stale),
    )
