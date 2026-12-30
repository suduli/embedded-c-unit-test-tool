"""The CI image recipe is versioned with the release (WP-PKG-05).

Verifies: TOOL-INS-090.

The recipe is read, never built.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
RECIPE = (ROOT / "docker" / "Dockerfile.ci").read_text(encoding="utf-8")
INSTRUCTIONS = [line for line in RECIPE.splitlines() if not line.startswith("#")]


def test_the_build_fails_unless_the_tag_version_is_the_installed_one() -> None:
    """verifies: TOOL-INS-090"""
    assert "ARG VERSION" in INSTRUCTIONS
    assert 'LABEL org.opencontainers.image.version="${VERSION}"' in INSTRUCTIONS
    assert "version('ectt')" in RECIPE and '= "${VERSION}"' in RECIPE


def test_everything_copied_exists_and_no_base_digest_is_invented() -> None:
    """verifies: TOOL-INS-090"""
    sources = [s for line in INSTRUCTIONS if line.startswith("COPY ") for s in line.split()[1:-1]]
    assert sources
    assert all((ROOT / source).exists() for source in sources)
    assert "FROM ${BASE_IMAGE}" in INSTRUCTIONS
    assert not re.search(r"sha256:[0-9a-f]{64}", RECIPE)


def test_it_does_not_run_as_root() -> None:
    """verifies: TOOL-INS-090"""
    assert [line for line in INSTRUCTIONS if line.startswith("USER ")][-1] != "USER root"
