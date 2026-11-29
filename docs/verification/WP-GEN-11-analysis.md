# Verification Analysis Note — WP-GEN-11 (Call Wrapping of Intra-Unit Calls)

RECON: PLAN-001 §5.4 records no package-specific exit criterion for WP-GEN-11. The
acceptance criteria below are derived from the SRS-001 requirement owned by this work
package: TOOL-STB-090 (S, P3, T) — *The tool shall support intercepting calls made by
the UUT to functions defined within the UUT itself (call wrapping), without modifying
user source.*

Revised 2026-11-29. The first design (`#define <callee> ectt_wrap_<callee>` before
the source include) did not intercept: it renamed the definition together with the
calls. The weak-symbol design below was agreed with the user and replaces it.

## Acceptance criteria

- AC-1 (falsifiable): call wrapping is planned only for callees the UUT defines
  inside itself (internal classification); a wrap request naming a callee that is
  not internal is a named error; the plan is deterministic and frozen.
- AC-2 (falsifiable): for each wrapped callee the generated seam emits
  `#pragma weak <callee>`, includes the UUT source, then re-declares the callee
  weak. A function of the same name defined in another translation unit receives
  the UUT's internal calls; with none, the original body runs.
- AC-3 (falsifiable): a static callee is intercepted through a generated copy of
  the source in which only that function's file-scope `static`/`inline` keywords
  are blanked, line numbers kept. The user's file is not written.
- AC-4 (falsifiable): a static callee the scan cannot locate, and an external
  callee spelled `inline` in the UUT source, give a named error or a compile
  error rather than running the original. **Not covered:** `inline` supplied by
  a macro or only by a header prototype (see Limitations).
- AC-5 (falsifiable): an empty wrap request produces an empty seam; the seam
  renders deterministically.

## Rejected mechanisms (GCC 14.4.0, probed 2026-11-29, -O0 and -O2)

| Mechanism | Observed |
|---|---|
| `ld --wrap` | no interception of calls within the translation unit |
| `objcopy --weaken-symbol` | external callee: -O0 only; static callee: never |
| `#pragma weak` on a static callee | -O0: compiles with no diagnostic and runs the original |
| `weak` attribute declared before the include | static callee: compile error |
| Rewriting call sites in a source copy | not built: needs call columns in the analysis model, and misses macro and function-pointer uses |

## GCC run of the emitted text

Local image `gcc:14` (`--pull never --network none`, only a temporary directory
of copies mounted). The unit has a forward-declared `static` callee, a
`static inline` callee, an external callee and a function-local `static`.
Internal callees and linkage came from `ectt.ana`; seam and copy are the exact
output of `render_call_wrap_seam`. The original source was in a directory of its
own, reached with `-iquote`. Flags: `-std=c99 -Wall -Wextra -Werror`.

| Build | `process(-5)`, `process(50)`, `scaled(4)` |
|---|---|
| any wrap set, no substitute | 1, 10, 8 (original bodies) |
| external wrapped and substituted (`clamp` returns 7) | 8, 7, 8 |
| both statics wrapped and substituted (`limit` 99, `scale` -1) | 100, 99, -1 |
| all three wrapped and substituted | 100, 99, -1 |

Identical at `-O0`, `-O2`, `-O3` and `-O2 -flto`. With all three wrapped and only
`limit` substituted (`-O2`): 100, 99, 8. `nm` shows wrapped callees as `W`. The
source hash was the same before and after generation. `gcov -n` on the static
copy reported file `uut.c`. A static callee deliberately treated as external
failed to compile (`weak declaration of 'limit' must be public`).

## Which functions were tested from a copy

For each static wrap the seam and the copy both carry one line per changed
function, for certification evidence (grep `ectt:call-wrap-copy`):

    /* ectt:call-wrap-copy: limit is tested from uut_ectt_wrap.c, a modified copy of src/uut.c (removed: static) */

The whole unit is compiled from the copy; the named functions are the ones whose
text differs. An external-only wrap makes no copy and has no such line (its
callees are still made weak, as the `#pragma weak` lines show). The markers are
in the generated C only; no report reads them yet.

## Coverage of a wrapped build

Same image and rules, `--coverage -fcondition-coverage -O0`, `gcov --conditions
-b --json-format`, 2026-11-29. Unit path `src/uut.c`, built from the project root
with `-iquote . -iquote src`. Each document was read by `read_gcov_document`,
mapped by `map_unit_path_to_gcov_file`, and measured by `measure_mcdc` with the
decisions of the **original** source's analysis model. The unit has 4 decisions,
a loop, two statics (one `inline`) and a forward prototype.

| Build (no substitute) | Only file recorded | Against the ordinary build |
|---|---|---|
| external wrap (no copy) | `src/uut.c` | identical |
| two statics wrapped (copy) | `src/uut.c` | identical |
| all three wrapped (copy) | `src/uut.c` | identical |

"Identical" covers every line record (14: number, count, function, branches (16),
condition records (4), calls), every function record (4, including columns and
block counts) and the MC/DC result (measured, 4 decisions, none unmeasured).

With `limit` substituted, only its 5 lines (counts 0) and its function record
differ: the original body did not run, and is reported as not covered.

Passing the model's unit path as `uut_source` is what makes the records map; the
mapper refuses a different spelling. Not checked: optimised or LTO coverage
builds, absolute unit paths, a unit compiled twice into one binary.

## Using the seam

- Write `seam.source` as a translation unit, and `seam.copy_text` (when present)
  beside it as `seam.copy_name`. Compile it **instead of** the UUT source, with
  the UUT source's directory on `-iquote`.
- Define the substitute, same name and signature, in a **different** translation
  unit.

## Limitations

- Only GCC 14.4.0 on hosted x86-64 was run. `#pragma weak` and `__typeof__` are
  required; per-toolchain capability declaration (DSN-GEN-140) is not implemented,
  so nothing refuses an unsupported toolchain in advance.
- A substitute cannot call the original body, and a binary holds one substitute
  per function.
- A static callee becomes an external symbol; a same-named symbol elsewhere in
  the link clashes or, if weak, may be chosen instead.
- An external-linkage `inline` function is refused (`external_inline`): GCC gave
  it a weak symbol yet kept calling the original. The check reads keywords spelled
  in the UUT source. `inline` supplied by a macro or only by a header prototype is
  **not** detected, and that callee would silently not be intercepted.
- Refused with a named error: a `static` not spelled out in the source (macro,
  header), a declaration shared with other declarators, braces that do not balance
  across conditional compilation.
- Nothing in `src/` calls the seam generator yet; writing the files and adding
  them to a build is left to the harness assembly step.

## Requirement trace

| Requirement ID | Summary Statement | Implementation Reference | Analysis Argument & Verification Evidence |
|---|---|---|---|
| **TOOL-STB-090** | The tool shall support intercepting calls made by the UUT to functions defined within the UUT itself (call wrapping), without modifying user source. | `src/ectt/gen/callwrap.py` (`plan_call_wraps`, `render_call_wrap_seam`, `CallWrapSeam`), `src/ectt/gen/declscan.py` (`find_declarations`), `src/ectt/gen/errors.py` (`CallWrapSourceError`) | **Guarantee:** within the limitations above, a strong definition in another translation unit receives the UUT's internal calls to a wrapped callee; user source is only read.<br><br>**Test evidence:** `tests/gen/test_callwrap.py` pins the emitted seam and copy text and each refusal; the compiled behaviour is the GCC run above, which is not part of pytest. |
