# WP-GEN — Compile, link and run check of the generated C

TOOL-STB-010/020/030/110, TOOL-HAR-040/060, TOOL-TCD-090; written 2026-11-29.
Package `ectt.gen`. Until now the generated C had only been parsed.

## Method

- Compiler: GCC 14.4.0, local image `gcc:14`
  (`sha256:6afe6f6b109b…`), never pulled, no network.
- Two representative units, written for this check and analysed with
  `ectt.ana` (host libclang) so that type spellings come from the real model:
  - *scalars*: integer, `_Bool`, `const`/`void` pointers, a typedef, globals.
  - *shapes*: struct, union, enum and anonymous types by value, arrays
    (`int g[2][3]`), function-pointer typedef and plain function pointer,
    pointer-to-const global, file statics, one static function.
- Artefacts generated: programmable, plain, "output" and user-region stubs;
  stub header; harness with and without cases; static-exposed harness;
  integration harness; Unity and cmocka files with and without cases;
  call-wrap seam.
- Every translation unit compiled on its own, then linked and run:

      docker run --rm --pull never --network none -v <temp dir>:/w gcc:14 \
          gcc -std=c99 -Wall -Wextra -Werror -I/w/standin -I/w/out/<unit> \
              -c /w/out/<unit>/<file>.c -o /tmp/o.o

  Link sets (same flags): harness-with-cases + UUT + programmable stubs +
  a `main` calling `ectt_run_generated_cases`; Unity or cmocka file + harness
  + UUT + programmable stubs; UUT + each other stub form; static-exposed
  harness + plain stubs.
- **`unity.h` and `cmocka.h` are minimal local stand-ins**, not the
  frameworks; no framework source was downloaded. GoogleTest is excluded.

## Result after the fixes

- 28 of 28 translation units compile with no diagnostic; every link set links
  and exits 0.
- Each unit has one case that passes and one with a call-count expectation
  that cannot be met. Harness runner, Unity and cmocka builds printed, for
  both units:

      RESULT scalars.pass pass
      FAILURE scalars.fail hal_tick_expect_calls 3 0 ectt-generated 1
      RESULT scalars.fail fail

  `ectt.exh.runner._parse_result_stream` read all six streams as one pass and
  one fail with one failure record.
- A variadic (not programmable) stub, alone and beside a programmable one,
  also compiles with the same flags.

## Fixed on the way

Each is pinned by golden text in `tests/gen/test_compile_fixes.py`.

| Compiler said | Cause | Fix |
|---|---|---|
| `expected '=' … before ':' token` | stub typedefs written as `typedef ref:type.x name;` | model references are spelled as C, dependencies first, function-pointer typedefs rendered |
| `unknown type name 'u16'`, incomplete type | types behind pointers not declared; by-value aggregates only forward-declared | pointee types declared; new `headers=` argument includes the user headers instead |
| conversion to incomplete / non-scalar type | `return (struct point)0;` | compound literal for aggregates and unresolved names |
| `unused parameter` | plain, output, user-region and fallback stubs; cmocka `setup`/`teardown` | `(void)name;` lines |
| `implicit declaration of ectt_stub_…`, `defined but not used` | harness with cases did not include `ectt_stubs.h`; its `static` cases had no caller | include added; `ectt_run_generated_cases` runs each case between setup and teardown |
| `conflicting types for 'g_grid'; have 'int[3][2]'` | nested array bounds joined in reverse | outer bound first |
| `conflicting types for 'g_label'; have 'char *'` | pointee `const` dropped | spelled from the model |

Two more fixes came from reading the code while making these; the compiler was
not run on the old text for either case:

- a non-void user-region stub with an empty body had no `return`; it now
  returns the default after the user region;
- with no programmable stub, the call-order helper would have been unused; it
  is now emitted only when a stub records calls.

Output bytes change for the forms above. A harness without cases, and
programmable stubs whose signatures need no new declaration, keep their
earlier text.

## Open findings (not fixed here)

1. **Fixed (model schema 1.7): top-level `const`/`volatile` globals.** The
   analysis model had no field for them, so for `const int g_limit;` the harness
   declared `extern int g_limit;`. Global records now carry `is_const` and
   `is_volatile`, and the `extern` declaration spells them. Pinned by
   `tests/ana/test_schema_1_7.py` and `tests/gen/test_qualified_globals.py`.

   Checked with the same image and flags. One unit whose `uut.h` declares 22
   `const`/`volatile`/plain globals (scalars, arrays, struct, enum, typedefs,
   qualified and pointee-volatile pointers) and which has two qualified file
   statics: the harness from the earlier code failed with 16 errors; the new
   harness compiles with `-std=c99 -Wall -Wextra -Werror`, links with the unit
   and exits 0, and the static-exposed harness compiles.

   Still refused by GCC, the same before and after (each in its own unit,
   `-std=c11`):

   | Declaration | Compiler said |
   |---|---|
   | `volatile u16 *g_reg;` (qualified pointee reached through a typedef) | `conflicting types for 'g_reg'; have 'u16 *'` |
   | `int * volatile *g_pp;` (qualifier on an inner pointer level other than `const`) | `conflicting types for 'g_pp'; have 'int **'` |
   | `int * restrict g_r;` | `conflicting type qualifiers for 'g_r'` |
   | `int (*g_pa)[3];` (spelled `int *g_pa[3]`) | `conflicting types for 'g_pa'; have 'int *[3]'` |

   Only pointee `const` is a field of a pointer type; a pointee `volatile`
   survives only when it is part of a builtin spelling (`volatile int *`).
2. **The call-wrap seam does not intercept (TOOL-STB-090).** `#define clamp
   ectt_wrap_clamp` before the source include renames the definition as well
   as the calls: `nm` shows `t ectt_wrap_clamp`, the original body. It
   compiles and links, but a test cannot substitute its own function. This
   needs a design change.
3. **Without `headers=`, some types still cannot be generated:** by-value
   struct/union/enum and anonymous types (shapes does not compile that way;
   scalars does). Nothing in `src/` calls the stub generators yet, so no
   caller passes headers.

## Not checked

- `bool` from `<stdbool.h>`: the host libclang used for analysis has no
  builtin headers, so the units use `_Bool`.
- Raw array or function-pointer parameter spellings (`int (*)(int)`): the
  `type name` form of `FunctionSignature` cannot express them (read from the
  code, not compiled). Typedef'd function pointers were compiled.
- Cases do not call the UUT (that slot belongs to another component).
- The static-exposed harness has no result protocol; it was only built as a
  translation unit linked with plain stubs.
- Only `-std=c99`, `-O0`, hosted x86-64; no cross compiler, no target run.
