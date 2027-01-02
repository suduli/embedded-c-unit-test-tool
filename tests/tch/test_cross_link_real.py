# implements: TOOL-TGT-010
"""A generated harness links into a Cortex-M image with the real GNU toolchain (#72).

Linked only: nothing runs on a target or an emulator. Skips without the
compiler unless ``ECTT_REQUIRE_CROSS`` is set, like the compile-only test.
"""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from ectt.bld.crosslink import cortex_m_link_command, write_cortex_m_support
from ectt.tch.cross import shipped_cross_configs
from tests.tch.test_cross_compile_real import _generate

_MAIN = """\
void target_write(const char *text) { (void)text; }
volatile int seeded = 7; /* gives the image a .data section */
int main(void) { return 0; }
"""


def _config():
    return next(c for c in shipped_cross_configs() if c.name == "arm-none-eabi-gcc")


def _assert_loadable(addresses: dict[str, int], text: bytes) -> None:
    """The reset vectors point at the stack top and the handler, and .data is stored in flash."""
    assert addresses["vectors"] == 0
    stack, reset = struct.unpack_from("<II", text)
    assert stack == addresses["_estack"]
    assert reset == addresses["Reset_Handler"] | 1  # bit 0 selects Thumb state
    assert addresses["_edata"] > addresses["_sdata"]
    assert addresses["_sidata"] < 256 * 1024


def test_the_command_names_the_script_and_the_cpu(tmp_path: Path) -> None:
    startup, script = write_cortex_m_support(tmp_path)
    command = cortex_m_link_command(
        _config(), [tmp_path / "a.c"], startup=startup, script=script, output=tmp_path / "a.elf"
    )
    assert command[0] == "arm-none-eabi-gcc"
    assert "-mcpu=cortex-m3" in command
    assert command[command.index("-T") + 1] == str(script)


def test_the_generated_harness_links(tmp_path: Path) -> None:
    if shutil.which("arm-none-eabi-gcc") is None:
        if os.environ.get("ECTT_REQUIRE_CROSS"):
            pytest.fail("arm-none-eabi-gcc is required but not installed")
        pytest.skip("arm-none-eabi-gcc is not installed")
    sources = _generate(tmp_path)
    main = tmp_path / "main.c"
    main.write_text(_MAIN, encoding="utf-8")
    startup, script = write_cortex_m_support(tmp_path)
    image = tmp_path / "harness.elf"
    command = cortex_m_link_command(
        _config(), [*sources, main], startup=startup, script=script, output=image
    )
    built = subprocess.run(command, capture_output=True, text=True, check=False)
    assert built.returncode == 0, built.stderr

    symbols = subprocess.run(["arm-none-eabi-nm", str(image)], capture_output=True, text=True, check=True).stdout
    addresses = {f[-1]: int(f[0], 16) for f in (line.split() for line in symbols.splitlines()) if len(f) == 3}
    text = tmp_path / "text.bin"
    subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "-j", ".text", str(image), str(text)], check=True)
    _assert_loadable(addresses, text.read_bytes())
