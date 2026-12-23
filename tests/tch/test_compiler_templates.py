# implements: TOOL-TCH-100
"""The shipped templates load and plan a command; none has met a real compiler (#45)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.bld.crossbuild import plan_cross_build
from ectt.bld.plan import ArtifactSpec
from ectt.tch.config import load_compiler_config
from ectt.tch.errors import TchError

_TEMPLATES = sorted((Path(__file__).parents[2] / "docs" / "user" / "compiler-templates").glob("*.yaml"))


def test_three_templates_ship() -> None:
    assert [path.stem for path in _TEMPLATES] == ["iar-iccarm", "keil-armcc", "keil-armclang"]


@pytest.mark.parametrize("path", _TEMPLATES, ids=lambda path: path.stem)
def test_a_template_loads_says_untested_and_offers_no_coverage(path: Path) -> None:
    assert path.read_text(encoding="utf-8").startswith("# UNTESTED")
    config = load_compiler_config(path)
    spec = ArtifactSpec("a.o", "a.c", "0" * 64, config.name, ())
    (command,) = plan_cross_build((spec,), config).commands
    assert command.command_line.startswith(config.invocation.executable + " ")
    with pytest.raises(TchError):
        plan_cross_build((spec,), config, coverage_kinds=("line",))
