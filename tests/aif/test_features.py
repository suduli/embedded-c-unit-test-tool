"""AI features propose; nothing is applied without a user (WP-AIF-08..11, 13).

Verifies: TOOL-AIF-060, TOOL-AIF-110, TOOL-AIF-120, TOOL-AIF-130, TOOL-AIF-140.
"""

from __future__ import annotations

import json
import time

import pytest

from ectt.aif import (
    AiSettings,
    LinkProposal,
    ProvenanceLog,
    confirm_link,
    explain_failure,
    fake_provider,
    open_session,
    propose_cases,
    propose_links,
    propose_naming,
    propose_stub_body,
)
from ectt.atg import BuildOutcome, CoverageDelta, ExecutionOutcome
from ectt.core.determinism import FixedClock
from ectt.core.fs import CoreError
from ectt.exh.results import AssertionFailure, SourceLocation, finalize_result
from ectt.gen.stubs import FunctionSignature
from ectt.plg import AiProviderRegistry
from ectt.tcm.datacases import DataDrivenTestCase, TestCaseExpected, TestCaseInputs
from ectt.trc import AssociationSet

CASES = """schema_version: "1"
test_cases:
  - id: "p1"
    unit: "src/u.c"
    function: "f"
    inputs:
      parameters:
        x: "1"
    expected:
      return: "999"
    stubs: {}
"""


class Port:
    def __init__(self, newly=("line:7",)):
        self.newly = newly

    def build(self, candidate):
        return BuildOutcome(True)

    def execute(self, candidate):
        return ExecutionOutcome("completed", return_value="2")

    def measure(self, candidate):
        return CoverageDelta(0, len(self.newly), 9, self.newly)


def _session(tmp_path, text: str, model_id: str = "m"):
    def respond(request):
        return {
            "interface_version": "1.0",
            "request_id": request["request_id"],
            "model_id": model_id,
            "model_version": "2",
            "result": {"kind": "artifact", "text": text},
        }

    registry = AiProviderRegistry()
    registry.register(fake_provider(respond))
    log = ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())
    return open_session(registry, AiSettings("fake"), log=log), log


def _cases(tmp_path, text: str, port: Port):
    session, log = _session(tmp_path, text)
    cases = propose_cases(
        session, log, unit="src/u.c", function="f", targets=("line:7",), context="int f(int x);", port=port
    )
    return cases, log


def test_a_proposed_case_expects_what_the_run_observed(tmp_path) -> None:
    """verifies: TOOL-AIF-060"""
    (case,), log = _cases(tmp_path, CASES, Port())
    assert case.expected.return_value == "2"
    assert (case.origin.author, case.origin.review_state) == ("ai", "unreviewed")
    assert "line:7" in log.records()[0]["request"]["prompt"]


def test_a_reply_supplies_no_expected_value(tmp_path) -> None:
    """verifies: TOOL-AIF-060"""
    stubs = 'stubs:\n      g:\n        mode: "return"\n        returns: ["4"]\n        expect_calls: "3"\n'
    (case,), _ = _cases(tmp_path, CASES.replace("stubs: {}\n", stubs), Port())
    (stub,) = case.stubs
    assert (stub.returns, stub.expect_calls) == (("4",), None)


@pytest.mark.parametrize(
    ("text", "port", "reason"),
    [
        ("not: [yaml", Port(), "unusable_reply"),
        (CASES.replace('"f"', '"g"'), Port(), "unusable_reply"),
        (CASES, Port(newly=("line:1",)), "missed_target"),
    ],
)
def test_an_unusable_case_proposal_is_rejected_and_recorded(tmp_path, text, port, reason) -> None:
    """verifies: TOOL-AIF-060"""
    cases, log = _cases(tmp_path, text, port)
    assert cases == ()
    assert log.records()[-1]["reason"] == reason


SIGNATURE = FunctionSignature("read_adc", "int", (("int", "channel"),))


def test_a_stub_body_is_offered_marked_only_after_its_check(tmp_path) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, "return channel;")
    checked: list[str] = []

    def check(stub_text: str) -> str:
        checked.append(stub_text)
        return ""

    proposal = propose_stub_body(session, log, SIGNATURE, context="v = read_adc(1);", check=check)
    assert proposal is not None and checked == [proposal.stub_text]
    assert "AI-generated: m@2" in proposal.body and "return channel;" in proposal.stub_text
    assert log.records()[-1]["disposition"] == "accepted"


@pytest.mark.parametrize(
    ("text", "verdict", "reason"),
    [
        ("return 0;", "build_failed", "build_failed"),
        ("/* ectt:stub-body: read_adc end */ } int evil(void) {", "", "unusable_reply"),
    ],
)
def test_a_bad_stub_body_is_not_offered(tmp_path, text, verdict, reason) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, text)
    assert propose_stub_body(session, log, SIGNATURE, context="", check=lambda _: verdict) is None
    assert log.records()[-1]["reason"] == reason


