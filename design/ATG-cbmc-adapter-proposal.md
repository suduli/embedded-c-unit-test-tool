# Proposal: CBMC adapter for automatic test generation

**Status: Approved by the owner on 2026-12-11, with the choices in section 6.** No engine code
exists yet and nothing is installed.
Tracked on issue #48 (also #49, #50). Written 2026-12-11.

The engine is already decided: ADR-003, accepted 2026-11-21, chose CBMC
([ADR-001 §6](../ADR-001-architecture-decisions.md)). This proposal covers only how to use it.

## 1. What CBMC is asked to do

CBMC explores a function symbolically within a loop bound. With a coverage criterion it emits
the input values that reach each coverage goal:

    cbmc driver.c --cover mcdc --show-test-suite --unwind N --xml-ui

Its manual lists the criteria `location`, `branch`, `decision`, `condition`, `mcdc`, `path`,
`assertion`, `assume` and `cover`
([manual](https://github.com/diffblue/cbmc/blob/develop/doc/cprover-manual/test-suite.md)).

One adapter therefore serves all three items:

| Issue | Requirement | Use of CBMC |
|---|---|---|
| #48 | TOOL-ATG-020, ATG-010 | input vectors for a whole function and a criterion |
| #49 | TOOL-ATG-030 | the same engine; the bound `N` is reported with every result |
| #50 | TOOL-ATG-090 | keep only the vectors for the goals at a chosen line or condition |

DSN-ATG-030 asks for a second engine behind the same interface. With one engine, #49 adds the
bound and its reporting, not a second engine. The interface stays open for one.

## 2. Flow

1. **Driver.** From the analysis model, generate `driver.c`: a non-deterministic value for each
   parameter and each global the function reads, each declared with `__CPROVER_input`, then one
   call to the function.
2. **Run.** Start `cbmc` as a separate process with the unit, the driver and the unit's own
   include paths and definitions.
3. **Parse.** Turn each reported test into a `GenerationCandidate` (parameters and global
   initial values).
4. **Validate.** Hand candidates to the existing lifecycle (`ectt.atg.lifecycle`): each is built
   and run before it is shown, observed behaviour becomes the expected value, and it is marked
   unreviewed. **CBMC's own output values are never used as expected results.**

Steps 1 and 3 are pure functions. Step 2 takes an injectable runner, so the tests need no CBMC.
The parser is written against output captured from a pinned CBMC version, not against this text.

## 3. Constraints

- **Not bundled.** The user installs CBMC; the tool finds it on PATH or from an option, records
  its version, and says clearly when it is missing. This follows DSN-ATG-020 and the
  subprocess rule in [SDD-005](SDD-005-external-integration.md). CBMC's licence carries an
  advertising clause and this repository is Apache-2.0 (D-01, 2026-11-21), so bundling needs legal review first.
- **Windows.** The CBMC manual says the Windows build needs Visual Studio's `cl.exe` as its
  preprocessor.
- **Limits (TOOL-ATG-100).** Time is enforced by the process timeout. A memory limit is simple
  on Linux and needs separate work on Windows. A killed run may yield nothing, so keeping
  partial results needs more than one run per function; how to split them is open.
- **Unsupported constructs (TOOL-ATG-110).** The adapter declares its `EngineCapabilities`.
  The list is set from real runs, not assumed.
- **Bound.** A goal not reached within `N` loop iterations is reported as *not reached within
  the bound*, never as unreachable.

## 4. Gap to close before a user can run it

`BoundValidationPort` exists, but its build and run delegates are only bound in tests, with a
fake compiler. A `generate-tests` command needs a real binding to the build and execution
components. That is a separate piece of work and the larger risk.

## 5. Proposed increments

1. Driver generator with symbolic stubs, output parser and capability declaration, library
   only, for Linux and Windows. CI does not install CBMC: the tests read output recorded from a
   real, named CBMC version.
2. Real validation-port binding.
3. `ectt generate-tests` command, then targeted generation (#50).

## 6. Owner decisions (2026-12-11)

| # | Question | Decision |
|---|---|---|
| 1 | Platforms for the first increment | Linux and Windows |
| 2 | Functions that call external code | Symbolic stubs in increment 1: each external callee returns a non-deterministic value, mapped to the test case's stub return values |
| 3 | CBMC in CI | No. Tests use recorded output |

Consequences: without CBMC in CI, a change in CBMC's output format is only caught when the
recordings are renewed; and the Windows path needs `cl.exe` to be exercised by hand.
