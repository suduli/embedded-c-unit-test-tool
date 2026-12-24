# implements: TOOL-AIF-060, TOOL-AIF-110, TOOL-AIF-120, TOOL-AIF-130, TOOL-AIF-140
"""What AI may propose (WP-AIF-08, 09, 10, 11, 13).

Every function here returns a proposal and writes nothing to a project. A failed
call or a reply that cannot be used yields no proposal and is recorded as
rejected. No expected value is taken from a reply.

Satisfies: TOOL-AIF-060, TOOL-AIF-110, TOOL-AIF-120, TOOL-AIF-130, TOOL-AIF-140.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace

from ectt.aif.artifacts import record_validation, validated_case
from ectt.aif.provenance import ProvenanceError, ProvenanceLog
from ectt.aif.session import AiRequestError, AiSession
from ectt.atg.lifecycle import TestValidationPort, make_candidate
from ectt.core.errors import EcttError
from ectt.exh.results import ResultRecord
from ectt.gen.stubregen import stub_with_user_region
from ectt.gen.stubs import FunctionSignature
from ectt.prj.yaml_adapter import RestrictedYamlAdapter
from ectt.tcm.datacases import DataDrivenTestCase, parse_test_cases_document
from ectt.trc.associations import AssociationSet

__all__ = [
    "Explanation",
    "LinkProposal",
    "NamingProposal",
    "StubProposal",
    "confirm_link",
    "explain_failure",
    "propose_cases",
    "propose_links",
    "propose_naming",
    "propose_stub_body",
]

_UNUSABLE = "unusable_reply"

#: One pass, left to right, so a comment opener inside a literal is not a comment.
_COMMENT_OR_LITERAL = re.compile(
    r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.DOTALL
)


def _may_leave_its_function(body: str) -> bool:
    """Whether ``body`` could close the braces around it, or hide that it does."""
    # No stub needs a control character, and GCC splices a line across a NUL.
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", body):
        return True
    # Trigraphs and line splices are applied before comments and literals are read.
    if re.search(r"\?\?[=/'()!<>-]|\\[ \t\f\v]*(\r|\n|$)", body):
        return True
    # A GNU C raw string ends elsewhere than the ordinary string it would be read as here.
    if re.search(r'\b(?:u8|[uUL])?R"', body):
        return True
    # A C23 digit separator would be read here as the start of a character literal.
    if re.search(r"\b[0-9]\w*'", body):
        return True
    code = _COMMENT_OR_LITERAL.sub(" ", body.replace("\r", "\n"))
    # Left over: preprocessor lines, digraphs, and an unterminated comment or literal.
    if re.search(r"""#|<%|%>|<:|:>|%:|/\*|["']""", code):
        return True
    depth = 0
    for brace in re.findall(r"[{}]", code):
        depth += 1 if brace == "{" else -1
        if depth < 0:
            return True
    return depth != 0


@dataclass(frozen=True)
class StubProposal:
    name: str
    body: str  # marked as AI-made
    stub_text: str
    request_id: str


@dataclass(frozen=True)
class Explanation:
    """Commentary on a result. It is not part of the result."""

    test_id: str
    text: str
    model: str
    generated_at: str
    request_id: str


@dataclass(frozen=True)
class NamingProposal:
    case_id: str
    name: str
    description: str
    model: str
    generated_at: str
    request_id: str


@dataclass(frozen=True)
class LinkProposal:
    requirement_id: str
    test_id: str
    request_id: str


def _ask(session: AiSession, log: ProvenanceLog, prompt: str) -> tuple[str, str] | None:
    """The reply text and its request id, or ``None`` when the call gave nothing."""
    outcome = session.generate(prompt)
    if outcome.status != "ok":
        record_validation(log, outcome.request_id, "", outcome.code)
        return None
    return str(outcome.value), outcome.request_id


def _made_by(log: ProvenanceLog, request_id: str) -> tuple[str, str]:
    attempt = log.attempt(request_id)
    return f"{attempt['model_id']}@{attempt['model_version']}", attempt["generated_at"]


def propose_cases(
    session: AiSession,
    log: ProvenanceLog,
    *,
    unit: str,
    function: str,
    targets: Collection[str],
    context: str,
    port: TestValidationPort,
) -> tuple[DataDrivenTestCase, ...]:
    """Cases for uncovered ``targets`` that compiled, ran and reached one of them."""
    if not targets:
        raise AiRequestError("name the uncovered code to target", reason="no_targets")
    reply = _ask(
        session,
        log,
        "Reply with only a .tests YAML document (schema_version 1) of test cases for "
        f"{function} in {unit} that cover: {', '.join(sorted(targets))}\n\n{context}",
    )
    if reply is None:
        return ()
    text, request_id = reply
    try:
        parsed = parse_test_cases_document(RestrictedYamlAdapter().load(text)).cases
        if not parsed or any((c.unit, c.function) != (unit, function) for c in parsed):
            raise ProvenanceError("the reply is not about the function asked for", reason=_UNUSABLE)
        # Ids and expected values are not taken from the reply: the run supplies them.
        # A stub's expected call count is one of those values.
        candidates = [
            make_candidate(
                unit, function, c.inputs, stubs=[replace(s, expect_calls=None) for s in c.stubs]
            )
            for c in parsed
        ]
    except (EcttError, ValueError):
        record_validation(log, request_id, "", _UNUSABLE)
        return ()
    outcome_cases = (
        validated_case(log, request_id, candidate, port, targets=targets)
        for candidate in {c.candidate_id: c for c in candidates}.values()
    )
    return tuple(case for case in outcome_cases if case is not None)


