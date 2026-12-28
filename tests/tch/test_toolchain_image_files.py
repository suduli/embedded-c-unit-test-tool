# implements: TOOL-TCH-090, TOOL-CIC-050
"""The image recipe covers every shipped toolchain, and the CI example's commands run.

The image is not built and the workflow is not run on GitHub here (issues #44, #122).
"""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path, PurePosixPath
from string import Template
from typing import Any

import pytest
import yaml

from ectt.api.catalogue import default_catalogue
from ectt.tch.builtin import built_in_host_configs
from ectt.tch.cross import shipped_cross_configs
from ectt.tcm.datacases import (
    DataDrivenTestCase,
    TestCaseExpected,
    TestCaseInputs,
    TestCasesFile,
    refresh_digest,
    save_test_cases_file,
)

_ROOT = Path(__file__).parents[2]


def _example_job() -> dict[str, Any]:
    workflow = yaml.safe_load((_ROOT / "docs" / "ci" / "github-actions-example.yml").read_text(encoding="utf-8"))
    return workflow["jobs"]["test"]


def test_the_image_checks_every_shipped_compiler() -> None:
    recipe = (_ROOT / "docker" / "Dockerfile.toolchains").read_text(encoding="utf-8")
    checks = recipe.split("# A toolchain that cannot say its version")[1]
    # Whole commands: "gcc --version" is also a substring of "arm-none-eabi-gcc --version".
    commands = [c.strip() for c in checks.split("RUN ", 1)[1].split("\n\n")[0].replace("\\\n", " ").split("&&")]
    for config in (*built_in_host_configs(), *shipped_cross_configs()):
        assert f"{config.invocation.executable} --version" in commands
    assert "FROM ${BASE_IMAGE}" in recipe
    # MC/DC needs GCC 14: bookworm ships 12.2, trixie 14.2.
    assert "BASE_IMAGE=debian:trixie-slim@" in recipe


def test_the_ci_example_uses_real_commands_and_options() -> None:
    workflow = yaml.safe_load((_ROOT / "docs" / "ci" / "github-actions-example.yml").read_text(encoding="utf-8"))
    lines = [s["run"] for s in workflow["jobs"]["test"]["steps"] if "ectt.cli" in s.get("run", "")]
    assert len(lines) == 3
    # setup-python fails with "cache: pip" in a repository with no requirements file.
    python = [s for s in workflow["jobs"]["test"]["steps"] if "setup-python" in s.get("uses", "")]
    assert "cache" not in python[0]["with"]
    catalogue = default_catalogue()
    for line in lines:
        words = line.split("ectt.cli ")[1].split()
        known = {argument.name for argument in catalogue.get(words[0]).arguments}
        assert {w for w in words if w.startswith("--")} <= known
    # A fresh harness has no tests, so build-run would fail without a .tests file.
    assert all("--test-cases" in line for line in lines[1:])
    # actions/cache refuses a path with a ".." segment.
    text = (_ROOT / "docs" / "ci" / "github-actions-example.yml").read_text(encoding="utf-8")
    assert "/.." not in text
    # A restored harness is refused after a signature change, so it is never cached.
    assert all("$GEN" in line and "$OUT/gen" not in line for line in lines[1:])


def test_the_image_copies_every_licence_file() -> None:
    """The OFL text goes wherever the fonts go (LIC-050); setuptools only warns when one is missing."""
    recipe = (_ROOT / "docker" / "Dockerfile.toolchains").read_text(encoding="utf-8")
    before_install = recipe.split("/opt/venv/bin/pip install")[0]
    landed: set[PurePosixPath] = set()
    for line in before_install.splitlines():
        if line.startswith("COPY "):
            *sources, destination = line.split()[1:]
            for source in (_ROOT / name for name in sources):
                # Docker copies what a folder holds, not the folder.
                found = [f.relative_to(source) for f in source.rglob("*")] if source.is_dir() else [Path(source.name)]
                landed |= {PurePosixPath(destination) / f.as_posix() for f in found}
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for pattern in project["tool"]["setuptools"]["license-files"]:
        files = [path.relative_to(_ROOT) for path in _ROOT.glob(pattern)]
        assert files, pattern
        assert [f for f in files if PurePosixPath("/opt/ectt") / f.as_posix() not in landed] == []


@pytest.mark.skipif(shutil.which("gcc") is None, reason="needs gcc on PATH")
def test_the_ci_example_runs_on_a_unit_with_no_header(tmp_path: Path) -> None:
    """verifies: TOOL-CIC-050 - its own commands, with nothing in the project but the unit and its cases."""
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "src" / "unit.c").write_text("int add(int a, int b) { return a + b; }\n", encoding="utf-8")
    case = DataDrivenTestCase(
        case_id="unit.adds",
        unit="src/unit.c",
        function="add",
        inputs=TestCaseInputs(parameters={"a": "2", "b": "3"}),
        expected=TestCaseExpected(return_value="5"),
        stubs=(),
    )
    save_test_cases_file(TestCasesFile("1", (refresh_digest(case),)), root / "tests" / "unit.tests")
    folders = {"OUT": str(tmp_path / "out"), "GEN": str(tmp_path / "gen")}

    commands = [step["run"] for step in _example_job()["steps"] if step.get("run", "").startswith("python ")]
    for command in commands:
        argv = [Template(word).substitute(folders) for word in shlex.split(command)]
        done = subprocess.run([sys.executable, *argv[1:]], cwd=root, capture_output=True, text=True, check=False)
        assert done.returncode == 0, (command, done.stdout, done.stderr)
    database = root / "compile_commands.json"
    assert database.is_file()
    # A database the project already has is left alone.
    database.write_text("[]", encoding="utf-8")
    writer = next(c for c in commands if c.startswith("python -c "))
    subprocess.run([sys.executable, *shlex.split(writer)[1:]], cwd=root, check=True)
    assert database.read_text(encoding="utf-8") == "[]"


def test_the_ci_example_pins_ectt_and_keys_the_cache_on_it() -> None:
    """ectt's version is the same for every commit, so the analysis cache cannot tell two apart (#122)."""
    job = _example_job()
    assert re.fullmatch(r"[0-9a-f]{40}", job.get("env", {}).get("ECTT_REF", ""))
    install = next(s["run"] for s in job["steps"] if "pip install" in s.get("run", ""))
    assert "@$ECTT_REF" in install
    cache = next(s["with"] for s in job["steps"] if "actions/cache" in s.get("uses", ""))
    for key in (cache["key"], *cache["restore-keys"].split("\n")):
        assert not key.strip() or "${{ env.ECTT_REF }}" in key, key
