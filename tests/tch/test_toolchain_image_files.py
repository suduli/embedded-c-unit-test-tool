# implements: TOOL-TCH-090, TOOL-CIC-050
"""The image recipe covers every shipped toolchain, and the CI example's commands exist.

Neither is built or run here (issues #44, #122).
"""

from __future__ import annotations

from pathlib import Path

import yaml

from ectt.api.catalogue import default_catalogue
from ectt.tch.builtin import built_in_host_configs
from ectt.tch.cross import shipped_cross_configs

_ROOT = Path(__file__).parents[2]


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
