"""Write the drivers for unit.c; CBMC is then run on them by hand (see README.md)."""

import os
import sys
from pathlib import Path

from ectt.ana import frontend, persist
from ectt.ana.sysincludes import probe_system_include_dirs
from ectt.atg.cbmc import build_driver
from ectt.core.determinism import FixedClock
from ectt.gen.stubs import FunctionSignature

HERE = Path(__file__).resolve().parent
STUBS = (
    FunctionSignature("sensor_read", "int", (("int", "channel"),)),
    FunctionSignature("log_value", "void", (("int", "v"),)),
)
FUNCTIONS = ("classify", "spin", "scale")


def sample_model():
    previous = Path.cwd()
    os.chdir(HERE)
    try:
        unit = frontend.parse("unit.c", working_directory=HERE, system_include_dirs=probe_system_include_dirs("gcc"))
        return persist.assemble_analysis_model([unit], clock=FixedClock("2026-12-11T00:00:00+00:00"), source_root=HERE)
    finally:
        os.chdir(previous)


if __name__ == "__main__":
    model = sample_model()
    for name in FUNCTIONS:
        driver = build_driver(model, unit_path="unit.c", function=name, stubs=STUBS)
        (Path(sys.argv[1]) / f"{name}.driver.c").write_text(driver.text, encoding="utf-8", newline="\n")
