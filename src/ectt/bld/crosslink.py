# implements: TOOL-TGT-010
"""Link a Cortex-M target image from harness sources (issue #72, WP-BLD-03).

Ships the smallest start-up code and linker script that give a loadable image:
a vector table, ``.data`` copy, ``.bss`` clear, then ``main``. The memory map
(256 KiB flash at 0, 64 KiB RAM at 0x20000000) suits common QEMU Cortex-M3
boards; a real part needs its own script. Nothing here runs the image.

No C library is linked, so the sources must bring what they call.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ectt.tch.config import CompilerConfig

__all__ = ["cortex_m_link_command", "write_cortex_m_support"]

_STARTUP = """\
extern unsigned long _estack, _sidata, _sdata, _edata, _sbss, _ebss;
int main(void);

void Reset_Handler(void)
{
    unsigned long *from = &_sidata;
    unsigned long *to;
    for (to = &_sdata; to < &_edata; ) { *to++ = *from++; }
    for (to = &_sbss; to < &_ebss; ) { *to++ = 0; }
    (void)main();
    for (;;) {}
}

static void Default_Handler(void) { for (;;) {} }

__attribute__((section(".isr_vector"), used))
static void (*const vectors[])(void) = {
    (void (*)(void))&_estack, Reset_Handler, Default_Handler, Default_Handler
};
"""

_LINKER_SCRIPT = """\
ENTRY(Reset_Handler)
MEMORY
{
    FLASH (rx) : ORIGIN = 0x00000000, LENGTH = 256K
    RAM (rwx)  : ORIGIN = 0x20000000, LENGTH = 64K
}
_estack = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS
{
    .text : { KEEP(*(.isr_vector)) *(.text*) *(.rodata*) *(.ARM.*) . = ALIGN(4); } > FLASH
    .data : { . = ALIGN(4); _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT> FLASH
    _sidata = LOADADDR(.data);
    .bss (NOLOAD) : { . = ALIGN(4); _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; } > RAM
}
"""


def write_cortex_m_support(directory: Path) -> tuple[Path, Path]:
    """Write the start-up source and linker script; return ``(startup, script)``."""
    startup = directory / "ectt_startup_cortex_m.c"
    script = directory / "ectt_cortex_m.ld"
    startup.write_text(_STARTUP, encoding="utf-8", newline="\n")
    script.write_text(_LINKER_SCRIPT, encoding="utf-8", newline="\n")
    return startup, script


def cortex_m_link_command(
    config: CompilerConfig, sources: Sequence[Path], *, startup: Path, script: Path, output: Path,
    cpu: str = "cortex-m3",
) -> tuple[str, ...]:
    """The one command that compiles ``sources`` and links the image ``output``."""
    return (
        config.invocation.executable,
        *config.debug_flags,
        *config.optimization_flags.get("none", ()),
        f"-mcpu={cpu}",
        "-mthumb",
        "-ffreestanding",
        "-nostdlib",
        "-T",
        str(script),
        *(str(source) for source in sources),
        str(startup),
        config.invocation.output_flag,
        str(output),
        "-lgcc",
    )
