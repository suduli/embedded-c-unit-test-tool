# Lane A ledger — overnight 2026-11-27 (executed 2026-11-28)

| item | state | commit | est tokens | cumulative | notes |
|---|---|---|---|---|---|
| setup | DONE | — | 30k | 30k | Worktree `wt-night-27a`, branch `glm-night/20261127-a`. ASSUMPTION: the queue names branch point `main` 3be82a9 (4064 passed); by execution time `main` had moved to a59e257 (merges #199, #200 — CI-hang fix and tracker refresh, docs/CI only), and the setup block says branch from `main`, so the run branched from a59e257 and re-established the baseline itself. |
| baseline | DONE | — | 15k | 45k | 4069 passed, 6 skipped (5 more than the queue's baseline: the two merged PRs above added tests); ruff clean; mypy clean (204 files); plan_check clean (347 reqs / 345 allocated / 259 elements); trace_check clean. |
| A2 | DONE | 84dbabf | 170k | 215k | executor: GLM (ZAI). plan_mcdc applied at both application points. `bld/crossbuild.py` `plan_cross_build`: an MC/DC request goes through plan_mcdc — available ⇒ the MC/DC compile flags enter the command and the McdcPlan (form masking, mechanism, compiler version, probed max_conditions, gcov flags) is carried on `CrossBuildPlan` (`to_dict` gains "mcdc" only when requested); unavailable ⇒ the other coverage still runs and the stable reason rides on the result; missing version evidence ⇒ `McdcVersionRequiredError` fail-closed, never a guessed verdict. `tch/multibuild.py` forwards version text + probe per toolchain. New `bld/coverage_map.py` `map_unit_path_to_gcov_file`: relative match; absolute via the recorded working directory or the project root; drive/backslash/`.` normalization; basename matches are named in the detail and never selected; zero matches `no_match`, more than one `ambiguous_match`. New `cli/coverage_run.py` command `coverage-run`: plan_cross_build + mapping + `ectt.cov.measure_mcdc`; evidence from the caller (`--version-text`, `--probe-evidence`; omitted version text ⇒ `mcdc_version_unknown`), the measurement carried as ectt.cov's canonical dict (report rendering stays WP-REP-04, lane B). `ConditionLimitProbe.from_dict` and `McdcPlan.to_dict` added. Tests (28 new): 11 mapping cases incl. both refusal kinds; 6 crossbuild (flags present/absent, GCC 13 reason carried, missing evidence refused, clang gate unchanged, determinism); 2 probe round-trip/malformed; 1 multibuild forwarding; 8 CLI end-to-end on committed gcc14 fixtures + the recorded probe (happy path measures for real, GCC 13, unknown version, unknown config / missing source / missing unit / ambiguous gcov refusals, determinism). Full gate green: 4097 passed, 6 skipped; ruff; mypy (206 files); plan_check; trace_check. Docker full-run check NOT executed (Docker Desktop not running — Environment notes): the committed fixtures pin the identical flag set (`gcc --coverage -fcondition-coverage -O0 -c …`, per tests/cov/fixtures/gcc14/README.md); re-run the check when Docker is up. Second-pass: none. |
| A3 | SECOND-PASS | — | 0 | 215k | Docker unavailable (Environment notes): the item is a real-compiler compile/link/run check of generated harnesses and stubs with the local `gcc:14` container at `-Wall -Wextra -Werror`; no GCC exists on this host and installing one is forbidden by hard rule 1. No code written for the blocked part; row added to `SECOND_PASS_A.md`. Dependents in this queue: none. |

## Environment notes

- **Docker is not running** on this machine (`docker version` cannot reach the
  Docker Desktop pipe; the `gcc:14` image is the only sanctioned GCC 14.4.0).
  Per hard rule 1 this is recorded here and the work proceeds from the
  committed fixtures (`tests/cov/fixtures/gcc14/`, `tests/tch/fixtures/`);
  the test suite does not need Docker. Consequences:
  - A2's "check one full run with Docker" could **not** be executed; the
    commands for it are recorded in the item's notes and it is deferred to a
    run with Docker up.
  - A3 (compile/link/run generated C with a real compiler) **cannot execute
    at all** without the container → SECOND-PASS.
