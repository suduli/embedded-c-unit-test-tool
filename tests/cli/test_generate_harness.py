# implements: TOOL-HAR-040, TOOL-STB-010, TOOL-CIC-030
"""Tests for the ``generate-harness`` command (WP-CLI-A3).

Verifies: TOOL-HAR-040, TOOL-STB-010, TOOL-CIC-030.
The analysis model is produced by real libclang extraction of a small unit with
one external callee; no C compiler is invoked here.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from ectt.ana.frontend import ClangFrontend
from ectt.ana.interface import extract_interfaces
from ectt.ana.persist import assemble_analysis_model
from ectt.cli.exit_codes import EXIT_SUCCESS, EXIT_TOOL_ERROR, EXIT_USAGE
from ectt.cli.generate_harness import run_generate_harness_command
from ectt.core.determinism import FixedClock

UNIT_SOURCE = (
    "int ext_fn(int x);\n"
    "int uut_add(int a) { return ext_fn(a) + 1; }\n"
)

STUB_SPEC = json.dumps(
    [{"name": "ext_fn", "return_type": "int", "parameters": [["int", "x"]]}]
)


@pytest.fixture()
def model_path(tmp_path: Path) -> Path:
    """A real analysis model for the unit, written as the CLI reads it."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "uut.c").write_text(UNIT_SOURCE, encoding="utf-8")
    fe = ClangFrontend()
    tu = fe.parse(src_dir / "uut.c", args=["-std=c99"], working_directory=src_dir)
    assert tu.status == "parsed"
    unit = extract_interfaces(tu, working_directory=src_dir)
    model = assemble_analysis_model(
        [unit], clock=FixedClock("2026-12-05T00:00:00Z"), source_root=src_dir
    )
    path = tmp_path / "analysis" / "model.json"
    path.parent.mkdir()
    path.write_text(json.dumps(model.to_dict()), encoding="utf-8")
    return path


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = run_generate_harness_command(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _args(model: Path, output: Path, *extra: str, unit: str = "uut.c") -> list[str]:
    return ["generate-harness", "--analysis", str(model), "--unit", unit, "--output", str(output), *extra]


def test_happy_path_writes_harness_and_stubs(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040, TOOL-STB-010"""
    out_root = tmp_path / "out"
    code, stdout, _ = _run(_args(model_path, out_root, "--stubs", STUB_SPEC))
    assert code == EXIT_SUCCESS
    summary = json.loads(stdout)
    assert summary["directory"] == "uut"
    assert summary["stubbed"] == ["ext_fn"]
    assert summary["unstubbed"] == []
    assert summary["harness_regenerated"] is False
    harness = (out_root / "uut" / "harness.c").read_text(encoding="utf-8")
    stubs = (out_root / "uut" / "stubs.c").read_text(encoding="utf-8")
    assert '#include "uut.h"' in harness
    assert "ext_fn" in stubs


def test_output_is_byte_stable_across_runs(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - the same model and arguments write identical bytes."""
    out_root = tmp_path / "out"
    assert _run(_args(model_path, out_root, "--stubs", STUB_SPEC))[0] == EXIT_SUCCESS
    first = {p: p.read_bytes() for p in sorted(out_root.rglob("*.c"))}
    assert _run(_args(model_path, out_root, "--stubs", STUB_SPEC))[0] == EXIT_SUCCESS
    second = {p: p.read_bytes() for p in sorted(out_root.rglob("*.c"))}
    assert first == second and first


def test_unknown_unit_is_refused_and_nothing_is_written(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-CIC-030 - an unknown unit exits as a tool error, writes nothing."""
    out_root = tmp_path / "out"
    code, _, stderr = _run(_args(model_path, out_root, unit="missing.c"))
    assert code == EXIT_TOOL_ERROR
    assert "unknown_unit" in stderr
    assert not (out_root / "missing").exists()


def test_stub_that_is_not_an_external_callee_is_refused(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-STB-010 - a stub for a function the unit does not call is refused."""
    out_root = tmp_path / "out"
    spec = json.dumps([{"name": "not_called", "return_type": "int", "parameters": []}])
    code, _, stderr = _run(_args(model_path, out_root, "--stubs", spec))
    assert code == EXIT_TOOL_ERROR
    assert "stub_not_external" in stderr
    assert not (out_root / "uut" / "harness.c").exists()


def test_existing_edited_stub_file_is_never_overwritten(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-STB-020 - a stub file the user edited is refused, not replaced."""
    out_root = tmp_path / "out"
    assert _run(_args(model_path, out_root, "--stubs", STUB_SPEC))[0] == EXIT_SUCCESS
    stubs_path = out_root / "uut" / "stubs.c"
    edited = stubs_path.read_text(encoding="utf-8") + "/* user edit */\n"
    stubs_path.write_text(edited, encoding="utf-8")
    code, _, stderr = _run(_args(model_path, out_root, "--stubs", STUB_SPEC))
    assert code == EXIT_TOOL_ERROR
    assert "existing_edited_file" in stderr
    assert stubs_path.read_text(encoding="utf-8") == edited


def test_edit_outside_user_regions_is_refused_not_lost(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - a change outside the user regions is refused, not rewritten away."""
    out_root = tmp_path / "out"
    assert _run(_args(model_path, out_root))[0] == EXIT_SUCCESS
    harness_path = out_root / "uut" / "harness.c"
    edited = harness_path.read_text(encoding="utf-8").replace("uut_add", "uut_other")
    harness_path.write_text(edited, encoding="utf-8")
    code, _, stderr = _run(_args(model_path, out_root))
    assert code == EXIT_TOOL_ERROR
    assert "existing_edited_file" in stderr
    assert harness_path.read_text(encoding="utf-8") == edited


def test_changed_interface_conflicts_instead_of_overwriting(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - a harness generated for another interface is a conflict."""
    out_root = tmp_path / "out"
    assert _run(_args(model_path, out_root))[0] == EXIT_SUCCESS
    harness_path = out_root / "uut" / "harness.c"
    text = harness_path.read_text(encoding="utf-8")
    fingerprint = next(line for line in text.splitlines() if "Interface fingerprint:" in line)
    stale = fingerprint.split("Interface fingerprint:")[0] + "Interface fingerprint: " + "0" * 32 + " */"
    harness_path.write_text(text.replace(fingerprint, stale), encoding="utf-8")
    edited = harness_path.read_text(encoding="utf-8")
    code, _, stderr = _run(_args(model_path, out_root))
    assert code == EXIT_TOOL_ERROR
    assert "harness_regeneration_conflict" in stderr
    assert harness_path.read_text(encoding="utf-8") == edited


def test_user_region_edit_survives_a_rerun(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-HAR-040 - the user-region content is kept byte-for-byte on regeneration."""
    out_root = tmp_path / "out"
    assert _run(_args(model_path, out_root))[0] == EXIT_SUCCESS
    harness_path = out_root / "uut" / "harness.c"
    slot = "/* ectt:user-region: user-helpers begin */\n/* ectt:user-region: user-helpers end */"
    text = harness_path.read_text(encoding="utf-8")
    assert slot in text
    kept = text.replace(
        slot,
        "/* ectt:user-region: user-helpers begin */\nstatic int my_helper(void) { return 7; }\n"
        "/* ectt:user-region: user-helpers end */",
    )
    harness_path.write_text(kept, encoding="utf-8")
    code, stdout, _ = _run(_args(model_path, out_root))
    assert code == EXIT_SUCCESS
    assert json.loads(stdout)["harness_regenerated"] is True
    assert harness_path.read_text(encoding="utf-8") == kept


def test_invalid_stub_spec_is_a_named_tool_error(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-CIC-030 - malformed --stubs JSON is refused with a reason."""
    code, _, stderr = _run(_args(model_path, tmp_path / "out", "--stubs", "{not json"))
    assert code == EXIT_TOOL_ERROR
    assert "invalid_json" in stderr


def test_missing_required_argument_is_a_usage_error(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-CIC-030 - a missing --output exits with the usage code."""
    code, _, _ = _run(["generate-harness", "--analysis", str(model_path), "--unit", "uut.c"])
    assert code == EXIT_USAGE


def test_headers_are_included_by_the_stub_file(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-STB-020 - --headers names the user header the stubbed types come from."""
    out_root = tmp_path / "out"
    code, _, _ = _run(_args(model_path, out_root, "--stubs", STUB_SPEC, "--headers", '["types.h"]'))
    assert code == EXIT_SUCCESS
    assert '#include "types.h"' in (out_root / "uut" / "stubs.c").read_text(encoding="utf-8")


def test_a_stub_parameter_pair_must_have_exactly_two_strings(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-CIC-030 - [type, name, extra] is malformed, not silently accepted."""
    spec = json.dumps([{"name": "ext_fn", "return_type": "int", "parameters": [["int", "x", "extra"]]}])
    code, _, stderr = _run(_args(model_path, tmp_path / "out", "--stubs", spec))
    assert code == EXIT_TOOL_ERROR
    assert "invalid_stub_spec" in stderr


def test_the_summary_is_one_deterministic_json_document(model_path: Path, tmp_path: Path) -> None:
    """verifies: TOOL-CIC-030 - the summary keys are sorted, so output is byte-stable."""
    code, stdout, _ = _run(_args(model_path, tmp_path / "out", "--stubs", STUB_SPEC))
    assert code == EXIT_SUCCESS
    assert stdout == json.dumps(json.loads(stdout), sort_keys=True, indent=1) + "\n"


def test_an_external_callee_without_a_signature_is_reported_unstubbed(tmp_path: Path) -> None:
    """verifies: TOOL-STB-010 - an external with no supplied signature is listed, never guessed."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "uut.c").write_text(
        "int ext_a(int x);\nint ext_b(int x);\nint uut_sum(int a) { return ext_a(a) + ext_b(a); }\n",
        encoding="utf-8",
    )
    fe = ClangFrontend()
    tu = fe.parse(src_dir / "uut.c", args=["-std=c99"], working_directory=src_dir)
    unit = extract_interfaces(tu, working_directory=src_dir)
    model = assemble_analysis_model([unit], clock=FixedClock("2026-12-05T00:00:00Z"), source_root=src_dir)
    model_file = tmp_path / "analysis" / "model.json"
    model_file.parent.mkdir()
    model_file.write_text(json.dumps(model.to_dict()), encoding="utf-8")
    spec = json.dumps([{"name": "ext_a", "return_type": "int", "parameters": [["int", "x"]]}])
    code, stdout, _ = _run(_args(model_file, tmp_path / "out", "--stubs", spec))
    assert code == EXIT_SUCCESS
    summary = json.loads(stdout)
    assert summary["stubbed"] == ["ext_a"]
    assert summary["unstubbed"] == ["ext_b"]


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("cancelled", [False, True])
def test_second_artifact_write_rolls_back(
    model_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    existing: bool, cancelled: bool,
) -> None:
    """verifies: TOOL-HAR-040 - a failed or cancelled second write leaves the output as it was
    (root setup markers may remain)."""
    import os

    from ectt.core.errors import CancelledError
    output = tmp_path / "transaction-out"
    if existing:
        assert _run(_args(model_path, output))[0] == EXIT_SUCCESS
        harness = output / "uut" / "harness.c"
        harness.write_bytes(harness.read_bytes().replace(b"\n", b"\r\n"))
        (output / "unrelated.txt").write_bytes(b"untouched")
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    real_replace = os.replace
    injected = []
    def replace(src, dst, *args, **kwargs):
        if Path(dst).name == "stubs.c":
            injected.append(str(dst))
            if cancelled:
                raise CancelledError("injected second-write cancellation")
            raise OSError("injected second-write failure")
        return real_replace(src, dst, *args, **kwargs)
    monkeypatch.setattr(os, "replace", replace)
    code, stdout, stderr = _run(_args(model_path, output, "--stubs", STUB_SPEC))
    assert len(injected) == 1
    assert code == EXIT_TOOL_ERROR and not stdout and "injected second-write" in stderr
    after = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    if existing:
        assert after == before
    else:
        assert {p.as_posix() for p in after} == {".ectt-marker", ".gitignore"}
        assert not (output / "uut").exists()
