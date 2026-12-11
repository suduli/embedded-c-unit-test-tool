# implements: TOOL-INS-080
"""``environment-check``: what this machine provides, and what is missing (TOOL-INS-080).

Checks the toolchain and the features the tool relies on and says plainly what
is missing or unsupported. Needed to run: one host compiler (``gcc`` or
``clang``) that states its version, and a loadable ``libclang``. ``gcov``,
``gdb`` and MC/DC support (GCC 14 or later) are reported but never fail the check.

Satisfies: TOOL-INS-080.
"""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Callable
from typing import Any, TextIO

from ectt.ana.errors import LibclangError
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import canonical_json
from ectt.tch.detect import DetectedCompiler, detect_host_compilers
from ectt.tch.environment import (
    KIND_FEATURE,
    KIND_TOOLCHAIN,
    EnvironmentRequirement,
    verify_environment,
)
from ectt.tch.errors import TchError
from ectt.tch.gating import check_version

__all__ = [
    "HANDLERS",
    "check_environment",
    "run_environment_check_command",
]

_OPTIONAL_TOOLS = ("gcov", "gdb")


def _libclang_version() -> str:
    from ectt.ana.frontend import get_libclang_version

    return get_libclang_version()


def check_environment(
    *,
    compilers: tuple[DetectedCompiler, ...],
    libclang_version: Callable[[], str],
    which: Callable[[str], str | None],
) -> tuple[dict[str, Any], bool]:
    """The report and whether the tool can run here. Everything outside is injected."""
    by_name = {item.name: item for item in compilers}

    def resolve(name: str) -> str | None:
        item = by_name.get(name)
        if item is not None:
            return item.path or None if item.status != "missing" else None
        return which(name)

    libclang: dict[str, str | None]
    try:
        libclang = {"error": None, "version": libclang_version()}
    except LibclangError as exc:  # not installed, not loadable, or no version: that is the answer
        libclang = {"error": str(exc), "version": None}

    gcc = by_name.get("gcc")
    mcdc = False
    if gcc is not None and gcc.status == "found":
        try:
            mcdc = check_version("mcdc", "gcc", gcc.banner).supported
        except TchError:
            mcdc = False

    requirements = (
        *(
            EnvironmentRequirement(KIND_TOOLCHAIN, name, declared_version=getattr(by_name.get(name), "version", "") or None)
            for name in ("gcc", "clang", *_OPTIONAL_TOOLS)
        ),
        EnvironmentRequirement(KIND_FEATURE, "libclang"),
        EnvironmentRequirement(KIND_FEATURE, "mcdc"),
    )
    report = verify_environment(
        requirements,
        feature_availability={"libclang": libclang["version"] is not None, "mcdc": mcdc},
        executable_resolver=resolve,
    )

    compiler_ok = any(item.status == "found" for item in compilers)
    missing_required = [
        name for name, ok in (("host compiler (gcc or clang)", compiler_ok), ("libclang", libclang["version"] is not None)) if not ok
    ]
    payload = {
        "compilers": [item.to_dict() for item in compilers],
        "environment": report.to_dict()["results"],
        "libclang": libclang,
        "missing_required": missing_required,
        "ok": not missing_required,
        "optional": [*_OPTIONAL_TOOLS, "mcdc"],
    }
    return payload, not missing_required


def run_environment_check_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the report; fail when something required is missing."""
    payload, ok = check_environment(
        compilers=detect_host_compilers(), libclang_version=_libclang_version, which=shutil.which
    )
    stdout.write(canonical_json(payload))
    return EXIT_SUCCESS if ok else EXIT_TOOL_ERROR


HANDLERS = {
    "environment-check": run_environment_check_command,
}
