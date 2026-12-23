# implements: TOOL-COV-060
"""Every report format states the MC/DC form and mechanism on one line.

The per-decision detail of the text and PDF reports is tested in ``test_mcdc_text_pdf.py``.
"""

from __future__ import annotations

import json

from ectt.exh.results import finalize_result
from ectt.rep.model import CoverageEntry, ReportModel, build_report_model
from ectt.rep.pdf import render_pdf
from ectt.rep.render import render_json, render_text
from tests.rep.test_html_mcdc import _measured
from tests.rep.test_renderers import CLOCK, _result_set

_LINE = "mcdc: form=masking; mechanism=gcc -fcondition-coverage; status=measured"


def _model() -> ReportModel:
    return build_report_model(
        _result_set((finalize_result("t.a", "pass", "ab" * 32),)),
        coverage=(CoverageEntry(unit="src/mcdc_sample.c", covered=8, total=10),),
        clock=CLOCK,
    )


def test_the_text_report_states_form_and_mechanism() -> None:
    """verifies: TOOL-COV-060 - one line in the text report."""
    lines = render_text(_model(), mcdc=_measured()).splitlines()
    assert lines.count(_LINE) == 1


def test_the_json_report_states_form_and_mechanism() -> None:
    """verifies: TOOL-COV-060 - a mcdc object in the JSON report."""
    document = json.loads(render_json(_model(), mcdc=_measured()))
    assert document["mcdc"] == {"form": "masking", "mechanism": "gcc -fcondition-coverage", "status": "measured"}


def test_the_pdf_report_states_form_and_mechanism() -> None:
    """verifies: TOOL-COV-060 - one line in the PDF text."""
    assert _LINE.encode() in render_pdf(_model(), mcdc=_measured())


def test_an_unmeasured_result_is_stated_as_unmeasured() -> None:
    """verifies: TOOL-COV-060 - an unmeasured result does not read as measured."""
    unmeasured = _measured(status="unmeasured", reason="no condition coverage", decisions=(), unmeasured=())
    assert "status=unmeasured" in render_text(_model(), mcdc=unmeasured)
    assert json.loads(render_json(_model(), mcdc=unmeasured))["mcdc"]["status"] == "unmeasured"
    assert b"status=unmeasured" in render_pdf(_model(), mcdc=unmeasured)


def test_without_a_result_the_reports_are_unchanged() -> None:
    """verifies: TOOL-COV-060 - no MC/DC data, no MC/DC line, and the bytes do not change."""
    model = _model()
    assert "mcdc: " not in render_text(model)
    assert "mcdc" not in json.loads(render_json(model))
    assert render_text(model, mcdc=None) == render_text(model)
    assert render_pdf(model, mcdc=None) == render_pdf(model)
