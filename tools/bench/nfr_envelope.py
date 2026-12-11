"""Measure the WP-CORE-05 envelope: TOOL-NFR-030, 050 and 150.

Reports numbers; it does not pass or fail. The thresholds of NFR-030 and
NFR-150 are provisional until post-pilot calibration (decision D-04).

    python tools/bench/nfr_envelope.py                # full scale, a few minutes
    python tools/bench/nfr_envelope.py --units 5 --cases 100 --lines 100

What is measured:

* environment: parse one translation unit of ``--lines`` lines, assemble the
  analysis model and write its harness (no compile, no link);
* scale: the same analysis over ``--units`` translation units, then write and
  read back ``--cases`` test cases spread over one ``.tests`` file per unit;
* memory: peak resident size of this process.

Not measured: TOOL-NFR-040 (re-running a compiled suite), which needs a build
port that the tool does not ship yet.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from ectt.ana import frontend, persist
from ectt.core.determinism import FixedClock
from ectt.core.fs import OutputRoot
from ectt.gen.harness_run import write_harness_and_stubs
from ectt.tcm import datacases as dc

_CLOCK = "2026-01-01T00:00:00+00:00"
#: Lines produced per generated function (see ``_source``).
_LINES_PER_FUNCTION = 10


def _function(name: str) -> str:
    return (
        f"int {name}(int a, int b)\n"
        "{\n"
        "    int r = 0;\n"
        "    if (a > 0 && b > 0) {\n"
        "        r = a + b;\n"
        "    } else {\n"
        "        r = a - b;\n"
        "    }\n"
        "    return r;\n"
        "}\n"
    )


def _source(unit: int, lines: int) -> str:
    count = max(1, lines // _LINES_PER_FUNCTION)
    return "".join(_function(f"u{unit}_f{index}") for index in range(count))


def _analyse(directory: Path, names: list[str]) -> Any:
    previous = Path.cwd()
    os.chdir(directory)
    try:
        units = [frontend.parse(name, working_directory=directory) for name in names]
        return persist.assemble_analysis_model(units, clock=FixedClock(_CLOCK), source_root=directory)
    finally:
        os.chdir(previous)


def _write_units(directory: Path, count: int, lines: int) -> list[str]:
    names = [f"u{index}.c" for index in range(count)]
    for index, name in enumerate(names):
        (directory / name).write_text(_source(index, lines), encoding="utf-8", newline="\n")
    return names


def measure_environment(work: Path, lines: int) -> float:
    source = work / "env-src"
    source.mkdir()
    names = _write_units(source, 1, lines)
    started = time.perf_counter()
    model = _analyse(source, names)
    output = OutputRoot(work / "env-out", source_roots=[source])
    write_harness_and_stubs(model, unit_path=names[0], output=output)
    return time.perf_counter() - started


def _case(case_id: str, unit: int) -> dc.DataDrivenTestCase:
    return dc.refresh_digest(
        dc.DataDrivenTestCase(
            case_id=case_id,
            unit=f"u{unit}",
            function=f"u{unit}_f0",
            inputs=dc.TestCaseInputs(parameters={"a": "1", "b": "2"}),
            expected=dc.TestCaseExpected(return_value="3"),
            stubs=(),
        )
    )


def measure_scale(work: Path, units: int, cases: int, lines: int) -> dict[str, float]:
    source = work / "scale-src"
    source.mkdir()
    names = _write_units(source, units, lines)
    started = time.perf_counter()
    _analyse(source, names)
    analysed = time.perf_counter()

    tests = work / "tests"
    tests.mkdir()
    for unit in range(units):
        mine = tuple(_case(f"tc-{number:06d}", unit) for number in range(unit, cases, units))
        if mine:
            dc.save_test_cases_file(dc.TestCasesFile(schema_version=1, cases=mine), tests / f"u{unit}.tests")
    written = time.perf_counter()

    read = sum(len(dc.load_test_cases_file(path).cases) for path in sorted(tests.glob("*.tests")))
    if read != cases:
        raise RuntimeError(f"wrote {cases} test cases but read back {read}")
    return {
        "analyse_seconds": analysed - started,
        "write_cases_seconds": written - analysed,
        "read_cases_seconds": time.perf_counter() - written,
    }


def peak_memory_mib() -> float:
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "PeakWorkingSetSize",
                    "WorkingSetSize",
                    "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage",
                    "PagefileUsage",
                    "PeakPagefileUsage",
                )
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not kernel.K32GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return counters.PeakWorkingSetSize / 2**20
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 2**20 if sys.platform == "darwin" else peak / 2**10


def measure(units: int, cases: int, lines: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        environment = measure_environment(work, lines)
        scale = measure_scale(work, units, cases, lines)
    return {
        "platform": f"{platform.system()} {platform.release()}",
        "processor_count": os.cpu_count(),
        "python": platform.python_version(),
        "size": {"units": units, "test_cases": cases, "lines_per_unit": lines},
        "environment_one_unit_seconds": round(environment, 2),
        "scale": {key: round(value, 2) for key, value in scale.items()},
        "peak_memory_mib": round(peak_memory_mib(), 1),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--units", type=int, default=500)
    parser.add_argument("--cases", type=int, default=10_000)
    parser.add_argument("--lines", type=int, default=1000)
    args = parser.parse_args(argv)
    print(json.dumps(measure(args.units, args.cases, args.lines), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
