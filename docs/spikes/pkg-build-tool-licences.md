# Packaging build tool: licences and open points (#12, #169, #177)

2026-12-24. Nothing was installed, built or run for this note.

## Owner decision needed

Neither candidate was installed, because the project's package rule (no GPL or AGPL Python
packages) does not say that build tools are exempt.

| Tool, version read | Licence | Read from |
|---|---|---|
| PyInstaller 6.22.3 | GPL-2.0-or-later with a bootloader exception; run-time hooks Apache-2.0 | `COPYING.txt` at tag `v6.22.3` |
| pyinstaller-hooks-contrib 2026.11 | classifiers list Apache and GPLv2 | PyPI metadata |
| Nuitka 4.4.4 | AGPL-3.0, with a Runtime Library Exception for compiled output | `LICENSE.txt` and `LICENSE-RUNTIME.txt` at tag `4.4.4`, PyPI metadata |

The conflict to settle: `design/SDD-005-external-integration.md` lists PyInstaller as
`ADOPT-OPTIONAL`, build-time, and the recommended packaging default is a PyInstaller ZIP, while the
package rule forbids GPL Python packages. TOOL-LIC-020 speaks of linking into the tool, not of
build tools. The earlier spike (`spikes/spike-03-packaging`) used PyInstaller 6.10.0.

The question: may a GPL build tool with an output exception be installed to make releases? If yes,
for PyInstaller only, or for Nuitka too?

## State of the spike comparison

Nuitka was not added to the comparison: no size, start time or launch result exists for it.

## Found while writing `tools/release/build.ps1`

- **The window cannot run operations from a frozen build.** `src/ectt/gui/commandline.py` starts
  `sys.executable -m ectt.cli`. In a PyInstaller build `sys.executable` is the window's own program,
  which does not take `-m`. Product code must change before the archive is usable.
  `src/ectt/core/determinism.py` also restarts `sys.executable` and needs the same check.
- `pyproject.toml` package data lists `ectt.ana.schema` only. `ectt/rep/schema` is read at run time
  by `ectt.mig.formats`, so a non-editable install would leave it out (inferred from the file; no
  wheel was built). This would also affect the CI image.
- The archive has no SBOM and no third-party licence texts. PySide6 (LGPL) needs its notices before
  any release (ADR-001).
- The ZIP is not byte-reproducible (file timestamps).

## Still needs a person

A clean Windows machine with default endpoint protection (TOOL-INS-120).
