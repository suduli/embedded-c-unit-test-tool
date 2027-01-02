# Verification Analysis Note — WP-EXT-01 (Simulator Execution: QEMU and Renode)

RECON: PLAN-001 §5.4 records no package-specific exit criterion for WP-EXT-01. The
acceptance criteria below are derived from the SRS-001 requirement owned by this work
package: TOOL-TGT-020 (M, P3, T) — *The tool shall execute the test harness on an
instruction-set simulator, verified against QEMU and Renode* — built on the WP-BLD-03
cross-build planning and the WP-SEC-07 untrusted boundary.

## Acceptance criteria

- AC-1 (falsifiable): simulator execution plans are composed per harness binary for
  both documented simulator families — QEMU (`qemu-system-<machine>`) and Renode
  (`renode`/`renode-test`) — from declarative, frozen simulator descriptors (family,
  machine, command template); the composed command line includes the harness path and
  machine selection, deterministically; unknown families and blank machines are named
  errors.
- AC-2 (falsifiable): simulator output is consumed strictly through the WP-SEC-07
  untrusted boundary (`mark_untrusted` → `parse_target_output`); nothing from a
  simulator is executed or interpreted beyond that data parse.
- AC-3 (falsifiable): both descriptors are frozen and serialisable.

**Honest limits (why this lands as PARTIAL):** executing real QEMU/Renode binaries is
outside this environment; the plan composition and the data boundary are verified
here, with execution verification pending a runtime-evidence run.

## Requirement trace

| Requirement ID | Summary Statement | Implementation Reference | Analysis Argument & Verification Evidence |
|---|---|---|---|
| **TOOL-TGT-020** | The tool shall execute the test harness on an instruction-set simulator, verified against QEMU and Renode. | `src/ectt/ext/simulator.py` (`SimulatorDescriptor`, `qemu_descriptor`, `renode_descriptor`, `plan_simulator_run`, `consume_simulator_output`, `UnknownSimulatorError`), `src/ectt/ext/errors.py` (`ExtError`), re-exported by `src/ectt/ext/__init__.py` | **Guarantee:** both documented simulator families carry declarative frozen descriptors — QEMU (`qemu-system-arm -M <machine> -nographic -kernel <harness>`) and Renode (`renode --disable-xwt` with platform script and `LoadELF`) — with exact command composition per harness binary and custom machine selection; unknown families, blank machines, templates without the `{harness}`/`{machine}` slots and empty harness paths are named errors; simulator output is consumed strictly through the WP-SEC-07 untrusted boundary (`mark_untrusted` → `parse_target_output`), so nothing a simulator prints is executed or interpreted beyond the data parse.<br><br>**This is why WP-EXT-01 lands as PARTIAL:** executing real QEMU/Renode binaries is outside this environment; plan composition and the data boundary are verified here, execution verification pending a runtime-evidence run.<br><br>**Test evidence:** `tests/ext/test_simulator.py` — `test_both_documented_simulator_families_have_descriptors`, `test_qemu_command_composed_with_machine_and_harness`, `test_renode_command_composed_with_script_and_harness`, `test_custom_machine_selection`, `test_unknown_family_is_named_error`, `test_blank_machine_is_named_error`, `test_template_without_slots_is_named_error`, `test_empty_harness_is_named_error`, `test_simulator_output_consumed_as_untrusted_data`, `test_descriptors_are_frozen_and_serialisable` (10 tests, green in the WP-EXT-01 gate run: 783 passed, 4 skipped). |

## Standing summary

WP-EXT-01 is recorded as **PARTIAL** in the ledger: the plan composition and the
untrusted-data boundary are covered with test evidence; against-real-simulator
execution is pending a runtime-evidence run.

## Human checklist: real QEMU and Renode run (#77)

Not yet done by anyone.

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

- write `target_write` for your target's UART (or semihosting, which the composed QEMU line does not
  enable), from that target's own manual;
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
| 1 | `qemu-system-arm --version` and `renode --version` | Both print a version | The two outputs |
| 2 | `plan_simulator_run(qemu_descriptor(), "<image.elf>").command_line`, then run that line | QEMU boots `mps2-an385` and the harness's `RESULT` lines appear | Command line, full output |
| 3 | Break one expected value (for a `.tests` case, change the file and run `generate-harness` again), relink, run step 2 again | The same test now reports `fail` with a `FAILURE` line | Output |
| 4 | `consume_simulator_output(output, "qemu")` on the saved output of steps 2 and 3 | One `RESULT` record per test and one `FAILURE` record per failed check, each with its test name | Returned value |
| 5 | Repeat steps 2 to 4 with `renode_descriptor()`, a linker script for that platform's memory map and a `target_write` for its UART | Same results as QEMU | Command line, script, output |

When `main` returns, the start-up code loops, so stop the simulator by hand. The composed lines
have never been run: if one is rejected, record the message and the line that worked instead. The
Renode line loads the image but has no `start` command, so check it against the Renode documentation.
