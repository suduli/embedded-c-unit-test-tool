# Verification Analysis Note — WP-ATG-02 (CBMC adapter, increment 1)

Design: `design/ATG-cbmc-adapter-proposal.md`. Engine: CBMC (ADR-003). Written 2026-12-11.

| Requirement | State | Evidence (`tests/atg/test_cbmc.py`) |
|---|---|---|
| TOOL-ATG-020 | Library: input vectors from CBMC for one function | recorded CBMC 6.11.0 output; refusal cases |
| TOOL-ATG-010 | Library: vectors against `branch`, `condition`, `decision`, `location` or `mcdc` | GCC replay: the recorded vectors reach all three returns of the sample |
| TOOL-ATG-100 | Time limit; memory limit on POSIX only | runner tests |

## Limits

- **No command yet**, and no vector has been through the validation port: nothing binds a real
  build and run to it (design §4).
- A run that exceeds a limit yields **nothing**; TOOL-ATG-100 asks for whatever was generated,
  so that part is not met.
- The memory limit has not been exercised against a real process.
- **Windows has not been run.** CBMC needs `cl.exe` there, and the machine used has none.
- CI does not install CBMC (owner decision); the recordings are the evidence.
- Refused by name: pointer, array, struct and union parameters; pointer-holding globals; stubs
  returning pointers; indirect calls. A stub's output parameters are not generated.
- Library calls (for example `memcpy`) are left to CBMC's own models.
