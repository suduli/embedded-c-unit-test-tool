"""AI-proposed cases are built, run and measured before anyone sees them (WP-AIF-04/05).

Verifies: TOOL-AIF-070, TOOL-AIF-080, TOOL-AIF-190, TOOL-AIF-210.
"""

from __future__ import annotations

import pytest

from ectt.aif import (
    AiSettings,
    ProvenanceLog,
    fake_provider,
    open_session,
    validated_case,
)
from ectt.atg import (
    BuildOutcome,
    CoverageDelta,
    ExecutionOutcome,
    confirm_expected,
    make_candidate,
)
from ectt.core.determinism import FixedClock
from ectt.core.fs import CoreError
from ectt.plg import AiProviderRegistry
from ectt.prj.yaml_adapter import RestrictedYamlAdapter
from ectt.tcm.datacases import (
    TestCaseInputs,
    TestCasesFile,
    dump_test_cases_document,
    parse_test_cases_document,
)
from ectt.tcm.edit import CaseEdit, apply_edits
from ectt.tcm.interchange import export_cases

CANDIDATE = make_candidate("src/u.c", "f", TestCaseInputs(parameters={"x": "1"}))


GAIN = CoverageDelta(0, 1, 2, ("line:1",))


class Port:
    def __init__(self, built=True, state="completed", delta=GAIN):
        self.built, self.state, self.delta = built, state, delta

    def build(self, candidate):
        return BuildOutcome(self.built)

    def execute(self, candidate):
        return ExecutionOutcome(self.state, return_value="1")

    def measure(self, candidate):
        return self.delta


def _proposal(tmp_path):
    registry = AiProviderRegistry()
    registry.register(fake_provider())
    log = ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())
    return log, open_session(registry, AiSettings("fake"), log=log).generate("x")


def test_a_validated_case_carries_its_origin(tmp_path) -> None:
    """verifies: TOOL-AIF-070, TOOL-AIF-080, TOOL-AIF-190"""
    log, outcome = _proposal(tmp_path)
    case = validated_case(log, outcome.request_id, CANDIDATE, Port())
    assert case is not None and not case.stale
    assert (case.origin.author, case.origin.engine, case.origin.model) == ("ai", "fake", "fake@1")
    assert case.origin.review_state == "unreviewed"
    assert case.origin.generated_at == FixedClock().isoformat()
    text = dump_test_cases_document(TestCasesFile(1, (case,)))
    (again,) = parse_test_cases_document(RestrictedYamlAdapter().load(text)).cases
    assert again.origin == case.origin and not again.stale
    assert any("generation timestamp" in loss for loss in export_cases([case]).losses)
    assert log.records()[-1]["disposition"] == "accepted"
    # An AI case is not an ATG case: its id says so and cannot collide with one.
    assert case.case_id == "ai." + CANDIDATE.candidate_id.removeprefix("atg.")
    assert log.records()[-1]["candidate_id"] == case.case_id


@pytest.mark.parametrize(
    ("port", "reason"),
    [
        (Port(built=False), "build_failed"),
        (Port(state="crash"), "crash"),
        (Port(state="timeout"), "timeout"),
        (Port(delta=CoverageDelta(1, 1, 2)), "no_coverage_gain"),
        (Port(delta=None), "coverage_unmeasured"),
    ],
)
def test_a_case_that_fails_the_gate_is_rejected_and_counted(tmp_path, port, reason) -> None:
    """verifies: TOOL-AIF-070, TOOL-AIF-210"""
    log, outcome = _proposal(tmp_path)
    assert validated_case(log, outcome.request_id, CANDIDATE, port) is None
    assert log.records()[-1]["reason"] == reason
    assert log.counts() == {"accepted": 0, "rejected": 1}


def test_a_failed_reply_cannot_become_a_case(tmp_path) -> None:
    """verifies: TOOL-AIF-070"""
    registry = AiProviderRegistry()
    registry.register(fake_provider(lambda request: "not a reply"))
    log = ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())
    outcome = open_session(registry, AiSettings("fake"), log=log).generate("x")
    with pytest.raises(CoreError):
        validated_case(log, outcome.request_id, CANDIDATE, Port())


def test_copying_an_ai_case_keeps_its_origin(tmp_path) -> None:
    """verifies: TOOL-AIF-080"""
    log, outcome = _proposal(tmp_path)
    case = validated_case(log, outcome.request_id, CANDIDATE, Port())
    assert case is not None
    edit = CaseEdit(case_id="copy", unit=case.unit, function=case.function, copy_of=case.case_id)
    copied = apply_edits(TestCasesFile(1, (case,)), [edit]).cases[-1]
    assert copied.case_id == "copy" and copied.origin == case.origin


def test_a_copy_of_a_reviewed_ai_case_is_unreviewed(tmp_path) -> None:
    """verifies: TOOL-AIF-090"""
    log, outcome = _proposal(tmp_path)
    case = validated_case(log, outcome.request_id, CANDIDATE, Port())
    assert case is not None
    reviewed = confirm_expected(case)
    edit = CaseEdit(
        case_id="copy",
        unit=case.unit,
        function=case.function,
        copy_of=case.case_id,
        parameters={"x": "9"},
    )
    copied = apply_edits(TestCasesFile(1, (reviewed,)), [edit]).cases[-1]
    assert (copied.origin.author, copied.origin.review_state) == ("ai", "unreviewed")