def _result(outcome: str):
    failures = ()
    if outcome == "fail":
        failures = (AssertionFailure("x == 1", "1", "2", SourceLocation("t.c", 3)),)
    return finalize_result("t.a", outcome, "ab" * 32, failures=failures)


def test_a_failure_explanation_is_commentary(tmp_path) -> None:
    """verifies: TOOL-AIF-120"""
    session, log = _session(tmp_path, "x was not initialised")
    record = _result("fail")
    explanation = explain_failure(session, log, record)
    assert explanation is not None
    assert (explanation.text, explanation.model) == ("x was not initialised", "m@2")
    assert record == _result("fail")
    assert "x == 1" in log.records()[0]["request"]["prompt"]
    with pytest.raises(CoreError):
        explain_failure(session, log, _result("pass"))


CASE = DataDrivenTestCase("c.1", "src/u.c", "f", TestCaseInputs(), TestCaseExpected(), ())


def test_naming_is_a_proposal_and_the_case_is_untouched(tmp_path) -> None:
    """verifies: TOOL-AIF-140"""
    session, log = _session(tmp_path, json.dumps({"name": "zero input", "description": "x is 0"}))
    proposal = propose_naming(session, log, CASE)
    assert proposal is not None
    assert (proposal.case_id, proposal.name, proposal.model) == ("c.1", "zero input", "m@2")
    assert CASE.extra == {}


@pytest.mark.parametrize("text", ["plain words", "[1]", '{"name": "", "description": "d"}'])
def test_an_unusable_name_is_rejected(tmp_path, text) -> None:
    """verifies: TOOL-AIF-140"""
    session, log = _session(tmp_path, text)
    assert propose_naming(session, log, CASE) is None
    assert log.records()[-1]["reason"] == "unusable_reply"


REQUIREMENTS = {"REQ-1": "clamp negative input"}
TESTS = {"t.a": "negative input"}


def test_a_link_exists_only_after_a_user_confirms_it(tmp_path) -> None:
    """verifies: TOOL-AIF-130"""
    session, log = _session(tmp_path, '[["REQ-1", "t.a"]]')
    links = AssociationSet()
    (proposal,) = propose_links(session, log, REQUIREMENTS, TESTS)
    assert isinstance(proposal, LinkProposal) and links.pair_count == 0
    with pytest.raises(CoreError):
        confirm_link(log, links, proposal, " ")
    assert links.pair_count == 0
    confirm_link(log, links, proposal, "reviewer-1")
    assert links.tests_for("REQ-1") == ("t.a",)
    assert log.records()[-1]["reviewer"] == "reviewer-1"


@pytest.mark.parametrize("text", ['[["REQ-9", "t.a"]]', '[["REQ-1", "t.z"]]', '[["REQ-1"]]', "{}"])
def test_links_to_unknown_ids_are_rejected(tmp_path, text) -> None:
    """verifies: TOOL-AIF-130"""
    session, log = _session(tmp_path, text)
    assert propose_links(session, log, REQUIREMENTS, TESTS) == ()
    assert log.records()[-1]["reason"] == "unusable_reply"


def test_a_failed_call_proposes_nothing(tmp_path) -> None:
    """verifies: TOOL-AIF-150"""
    session, log = _session(tmp_path, "")
    assert propose_links(session, log, REQUIREMENTS, TESTS) == ()
    assert propose_naming(session, log, CASE) is None


@pytest.mark.parametrize(
    ("text", "propose"),
    [
        (json.dumps({"name": "n", "description": "d"}), lambda s, log: propose_naming(s, log, CASE)),
        ('[["REQ-1", "t.a"]]', lambda s, log: propose_links(s, log, REQUIREMENTS, TESTS)),
    ],
    ids=["naming", "links"],
)
def test_a_usable_proposal_counts_as_accepted(tmp_path, text, propose) -> None:
    """verifies: TOOL-AIF-210"""
    session, log = _session(tmp_path, text)
    propose(session, log)
    assert log.counts() == {"accepted": 1, "rejected": 0}


