# Verification Analysis Note — WP-EXT-02 (Hardware Execution and Flashing via Debug Probe)

RECON: PLAN-001 §5.4 records no package-specific exit criterion for WP-EXT-02. The
acceptance criteria below are derived from the SRS-001 requirements owned by this work
package: TOOL-TGT-030 (M, P3, T) and TOOL-TGT-040 (M, P3, T).

## Acceptance criteria

- AC-1 (falsifiable, from TOOL-TGT-030): debug-probe execution is planned from a
  declarative frozen probe descriptor (documented probe families: OpenOCD, pyOCD,
  J-Link) — the composed plan carries the probe command, the target and the harness
  path, deterministically; an unknown probe family or blank target is a named error.
- AC-2 (falsifiable, from TOOL-TGT-040): flashing is planned through the same
  descriptors with the documented flashing-tool support — OpenOCD, pyOCD and J-Link
  each get a concrete flash command composition; a harness path is required.

**Honest limits (why this lands as PARTIAL):** composing the plans and validating
them against the documented tools is the verified core; executing real probes against
physical hardware is outside this environment and is recorded as pending a
runtime-evidence run.

## Requirement trace

| Requirement ID | Summary Statement | Implementation Reference | Analysis Argument & Verification Evidence |
|---|---|---|---|
| **TOOL-TGT-030** | The tool shall execute the test harness on physical target hardware via a debug probe. | `src/ectt/ext/probe.py` (`ProbeDescriptor`, `plan_probe_run`, `ProbePlan`, `UnknownProbeError`), re-exported by `src/ectt/ext/__init__.py` | **Guarantee:** probe execution is planned from declarative frozen descriptors for the documented probe families (OpenOCD, pyOCD, J-Link) — the plan carries the composed run command, target and harness path, deterministically serialisable; unknown families, templates without `{target}`/`{harness}` slots and blank targets/harnesses are named errors.<br><br>**This is why WP-EXT-02 lands as PARTIAL:** plan composition is verified here; executing against physical hardware with real probes is outside this environment and is recorded as pending a runtime-evidence run.<br><br>**Test evidence:** `tests/ext/test_probe.py` — `test_probe_run_plan_composed`, `test_unknown_probe_family_is_named_error`, `test_blank_target_or_harness_are_named_errors`, `test_template_without_slots_is_named_error`, `test_descriptors_are_frozen_and_deterministic`. |
| **TOOL-TGT-040** | The tool shall support flashing target hardware via OpenOCD, pyOCD, and J-Link. | `src/ectt/ext/probe.py` (`plan_flash`, `openocd_descriptor`, `pyocd_descriptor`, `jlink_descriptor`, `PROBE_FAMILIES`) | **Guarantee:** all three documented flashing tools have concrete flash command compositions — OpenOCD (`program <harness> verify reset exit`), pyOCD (`pyocd flash --target <target> <harness>`), J-Link (`-device <device> -if swd` with command file) — each carrying target and harness from the plan inputs; blank target or harness refuses the plan with a named error.<br><br>**Test evidence:** `tests/ext/test_probe.py` — `test_documented_flashing_tools_have_descriptors`, `test_flash_plan_composed_for_each_tool` (7 tests total, green in the WP-EXT-02 gate run: 797 passed, 4 skipped). |

## Human checklist: real debug probe (#78)

Not yet done by anyone. Needs a board, a probe and at least one of OpenOCD, pyOCD or J-Link.

**Prerequisites.** The link step (`ectt.bld.crosslink`, PR 525) on your checkout, and
`arm-none-eabi-gcc`. Here all tests run in one program (on the host each has its own process), and
only the settings of `ectt`'s stubs are reset between them. So take a unit that changes no `static`
or global variable of its own, with cases that set no globals and stubs you have not edited. Expect
only integer values: a `float` or `double` expectation does not build here (its message is printed
with `snprintf`, which the define below leaves undeclared), and code that copies a large struct or
array can make the compiler call `memcpy` or `memset`, which are not linked. Generate a harness with
tests in it. Then:

- write `target.h`, so the harness does not use `stdio`:

  ```c
  void target_write(const char *text);
  #define ECTT_STREAM_WRITE(text) target_write(text)
  ```

- write `target_write` for your target's UART (or semihosting), from that target's own manual;
- write a `main` of this shape (leave out the lines for a kind of test you do not have):

  ```c
  void ectt_run_generated_cases(void);   /* the cases from a .tests file */
  void ectt_run_setup(void);
  void ectt_run_teardown(void);
  void ectt_begin_test(const char *test_id);
  void ectt_end_test(void);
  void ectt_test_<name>(void);           /* one for each hand-written test */

  int main(void)
  {
      ectt_run_generated_cases();        /* keep first: it registers the stub resets */

      ectt_run_setup();                  /* these five lines for each hand-written test */
      ectt_begin_test("<name>");         /* without begin and end, no RESULT line is printed */
      ectt_test_<name>();
      ectt_end_test();
      ectt_run_teardown();
      return 0;
  }
  ```

  A hand-written test that runs before the generated cases sees what an earlier one left in a stub;
- link with `write_cortex_m_support` and `cortex_m_link_command` (the pattern is in
  `tests/tch/test_cross_link_real.py`), one unit's harness to an image. The composed line takes
  nothing from your project, so add `-include target.h`, `-I<source root>` (the `--root` you gave
  `analyze`) and your own `-I` and `-D` options. If you generated with `--expose-statics`, leave
  the unit's `.c` off the line: the harness includes it.

The shipped linker script has a generic memory map
(256 KiB flash at 0, 64 KiB RAM at 0x20000000); a part with another map needs its own script. No C
library is linked. No `ectt` command links or runs anything: you run the composed lines yourself.

| Step | Action | Expected | Record |
|---|---|---|---|
| 1 | Note board, part number, probe, and each tool's version | | The list |
| 2 | `plan_flash(openocd_descriptor("<board cfg>"), "<target>", "<image.elf>").command_line`, then run it | Programming and verification succeed | Command line, output |
| 3 | The same with `pyocd_descriptor("<pyOCD target>")` | Flashing succeeds | Command line, output |
| 4 | The same with `jlink_descriptor("<device>")`, after writing the `flash.jlink` command file it names (`ectt` does not write it) | Flashing succeeds | Command line, command file, output |
| 5 | `plan_probe_run(...)` for each tool, or reset the board, and capture the UART | The harness's `RESULT` lines appear | Command line, serial log |
| 6 | Break one expected value (for a `.tests` case, change the file and run `generate-harness` again), relink, flash, run | That test reports `fail` | Serial log |

The composed lines have never been run. Read them before running: the OpenOCD flash line ends
`reset exit` and then passes a further `target` command, the pyOCD run line starts a GDB server
rather than running the image, and both J-Link lines need command files you write. Record any line
that had to change; that is the evidence for a follow-up fix.