def propose_stub_body(
    session: AiSession,
    log: ProvenanceLog,
    signature: FunctionSignature,
    *,
    context: str,
    check: Callable[[str], str],
) -> StubProposal | None:
    """A stub body from its calling context.

    ``check`` compiles and runs the whole stub text and returns ``""`` or why it
    is rejected (TOOL-AIF-070); it is not optional.
    """
    reply = _ask(
        session,
        log,
        "Reply with only the C statements of a stub body for "
        f"{signature.signature_text}, called as below.\n\n{context}",
    )
    if reply is None:
        return None
    text, request_id = reply
    model, generated_at = _made_by(log, request_id)
    mark = f"AI-generated: {model}, {generated_at}, request {request_id}, unreviewed"
    body = f"/* {mark.replace('*/', '* /')} */\n{text.rstrip()}\n"
    # The body must not be able to close its own region, or the function around it.
    # The mark is checked too: the model name in it comes from the provider.
    if "ectt:" in text or _may_leave_its_function(body):
        record_validation(log, request_id, signature.name, _UNUSABLE)
        return None
    stub_text = stub_with_user_region(signature, body)
    reason = check(stub_text)
    record_validation(log, request_id, signature.name, reason)
    return None if reason else StubProposal(signature.name, body, stub_text, request_id)


def explain_failure(
    session: AiSession, log: ProvenanceLog, record: ResultRecord, *, context: str = ""
) -> Explanation | None:
    if record.outcome not in ("fail", "error", "timeout"):
        raise AiRequestError(f"test '{record.test_id}' did not fail", reason="not_a_failure")
    facts = [f"Test {record.test_id} ended with outcome {record.outcome}. Explain why."]
    facts += [
        f"{f.location.file}:{f.location.line}: {f.assertion}: expected {f.expected}, got {f.actual}"
        for f in record.failures
    ]
    reply = _ask(session, log, "\n".join([*facts, context]))
    if reply is None:
        return None
    text, request_id = reply
    model, generated_at = _made_by(log, request_id)
    record_validation(log, request_id, record.test_id, "")
    return Explanation(record.test_id, text, model, generated_at, request_id)


def propose_naming(
    session: AiSession, log: ProvenanceLog, case: DataDrivenTestCase
) -> NamingProposal | None:
    """A name and description for a case. The case and its id are left alone."""
    reply = _ask(
        session,
        log,
        'Reply with only JSON {"name": ..., "description": ...} for this test case:\n'
        + json.dumps(case.content_payload(), sort_keys=True),
    )
    if reply is None:
        return None
    text, request_id = reply
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        data = None
    if not (
        isinstance(data, dict)
        and set(data) == {"name", "description"}
        and all(isinstance(v, str) and v.strip() for v in data.values())
    ):
        record_validation(log, request_id, case.case_id, _UNUSABLE)
        return None
    record_validation(log, request_id, case.case_id, "")
    model, generated_at = _made_by(log, request_id)
    return NamingProposal(
        case.case_id, data["name"], data["description"], model, generated_at, request_id
    )


def propose_links(
    session: AiSession,
    log: ProvenanceLog,
    requirements: Mapping[str, str],
    tests: Mapping[str, str],
) -> tuple[LinkProposal, ...]:
    """Suggested requirement-to-test links; see :func:`confirm_link`."""
    reply = _ask(
        session,
        log,
        "Reply with only a JSON array of [requirement id, test id] pairs that belong together.\n"
        + json.dumps({"requirements": dict(requirements), "tests": dict(tests)}, sort_keys=True),
    )
    if reply is None:
        return ()
    text, request_id = reply
    try:
        pairs = json.loads(text)
    except (ValueError, RecursionError):
        pairs = None
    if not isinstance(pairs, list) or not pairs or not all(
        isinstance(p, list)
        and len(p) == 2
        and all(isinstance(i, str) for i in p)
        and p[0] in requirements
        and p[1] in tests
        for p in pairs
    ):
        record_validation(log, request_id, "", _UNUSABLE)
        return ()
    record_validation(log, request_id, "", "")
    return tuple(LinkProposal(r, t, request_id) for r, t in sorted({(r, t) for r, t in pairs}))


def confirm_link(
    log: ProvenanceLog, associations: AssociationSet, proposal: LinkProposal, reviewer: str
) -> None:
    """Add one suggested link because an identified user says so."""
    if not reviewer.strip():
        raise ProvenanceError("a confirmation needs the user's identity", reason="no_reviewer")
    log.append(
        {
            "type": "link_confirmed",
            "request_id": proposal.request_id,
            "requirement_id": proposal.requirement_id,
            "test_id": proposal.test_id,
            "reviewer": reviewer,
            "reviewed_at": log.clock.isoformat(),
        }
    )
    associations.add(proposal.requirement_id, proposal.test_id)
