# WP-ANA — System headers in analysis (<stdint.h>, <stdbool.h>, <stddef.h>)

Lane A, overnight 2026-12-04/05 · branch `glm-night/20261204-a` · item A1.
Package `ectt.ana` (plus the `headers=` path used by `ectt.gen`, unchanged).

## Problem reproduced

The host libclang ships without the compiler's builtin headers. A unit that
includes a standard header fails to parse:

    fatal 'stdint.h' file not found        (status: failed)

## Method

- `ectt.ana.sysincludes.probe_system_include_dirs(compiler, runner=...)` runs
  `<compiler> -std=c99 -E -v -x c - -o <null>` and reads the
  `#include <...> search starts here:` block up to `End of search list.`
- The runner is injectable. Tests use the verbatim output of the local
  `gcc:14` image (GCC 14.4.0), stored as
  `tests/ana/fixtures/gcc14_E_v_include_search.txt`. Only directory paths are
  recorded; no compiler header is copied into the repository.
- `ClangFrontend.parse(..., system_include_dirs=...)` (and the module-level
  `parse`) appends `-isystem <dir>` for each directory, in probe order.
- A probe that cannot be run or read is a named `SystemIncludeProbeError`:
  `system_include_probe_failed`, `system_include_compiler_not_found`,
  `system_include_marker_missing`, `system_include_list_empty`,
  `system_include_line_malformed`. Nothing is guessed.

## Verification

- Tests: `tests/ana/test_sysincludes.py` (9 tests: happy path on the real
  fixture, argv check, and seven error cases).
- One-off check outside the repository: the GCC 14 header tree was copied into
  a scratch directory and the reproduction unit (`stdint.h`, `stdbool.h`,
  `stddef.h`) was parsed with the probed directories. Status `parsed`, no
  diagnostics. The same unit without the directories stays `failed`.

## Not checked

- Non-GCC compilers (clang, cross toolchains) are not probed; the probe
  accepts whatever compiler is passed and expects GCC-style `-v` output.
- The probe runs on the host by default. Docker is not used by these tests.
