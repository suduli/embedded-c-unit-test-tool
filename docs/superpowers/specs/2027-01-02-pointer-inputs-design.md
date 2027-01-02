# Pointer inputs and output parameters in the test case editor

Issue [#572](https://github.com/suduli/embedded-c-unit-test-tool/issues/572). Requirements TOOL-TCD-040, TOOL-TCD-050, TOOL-UIX-150/160/170; design DSN-TCM-020, DSN-TCM-030, DSN-GUI-080.

## Why

A tester types the inputs of a function and runs it. Today most embedded functions stop that: they take pointers, and the editor takes a pointer only as a C expression. An analysis loaded on the Scope tab also does not reach the tree, so functions without tests are not listed at all.

## What the user does

`int fill(const Cfg *cfg, u8 *buf, int len, int *out)`

1. Load the analysis on the Scope tab. The tree lists the functions. Choose one and press **Edit tests**.
2. Choose the cell of `buf`, set **Elements** to 8 (or type `[8]`). The tree below shows `[0]` to `[7]`.
3. Choose `buf out` or `out out` and enter what the function must have written.

## The file

No new field. `[n]` is the value of the pointer parameter; no C expression starts with `[`. Elements use the existing paths.

```yaml
inputs:
  parameters:
    buf: "[8]"
    buf[0]: "1"
    cfg: "[1]"
    cfg[0].gain: "5"
    len: "8"
    out: "[1]"
expected:
  out_parameters:
    buf[1]: "5"
    out[0]: "8"
```

## Rules

- A count is 1 to 1024 (`MOST_ELEMENTS`). Elements not given are zero.
- Elements without a count are refused (`missing_element_count`), never sized by guess: the function could then write past them.
- An index at or beyond the count is refused, in inputs and in expected outputs.
- A parameter given as a C expression has no elements, and nothing can be expected of it.
- A sized array parameter (`int a[4]`) needs no count. Its elements can be expected when it is given element by element.
- An expected output of a const pointee is refused: the function cannot write it. The analysis does not record the `const` of an array parameter or of a `typedef const`, so an output of those is compared instead.
- A plain `out` in `out_parameters`, as the CSV import writes it, means `out[0]` when the pointee is a scalar. Giving both is refused.
- A float output needs an absolute tolerance, under its path, as a float global does. A tolerance whose path names both an expected global and an expected output is refused (`ambiguous_tolerance`).
- `void *`, function pointers, pointers to pointers and opaque types stay C expressions.

`ectt.tcm.valueshape.parameter_shape`, `element_count` and `sized_shape` hold the shared part.

## Approaches considered

- **A count as the parameter's value (chosen).** Nothing to migrate, and the size is visible in the file.
- **Size from the highest index given.** No new notation, but a buffer filled only at `[0]` would get one element and the function would overrun the stack.
- **A new `allocations` field.** Explicit, but it changes the file format, the CSV form and every reader for the same information.
