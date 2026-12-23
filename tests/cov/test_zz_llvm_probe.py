"""Temporary probe for issue #506: print what llvm-cov really exports. Not for merging."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

C = """\
int three(int a, int b, int c) { if (a && (b || c)) return 1; return 0; }
int value(int a, int b) { return a && b; }
int seven(int a,int b,int c,int d,int e,int f,int g) { if (a||b||c||d||e||f||g) return 1; return 0; }
int main(void) { three(1,1,0); three(0,1,0); value(1,1); seven(1,0,0,0,0,0,0); return 0; }
"""


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("clang") is None, reason="probe needs Linux clang")
def test_probe(tmp_path: Path) -> None:
    (tmp_path / "p.c").write_text(C)
    version = subprocess.run(["clang", "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    major = version.split("version ")[1].split(".")[0]
    found = {t: shutil.which(f"{t}-{major}") or shutil.which(t) for t in ("llvm-profdata", "llvm-cov")}
    out = [version, str(found)]
    for command in (
        ["clang", "-O0", "-fprofile-instr-generate", "-fcoverage-mapping", "-fcoverage-mcdc", "p.c", "-o", "p"],
        ["./p"],
        [found["llvm-profdata"], "merge", "-sparse", "p.profraw", "-o", "p.profdata"],
        [found["llvm-cov"], "export", "-format=text", "p", "-instr-profile=p.profdata"],
    ):
        done = subprocess.run(command, capture_output=True, text=True, cwd=tmp_path,
                              env={**os.environ, "LLVM_PROFILE_FILE": "p.profraw"})
        out += [f"$ {command[0]} -> {done.returncode}", done.stdout, done.stderr]
    pytest.fail("LLVMPROBE\n" + "\n".join(out))
