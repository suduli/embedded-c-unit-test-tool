"""Restrictively-licensed optional components stay separable (WP-PKG-08).

Verifies: TOOL-LIC-070.

PySide6 (LGPL) is the one optional component with a restrictive licence. A build
without it must keep every non-window feature. The checks run with its import
blocked, so they mean the same whether or not it is installed.
"""

from __future__ import annotations

import ast
import pathlib
import subprocess
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "ectt"
OPTIONAL = "PySide6"

_BLOCK = f"""
import sys

class Block:
    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] == {OPTIONAL!r}:
            raise ModuleNotFoundError(f"blocked: {{name}}", name=name)

sys.meta_path.insert(0, Block())
sys.path[:0] = [{str(ROOT / "src")!r}, {str(ROOT)!r}, {str(ROOT / "tools")!r}]
"""


def _without_optional(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", _BLOCK + code],
        check=False, capture_output=True, text=True, timeout=240, cwd=ROOT,
    )


def test_optional_component_is_imported_only_by_the_window() -> None:
    """verifies: TOOL-LIC-070"""
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        if path.relative_to(SRC).parts[0] == "gui":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
                if node.module == "ectt":
                    names += [f"ectt.{alias.name}" for alias in node.names]
            else:
                continue
            offenders.extend(
                f"{path.relative_to(ROOT).as_posix()}:{node.lineno}: {name}"
                for name in names
                if name.split(".")[0] == OPTIONAL or name.split(".")[:2] == ["ectt", "gui"]
            )
    assert offenders == []


def test_optional_component_is_not_a_core_dependency() -> None:
    """verifies: TOOL-LIC-070"""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert not [d for d in project["dependencies"] if d.lower().startswith(OPTIONAL.lower())]
    assert any(d.startswith(OPTIONAL) for d in project["optional-dependencies"]["gui"])


def test_every_module_outside_the_window_imports_without_it() -> None:
    """verifies: TOOL-LIC-070"""
    result = _without_optional(
        """
import importlib, pkgutil, ectt
names = [m.name for m in pkgutil.walk_packages(ectt.__path__, "ectt.")
         if not m.name.startswith("ectt.gui") and not m.name.endswith("__main__")]
for name in names:
    importlib.import_module(name)
print(len(names))
"""
    )
    assert result.returncode == 0, result.stderr
    assert int(result.stdout) > 100


def test_analysis_and_report_chain_works_without_it(tmp_path: pathlib.Path) -> None:
    """verifies: TOOL-LIC-070"""
    result = _without_optional(
        f"""
from tests.e2e import run_chain
code = run_chain.main(["--out", {str(tmp_path)!r}])
assert {OPTIONAL!r} not in sys.modules
sys.exit(code)
"""
    )
    assert result.returncode == 0, result.stderr
    expected = ROOT / "tests" / "e2e" / "expected" / "analysis.json"
    assert (tmp_path / "analysis.json").read_bytes() == expected.read_bytes()


def test_the_window_says_how_to_add_it() -> None:
    """verifies: TOOL-LIC-070"""
    result = _without_optional("from ectt.gui.__main__ import main\nsys.exit(main())")
    assert result.returncode == 1
    assert 'pip install "ectt[gui]"' in result.stderr
    assert "Traceback" not in result.stderr
