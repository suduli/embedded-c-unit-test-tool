# implements: TOOL-AIF-070, TOOL-AIF-080, TOOL-AIF-190, TOOL-AIF-210
"""The gate between an AI proposal and a test case anyone is shown (WP-AIF-04).

The build-and-run gate is the one generation already uses (``ectt.atg``), so
there is one gate and not two. A proposal is also rejected when it adds no
coverage. Acceptance and rejection are both recorded.

Satisfies: TOOL-AIF-070, TOOL-AIF-080, TOOL-AIF-190, TOOL-AIF-210.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace

from ectt.aif.provenance import ProvenanceError, ProvenanceLog
from ectt.atg.lifecycle import (
    EngineInfo,
    GenerationCandidate,
    TestValidationPort,
    validate_one,
)
from ectt.tcm.datacases import DataDrivenTestCase, TestCaseOrigin, refresh_digest

__all__ = ["record_validation", "validated_case"]

_GATE = EngineInfo("ectt-aif", "1")


def record_validation(
    log: ProvenanceLog, request_id: str, candidate_id: str, reason: str
) -> None:
    """Record that a proposal was accepted (no ``reason``) or why it was rejected."""
    log.append(
        {
            "type": "validation",
            "request_id": request_id,
            "candidate_id": candidate_id,
            "disposition": "rejected" if reason else "accepted",
            "reason": reason,
        }
    )


def validated_case(
    log: ProvenanceLog,
    request_id: str,
    candidate: GenerationCandidate,
    port: TestValidationPort,
    *,
    targets: Collection[str] = (),
) -> DataDrivenTestCase | None:
    """Build, run and measure ``candidate``; return it marked as AI-made, or ``None``.

    The expected values are what the run observed, never what the provider said.
    With ``targets``, the run must newly cover at least one of them.
    """
    attempt = log.attempt(request_id)
    if attempt["status"] != "ok":
        raise ProvenanceError(
            f"AI attempt '{request_id}' produced nothing to validate", reason="nothing_to_validate"
        )
    # Not an ATG case: its id must not read as one, or collide with one.
    candidate = replace(candidate, candidate_id="ai." + candidate.candidate_id.removeprefix("atg."))
    case, discard = validate_one(candidate, port, _GATE)
    reason = discard.reason if discard else ""
    if case is not None:
        delta = port.measure(candidate)
        if delta is None:
            reason = "coverage_unmeasured"
        elif delta.covered_after <= delta.covered_before:
            reason = "no_coverage_gain"
        elif targets and not set(targets) & set(delta.newly_covered):
            reason = "missed_target"
    record_validation(log, request_id, candidate.candidate_id, reason)
    if case is None or reason:
        return None
    origin = TestCaseOrigin(
        author="ai",
        engine=attempt["provider_id"],
        model=f"{attempt['model_id']}@{attempt['model_version']}",
        review_state="unreviewed",
        generated_at=attempt["generated_at"],
    )
    return refresh_digest(replace(case, origin=origin))
