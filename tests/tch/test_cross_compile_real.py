# implements: TOOL-TCH-030
"""A generated harness compiles with the real GNU toolchains.

Compile only: nothing is linked or run on a target. A compiler that is not
installed skips its case, unless ``ECTT_REQUIRE_CROSS`` is set (the Linux CI
job sets it), so CI cannot pass by skipping.
"""

from __future__ import annotations

import io
import json
import os
import shlex
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from ectt.ana.frontend import parse
from ectt.ana.interface import extract_interfaces
from ectt.ana.persist import assemble_analysis_model
from ectt.bld.crossbuild import plan_cross_build
from ectt.bld.plan import ArtifactSpec
from ectt.cli.dispatch import run
from ectt.core.determinism import FixedClock
from ectt.tch.builtin import built_in_host_configs
from ectt.tch.cross import shipped_cross_configs

# No libc is assumed on the target: the header redirects the result stream,
# which the harness allows before it would include <stdio.h>.
_HEADER = """#ifndef CALC_H
#define CALC_H
void target_write(const char *text);
#define ECTT_STREAM_WRITE(text) target_write(text)
int sensor_read(void);
int scale(int x);
#endif
"""
_SOURCE = """#include "calc.h"
int scale(int x) { int s = sensor_read(); return (s > 0 && x > 0) ? s * x : 0; }
"""


def _generate(tmp_path: Path) -> list[Path]:
    src = tmp_path / "src"
    src.mkdir()
    (src / "calc.h").write_text(_HEADER, encoding="utf-8")
    (src / "calc.c").write_text(_SOURCE, encoding="utf-8")
    unit = extract_interfaces(parse(src / "calc.c", args=["-std=c11"]), working_directory=src)
    model = assemble_analysis_model(
        [replace(unit, path="calc.c")], source_root=src, clock=FixedClock("2026-12-11T00:00:00Z")
    )
    analysis = src / "analysis.json"
    analysis.write_text(model.to_json(), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    argv = ["generate-harness", "--analysis", str(analysis), "--unit", "calc.c", "--output", str(tmp_path / "gen")]
    argv += ["--stubs", json.dumps([{"name": "sensor_read", "return_type": "int", "parameters": []}])]
    argv += ["--headers", json.dumps(["calc.h"])]
    assert run(argv, stdout=out, stderr=err) == 0, err.getvalue()
    written = [tmp_path / "gen" / name for name in json.loads(out.getvalue())["written"]]
    sources = [path for path in written if path.suffix == ".c"]
    for folder in {path.parent for path in sources}:
        shutil.copy(src / "calc.h", folder / "calc.h")
    return [*sources, src / "calc.c"]


@pytest.mark.parametrize("name", ["gcc", "arm-none-eabi-gcc", "riscv64-unknown-elf-gcc"])
def test_the_generated_harness_compiles(tmp_path: Path, name: str) -> None:
    """verifies: TOOL-TCH-030, TOOL-TGT-010 (compile only)"""
    (config,) = [c for c in (*built_in_host_configs(), *shipped_cross_configs()) if c.name == name]
    if shutil.which(config.invocation.executable) is None:
        if os.environ.get("ECTT_REQUIRE_CROSS"):
            pytest.fail(f"{config.invocation.executable} is required but not installed")
        pytest.skip(f"{config.invocation.executable} is not installed")

    sources = _generate(tmp_path)
    specs = tuple(
        ArtifactSpec(f"{path.stem}.o", path.relative_to(tmp_path).as_posix(), "0" * 64, name, ()) for path in sources
    )
    (tmp_path / "build").mkdir()
    plan = plan_cross_build(specs, config)
    assert len(plan.commands) == len(sources) >= 3
    for command in plan.commands:
        result = subprocess.run(
            shlex.split(command.command_line), cwd=tmp_path, capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, f"{command.command_line}\n{result.stderr}"
        assert (tmp_path / command.output_path).is_file()
