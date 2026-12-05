# implements: TOOL-PAR-010, DSN-ANA-090
"""Tests for compiler system include probing (ectt.ana.sysincludes).

Verifies: TOOL-PAR-010, DSN-ANA-090.
The fixture is the verbatim `gcc -E -v` output of the local gcc:14 image
(GCC 14.4.0). No Docker is needed to run these tests.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from ectt.ana.errors import SystemIncludeProbeError
from ectt.ana.frontend import ClangFrontend
from ectt.ana.sysincludes import parse_include_search_list, probe_system_include_dirs

FIXTURE = Path(__file__).parent / "fixtures" / "gcc14_E_v_include_search.txt"

GCC14_DIRS = (
    "/usr/local/lib/gcc/x86_64-linux-gnu/14.4.0/include",
    "/usr/local/include",
    "/usr/local/lib/gcc/x86_64-linux-gnu/14.4.0/include-fixed",
    "/usr/include/x86_64-linux-gnu",
    "/usr/include",
)


def _fixture_text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def test_parse_real_gcc14_search_list_in_order() -> None:
    """verifies: TOOL-PAR-010"""
    assert parse_include_search_list(_fixture_text()) == GCC14_DIRS


def test_probe_uses_injected_runner_and_expected_argv() -> None:
    """verifies: TOOL-PAR-010"""
    seen: list[list[str]] = []

    def runner(argv: Sequence[str]) -> tuple[int, str]:
        seen.append(list(argv))
        return 0, _fixture_text()

    dirs = probe_system_include_dirs("gcc", language_standard="c99", runner=runner)

    assert dirs == GCC14_DIRS
    assert len(seen) == 1
    argv = seen[0]
    assert argv[0] == "gcc"
    assert "-E" in argv and "-v" in argv and "-std=c99" in argv


def test_probe_nonzero_exit_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""

    def runner(argv: Sequence[str]) -> tuple[int, str]:
        return 1, "gcc: fatal error: no input files"

    with pytest.raises(SystemIncludeProbeError) as info:
        probe_system_include_dirs("gcc", runner=runner)
    assert info.value.reason == "system_include_probe_failed"


def test_missing_compiler_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""
    with pytest.raises(SystemIncludeProbeError) as info:
        probe_system_include_dirs("ectt-no-such-compiler-xyz")
    assert info.value.reason == "system_include_compiler_not_found"


def test_missing_begin_marker_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""
    with pytest.raises(SystemIncludeProbeError) as info:
        parse_include_search_list("gcc version 14.4.0\nEnd of search list.\n")
    assert info.value.reason == "system_include_marker_missing"


def test_missing_end_marker_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""
    text = "#include <...> search starts here:\n /usr/include\n"
    with pytest.raises(SystemIncludeProbeError) as info:
        parse_include_search_list(text)
    assert info.value.reason == "system_include_marker_missing"


def test_empty_list_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""
    text = "#include <...> search starts here:\nEnd of search list.\n"
    with pytest.raises(SystemIncludeProbeError) as info:
        parse_include_search_list(text)
    assert info.value.reason == "system_include_list_empty"


def test_unexpected_line_is_named_failure() -> None:
    """verifies: TOOL-PAR-010"""
    text = "#include <...> search starts here:\n/usr/include\nEnd of search list.\n"
    with pytest.raises(SystemIncludeProbeError) as info:
        parse_include_search_list(text)
    assert info.value.reason == "system_include_line_malformed"


def test_frontend_resolves_standard_header_only_with_system_dirs(tmp_path: Path) -> None:
    """verifies: TOOL-PAR-010, DSN-ANA-090"""
    inc = tmp_path / "sysinc"
    inc.mkdir()
    (inc / "ectt_probe.h").write_text("#define ECTT_PROBE 1\n", encoding="utf-8")
    src = tmp_path / "unit.c"
    src.write_text("#include <ectt_probe.h>\nint f(void) { return ECTT_PROBE; }\n", encoding="utf-8")
    fe = ClangFrontend()

    without = fe.parse(src, args=["-std=c99"], working_directory=str(tmp_path))
    assert without.status == "failed"
    assert any("ectt_probe.h" in d.message for d in without.diagnostics)

    with_dirs = fe.parse(
        src,
        args=["-std=c99"],
        working_directory=str(tmp_path),
        system_include_dirs=[str(inc)],
    )
    assert with_dirs.status == "parsed"
