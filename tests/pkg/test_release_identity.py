"""One version names a release, in the package, its report and its SBOM (WP-PKG-02).

Verifies: TOOL-QUA-050.

Not covered: the self-contained archive of TOOL-INS-040, which does not exist yet.
"""

from __future__ import annotations

import pathlib
import tomllib

import ectt
from ectt.sec.sbom import (
    SbomComponent,
    dump_sbom,
    generate_sbom,
    read_installed_packages,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_the_source_and_the_package_name_the_same_version() -> None:
    """verifies: TOOL-QUA-050"""
    assert ectt.__version__ == PROJECT["version"]


def test_the_sbom_of_this_installation_names_the_release_and_its_dependencies() -> None:
    """verifies: TOOL-QUA-050"""
    installed = {p.name.lower(): p for p in read_installed_packages()}
    wanted = ["ectt", "pyyaml", "libclang"]
    components = [
        SbomComponent(p.name, p.version, p.licence, is_tool=p.name == "ectt")
        for p in (installed[name] for name in wanted)
    ]
    result = generate_sbom(components)
    tool = result.document["metadata"]["component"]
    assert tool["version"] == PROJECT["version"]
    assert {c["name"].lower() for c in result.document["components"]} == {"pyyaml", "libclang"}
    assert dump_sbom(result) == dump_sbom(generate_sbom(reversed(components)))
