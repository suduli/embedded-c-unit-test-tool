# Next phase (TASK-023), 2026-12-11

**The task asked for the next ten decision-free work packages. There are not ten.** After the board
review of 2026-12-11 almost every package in PLAN-001 is accepted or deferred by the owner. What
remains is: finishing gaps recorded inside accepted packages, and lifting deferrals. This ranks the
former. Effort figures are rough estimates, not from the register.

| # | Package | Work | Effort | Needs first | Owner decision | Test strategy | Agent-ready |
|--:|---|---|---|---|---|---|---|
| 1 | `WP-EXH-01` | A command that builds a generated harness and runs it on the host | 2-3 w | nothing | where it fits in the command set | real GCC, end to end | yes, after a short design |
| 2 | `WP-GEN-01` | Let a generated harness select one test (`--ectt-select`) | 1 w | 1 | no | compile and run | yes |
| 3 | `WP-ATG-02` | Bind generated inputs to the real build and run; keep partial results at a limit | 3 w | 1 | deferred (increment 2) | recorded CBMC output and GCC | no |
| 4 | `WP-REP-04` | Pass MC/DC results to the report from a command; text and PDF sections | 1-2 w | nothing | no | golden reports | yes |
| 5 | `WP-COV-05` | MC/DC threshold and project setting | 1 w | nothing | no | threshold tests | yes |
| 6 | `WP-CORE-07` | State the licence of generated code (TOOL-LIC-040) | days | nothing | wording | review | no |
| 7 | `WP-EXH-04` | A debugger command | days | 2 | no | real gdb | yes |
| 8 | `WP-BLD-03` | Link a target image | 2 w | a linker-script design | deferred | cross toolchain | no |
| 9 | `WP-EXT-01` | Run on QEMU | 2 w | 8 | deferred; CI install | QEMU | no |
| 10 | `WP-PKG-07` | Automatic licence check (TOOL-LIC-060) | 1 w | nothing | deferred | fixture with a disallowed licence | yes, once resumed |

**Recommendation:** item 1. Much of what is accepted is tested only module by module, and nothing
yet takes a user's code through build and run. It also unblocks items 2, 3 and 7.
