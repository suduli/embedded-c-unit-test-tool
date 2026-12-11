"""``compiler-check``: which host compilers are here (TOOL-TCH-010).

Satisfies: TOOL-TCH-010.
"""

from __future__ import annotations

import argparse
from typing import TextIO

from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR
from ectt.core.determinism import canonical_json
from ectt.tch.detect import detect_host_compilers

__all__ = [
    "HANDLERS",
    "run_compiler_check_command",
]


def run_compiler_check_command(args: argparse.Namespace, stdout: TextIO) -> int:
    """Print the detection report; fail when no host compiler is usable."""
    compilers = detect_host_compilers()
    stdout.write(canonical_json({"compilers": [item.to_dict() for item in compilers]}))
    return EXIT_SUCCESS if any(item.status == "found" for item in compilers) else EXIT_TOOL_ERROR


HANDLERS = {
    "compiler-check": run_compiler_check_command,
}