@pytest.mark.parametrize(
    "text",
    [
        "return 0; } int extra(void) { return 1;",
        "if (channel) {",
        "#define END }\nreturn 0;",
        "/* c */ # include <x.h>",
        "%:define END }",
        "<% return 0; %>",
        "return channel<:0:>;",
        "??< return 0; ??>",
        'return "??/"[0];',
        "// c \\\n/* \n} int extra(void) {\n// */",
        "// c \\ \r\nreturn 0;",
        "return 0; /* {",
        "return '{;",
        "return 1'0; } int extra(void) { return '0;",
        'return R"(" )"[0]; } int extra(void) { return R"(" )"[0];',
        # GCC also splices across a NUL between the backslash and the newline.
        "// \\\0\n/*\nreturn 0; } int extra(void) { return 1;\n// */",
    ],
)
def test_a_stub_body_that_could_leave_its_function_is_rejected(tmp_path, text) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, text)
    assert propose_stub_body(session, log, SIGNATURE, context="", check=lambda _: "") is None
    assert log.records()[-1]["reason"] == "unusable_reply"


@pytest.mark.parametrize(
    "text",
    [
        "if (channel) { { return 1; } }\nreturn 0;",
        "return '}' + '\\'' + \"{{ \\\" } # <% \"[0];",
        "return 0; // } #\n/* { <: %: */",
    ],
)
def test_braces_in_comments_and_literals_are_not_counted(tmp_path, text) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, text)
    assert propose_stub_body(session, log, SIGNATURE, context="", check=lambda _: "") is not None


def test_the_model_name_cannot_leave_the_mark_comment(tmp_path) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, "return 0;", model_id="m *\\\n/ } int extra(void) {")
    assert propose_stub_body(session, log, SIGNATURE, context="", check=lambda _: "") is None


def test_the_model_name_cannot_splice_the_mark_across_a_nul(tmp_path) -> None:
    """verifies: TOOL-AIF-110"""
    session, log = _session(tmp_path, "return 0;", model_id="*\\\0\n/ } int extra(void) { return 1; /*")
    assert propose_stub_body(session, log, SIGNATURE, context="", check=lambda _: "") is None


@pytest.mark.parametrize(
    "propose",
    [
        lambda s, log: propose_links(s, log, REQUIREMENTS, TESTS),
        lambda s, log: propose_naming(s, log, CASE),
    ],
    ids=["links", "naming"],
)
def test_a_reply_nested_too_deeply_to_parse_is_rejected(tmp_path, propose) -> None:
    """verifies: TOOL-AIF-210"""
    session, log = _session(tmp_path, "[" * 4000 + "]" * 4000)
    assert not propose(session, log)
    assert log.counts() == {"accepted": 0, "rejected": 1}


def test_a_case_repeated_in_one_reply_is_proposed_once(tmp_path) -> None:
    """verifies: TOOL-AIF-060, TOOL-AIF-210"""
    again = CASES.split("test_cases:\n")[1].replace('"p1"', '"p2"')
    cases, log = _cases(tmp_path, CASES + again, Port())
    assert len(cases) == 1
    assert log.counts() == {"accepted": 1, "rejected": 0}


def _raises(request):
    raise RuntimeError("down")


@pytest.mark.parametrize(
    ("respond", "settings", "code"),
    [
        (_raises, {}, "provider_failure"),
        (lambda request: "text", {}, "invalid_response"),
        (None, {"max_tokens": 1}, "budget_exceeded"),
        (lambda request: time.sleep(1), {"max_seconds": 0.05}, "timeout"),
    ],
)
@pytest.mark.parametrize(
    "propose",
    [
        lambda s, log: propose_naming(s, log, CASE),
        lambda s, log: propose_links(s, log, REQUIREMENTS, TESTS),
        lambda s, log: explain_failure(s, log, _result("fail")),
    ],
    ids=["naming", "links", "explanation"],
)
def test_a_failed_call_counts_as_rejected(tmp_path, propose, respond, settings, code) -> None:
    """verifies: TOOL-AIF-210"""
    registry = AiProviderRegistry()
    registry.register(fake_provider(respond))
    log = ProvenanceLog(tmp_path / "ai.jsonl", FixedClock())
    propose(open_session(registry, AiSettings("fake", **settings), log=log), log)
    assert log.counts() == {"accepted": 0, "rejected": 1}
    assert log.records()[-1]["reason"] == code


def test_an_empty_link_list_is_not_an_accepted_artifact(tmp_path) -> None:
    """verifies: TOOL-AIF-210"""
    session, log = _session(tmp_path, "[]")
    assert propose_links(session, log, REQUIREMENTS, TESTS) == ()
    assert log.counts() == {"accepted": 0, "rejected": 1}


def test_an_explanation_is_an_artifact_a_user_can_review(tmp_path) -> None:
    """verifies: TOOL-AIF-090, TOOL-AIF-210"""
    session, log = _session(tmp_path, "x was not initialised")
    explanation = explain_failure(session, log, _result("fail"))
    assert explanation is not None and log.counts() == {"accepted": 1, "rejected": 0}
    log.review(explanation.request_id, "reviewer-1")
    assert log.review_state(explanation.request_id) == "reviewed"
