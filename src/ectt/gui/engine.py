"""Call an engine operation the way the command line does and read its JSON answer.

The window never reaches into the engine's modules: it runs a catalogue operation through the same
entry point as ``ectt`` (``ectt.cli.dispatch.run``), so what it shows is what a terminal would
(TOOL-UIX-010). No Qt here.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from typing import Any

from ectt.cli.dispatch import run
from ectt.gui.commandlog import LOG, exit_outcome, raised_outcome

__all__ = ["EngineResult", "call"]


@dataclass(frozen=True)
class EngineResult:
    code: int
    data: Any
    error: str

    @property
    def ok(self) -> bool:
        return self.code == 0


def call(argv: list[str]) -> EngineResult:
    """Run ``ectt <argv>``; ``data`` is the parsed JSON output, ``error`` the message of a refusal."""
    out, err = io.StringIO(), io.StringIO()
    entry = LOG.begin(argv)
    try:
        code = run(argv, stdout=out, stderr=err)
    except BaseException:
        LOG.finish(entry, raised_outcome())
        raise
    LOG.finish(entry, exit_outcome(code))
    text = out.getvalue()
    try:
        data = json.loads(text) if text.strip() else None
    except json.JSONDecodeError:
        data = None
    return EngineResult(code, data, err.getvalue().strip())
