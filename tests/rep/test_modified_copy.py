"""Reports say when a wrapped build tested a modified copy (B2)."""

from __future__ import annotations

import dataclasses
import json

import pytest

from ectt.cov.justification import AnnotatedCoverage
from ectt.exh.results import finalize_result
from ectt.rep.errors import ReportModelError
from ectt.rep.html import render_html
from ectt.rep.model import (
    CoverageEntry,
    ModifiedCopy,
    build_report_model,
    load_report_model,
    make_report_model,
    report_model_to_dict,
)
from tests.rep.test_renderers import CLOCK, _result_set

COPY = ModifiedCopy(
    copy_name="adc_ectt_wrap.c",
    original_path="src/adc.c",
    functions=(("scale_raw", ("static",)), ("clamp", ("static", "inline"))),
)


def _base():
    return build_report_model(
        _result_set((finalize_result("t.alpha", "pass", "da" * 32),)),
        coverage=(CoverageEntry(unit="src/adc.c", covered=2, total=3),),
        clock=CLOCK,
    )


def _with_copies(*copies: ModifiedCopy):
    base = _base()
    return make_report_model(
        run_id=base.run_id,
        tests=base.tests,
        coverage=base.coverage,
        partial=base.partial,
        generated_at=base.generated_at,
        execution=base.execution,
        provenance=base.provenance,
        modified_copies=tuple(copies),
    )


def test_report_without_copies_keeps_its_bytes() -> None:
    base = _base()
    doc = report_model_to_dict(base)
    assert "modified_copies" not in doc
    page = render_html(base, AnnotatedCoverage(files=()), {})
    assert "Modified copy tested" not in page


def test_copy_is_listed_in_json_and_html_and_round_trips() -> None:
    model = _with_copies(COPY)
    doc = report_model_to_dict(model)
    assert doc["modified_copies"] == [
        {
            "copy_name": "adc_ectt_wrap.c",
            "functions": [
                {"name": "scale_raw", "removed": ["static"]},
                {"name": "clamp", "removed": ["inline", "static"]},
            ],
            "original_path": "src/adc.c",
        }
    ]
    loaded = load_report_model(json.dumps(doc))
    assert loaded.modified_copies == model.modified_copies
    assert loaded.report_id == model.report_id
    page = render_html(model, AnnotatedCoverage(files=()), {})
    assert "Modified copy tested" in page
    assert "adc_ectt_wrap.c" in page and "src/adc.c" in page
    assert "scale_raw" in page and "inline, static" in page
    assert "describe the copy" in page


def test_tampered_copy_breaks_the_digest() -> None:
    doc = report_model_to_dict(_with_copies(COPY))
    doc["modified_copies"][0]["functions"][0]["removed"] = []
    with pytest.raises(ReportModelError):
        load_report_model(json.dumps(doc))
    doc["modified_copies"][0]["functions"][0]["removed"] = ["const"]
    with pytest.raises(ReportModelError) as refused:
        load_report_model(json.dumps(doc))
    assert refused.value.reason == "digest_mismatch"


def test_copy_with_no_functions_is_refused() -> None:
    with pytest.raises(ReportModelError) as refused:
        ModifiedCopy(copy_name="x_ectt_wrap.c", original_path="x.c", functions=())
    assert refused.value.reason == "invalid_modified_copy"


def test_repeated_function_is_refused() -> None:
    with pytest.raises(ReportModelError) as refused:
        dataclasses.replace(COPY, functions=(("clamp", ("static",)), ("clamp", ("static",))))
    assert refused.value.reason == "invalid_modified_copy"


def test_loader_refuses_a_malformed_copy_entry() -> None:
    doc = report_model_to_dict(_with_copies(COPY))
    doc["modified_copies"] = "not-a-list"
    with pytest.raises(ReportModelError) as refused:
        load_report_model(json.dumps(doc))
    assert refused.value.reason == "invalid_modified_copy"
