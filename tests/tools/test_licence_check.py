# verifies: TOOL-LIC-060
"""The dependency licence guard."""

from __future__ import annotations

import importlib
import json
import shutil
import zipfile
from functools import partial
from importlib.metadata import distributions
from pathlib import Path

import licence_check
import pytest
from licence_check import ALLOWED, DENIED, UNKNOWN, judge_expression, main

GPL_CLASSIFIER = "License :: OSI Approved :: GNU General Public License v3 (GPLv3)"


@pytest.mark.parametrize(
    ("expression", "verdict"),
    [
        ("MIT", ALLOWED),
        ("Apache License 2.0", ALLOWED),
        ("LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only", ALLOWED),
        ("MIT and Apache-2.0", ALLOWED),
        ("MIT AND GPL-3.0-only", DENIED),
        ("MIT OR GPL-3.0-only AND GPL-2.0-only", ALLOWED),  # AND binds tighter
        ("(MIT OR GPL-3.0-only) AND GPL-2.0-only", DENIED),
        ("Apache-2.0 WITH LLVM-exception", ALLOWED),
        ("GPL-2.0-only WITH Classpath-exception-2.0", DENIED),
        ("AGPL-3.0-or-later", DENIED),
        ("GPL-2.0+", DENIED),
        ("EPL-2.0", DENIED),
        ("CC-BY-NC-4.0", DENIED),
        ("GPL v3", DENIED),
        ("GNU Lesser General Public License v2 (LGPLv2)", UNKNOWN),
        ("Proprietary", UNKNOWN),
        ("MIT AND Proprietary", UNKNOWN),
        ("MIT OR", UNKNOWN),
        ("(MIT", UNKNOWN),
        ("MIT WITH", UNKNOWN),
        ("MIT WITH Commons-Clause", UNKNOWN),
        ("MIT Apache-2.0", UNKNOWN),
        ("", UNKNOWN),
    ],
)
def test_expressions(expression: str, verdict: int) -> None:
    assert judge_expression(expression) == verdict


def _install(root: Path, name: str, *headers: str, version: str = "1.2.3") -> None:
    folder = root / f"{name}-{version}.dist-info"
    folder.mkdir()
    lines = ["Metadata-Version: 2.1", f"Name: {name}", f"Version: {version}", *headers]
    (folder / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")
    importlib.invalidate_caches()  # the finder caches a folder by time stamp, which two installs can share


def _allow(root: Path, name: str, version: str) -> list[str]:
    path = root / "allow.toml"
    path.write_text(
        f'[[allow]]\nname = "{name}"\nversion = "{version}"\nlicence = "x"\n'
        'reason = "y"\nreviewer = "z"\ndate = 2026-01-31\n',
        encoding="utf-8",
    )
    return ["--allow-file", str(path)]


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A site folder that is the only place distributions are found."""
    folder = tmp_path / "site"
    folder.mkdir()
    monkeypatch.setattr(licence_check, "distributions", partial(distributions, path=[str(folder)]))
    return folder


def test_gpl_distribution_fails(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _install(site, "fine", "License: MIT")
    assert main([]) == 0
    assert "1 distributions" in capsys.readouterr().out
    _install(site, "copyleft", f"Classifier: {GPL_CLASSIFIER}")
    assert main([]) == 1
    out = capsys.readouterr().out
    assert "copyleft" in out and "denied" in out and "fine" not in out


def test_classifier_fallback_and_project_skipped(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mit = "Classifier: License :: OSI Approved :: MIT License"
    _install(site, "whole-text", f"License: {'long ' * 30}", "Classifier: License :: OSI Approved", mit)
    _install(site, "two", mit, f"Classifier: {GPL_CLASSIFIER}")
    _install(site, "bare", "Classifier: License :: OSI Approved")
    _install(site, "ectt")
    assert main(["--json"]) == 1
    verdicts = {r["name"]: r["status"] for r in json.loads(capsys.readouterr().out)}
    assert verdicts == {"whole-text": "allowed", "two": "denied", "bare": "unknown"}


@pytest.mark.parametrize(
    ("name", "version", "code"),
    [("Odd.Pkg", "1.2.3", 0), ("odd-pkg", "1.2.*", 0), ("odd-pkg", "1.2.4", 1), ("odd-pkg", "1.20.*", 1)],
)
def test_override(site: Path, tmp_path: Path, name: str, version: str, code: int) -> None:
    _install(site, "odd_pkg")
    assert main(_allow(tmp_path, name, version)) == code


@pytest.mark.parametrize("header", ["License-Expression: GPL-3.0-only", f"Classifier: {GPL_CLASSIFIER}"])
def test_override_cannot_rescue_gpl(site: Path, tmp_path: Path, header: str) -> None:
    _install(site, "copyleft", header)
    assert main(_allow(tmp_path, "copyleft", "1.2.3")) == 1


@pytest.mark.parametrize(
    "text",
    ["not toml [", 'allow = "x"', '[[allow]]\nname = "a"\n', None],
)
def test_bad_allow_file(tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str | None) -> None:
    path = tmp_path / "allow.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert main(["--allow-file", str(path)]) == 2
    assert "bad allow file" in capsys.readouterr().err


def test_the_shipped_allow_file_rescues_only_the_setuptools_of_python(site: Path) -> None:
    entries = licence_check.load_allow(Path(licence_check.__file__).with_name("licence-allow.toml"))
    assert [(entry.name, entry.version) for entry in entries] == [("setuptools", "79.0.*")]


def _wheel(folder: Path, *requires: str) -> Path:
    path = folder / "ectt-0.1.0-py3-none-any.whl"
    metadata = "".join(f"Requires-Dist: {line}\n" for line in requires)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ectt-0.1.0.dist-info/METADATA", f"Metadata-Version: 2.1\nName: ectt\nProvides-Extra: gui\nProvides-Extra: dev\n{metadata}")
    return path


def test_the_wheel_check_follows_what_the_wheel_brings_with_it(
    site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A copyleft package two steps down, or behind a shipped extra, fails; one only for development does not count."""
    _install(site, "direct", "License: MIT", 'Requires-Dist: deep>=1; python_version >= "3"')
    _install(site, "deep", "License: MIT")
    _install(site, "window", "License: MIT")
    _install(site, "unrelated", f"Classifier: {GPL_CLASSIFIER}")
    wheel = _wheel(tmp_path, "direct>=1", 'window; extra == "gui"', 'unrelated; extra == "dev"')

    assert main(["--wheel", str(wheel)]) == 0
    assert "3 distributions" in capsys.readouterr().out
    assert main(["--wheel", str(tmp_path)]) == 0  # the folder the wheel was built into

    shutil.rmtree(site / "deep-1.2.3.dist-info")
    _install(site, "deep", f"Classifier: {GPL_CLASSIFIER}")
    capsys.readouterr()
    assert main(["--wheel", str(wheel)]) == 1
    assert "deep" in capsys.readouterr().out


def test_a_requirement_of_the_wheel_that_is_not_installed_fails(
    site: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--wheel", str(_wheel(tmp_path, "nowhere"))]) == 1
    assert "missing" in capsys.readouterr().out
    assert main(["--wheel", str(_wheel(tmp_path, 'elsewhere; sys_platform == "no-such-system"'))]) == 0


def test_a_wheel_that_cannot_be_read_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--wheel", str(tmp_path)]) == 2
    broken = tmp_path / "ectt-0.1.0-py3-none-any.whl"
    broken.write_bytes(b"not a zip")
    assert main(["--wheel", str(broken)]) == 2
    assert "bad wheel" in capsys.readouterr().err
