# Licensing

ECTT is released under Apache-2.0 (`LICENSE`). The parts of generated files that come from ECTT are MIT-0, and ECTT
claims no rights over your code or your test data (`LICENSEES`, "Generated files").

## External tools stay separate processes

Strong-copyleft tools are never linked into ECTT or shipped with it. ECTT starts the one already installed on your
machine as its own process and exchanges files and text with it, so the licence boundary is the process boundary
(TOOL-LIC-020).

| Tool | Licence of the tool | How ECTT uses it |
| --- | --- | --- |
| GCC, gcov | GPL-3.0 (runtime library with an exception) | run to build tests and to read coverage |
| GDB | GPL-3.0 | run to debug a failing test |
| QEMU | GPL-2.0 | named in a simulator launch plan |
| OpenOCD | GPL-2.0 | named in a probe launch plan |
| CBMC | BSD-4-Clause | run to generate test inputs |

`libclang` (Apache-2.0 with the LLVM exception) and PySide6 (LGPL-3.0, used through dynamic loading only) are Python
dependencies, not separate processes. The window shows PDF reports with PySide6's QtPdf module, which Qt offers
under LGPL-3.0 as well. Qt modules that are GPL-only must not be imported
(`tests/core/test_gui_banned_imports.py`).

A GCC plugin or a binding to GDB's library would break this boundary and is not acceptable.

## The check

`tools/licence_check.py` fails when a dependency's licence is not on the allow list; GPL, AGPL, EPL, SSPL and
non-commercial licences cannot be allowed even by an override in `tools/licence-allow.toml`. CI runs it twice:

```
python tools/licence_check.py                       # everything installed, development tools included
python tools/licence_check.py --wheel build/wheel   # only what the built package brings with it
```

The second reads the requirements from the wheel, follows them through the installed packages (every extra except
`dev`), and also fails when a requirement is not installed, because its licence cannot then be read. Platform markers
are read for the machine it runs on, which is why it runs on both Linux and Windows.
