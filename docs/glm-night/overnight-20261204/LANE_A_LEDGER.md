| item | state | commit | est tokens | cumulative | notes |
|---|---|---|---|---|---|
| A1 | DONE | this commit ([GLM-NIGHT] A1) | 220k (est) | n/a (no counter) | probe + -isystem; fixture from gcc:14; 9 tests; one-off real-header check in scratch only |
| A2 | DONE | this commit ([GLM-NIGHT] A2) | 220k (est) | n/a (no counter) | pointer/array spelled via type graph; raw fn-pointer params refused by name; gcc:14 -Werror compile of UUT+harness; 10 tests |
| A3 | DONE | this commit ([GLM-NIGHT] A3) | 220k (est) | n/a (no counter) | generate-harness op + CLI; harness regen contract, stubs refuse edits; gcc:14 -Werror compile of output; 10 tests |
| A4 | DONE | this commit ([GLM-NIGHT] A4) | 170k (est) | n/a (no counter) | bool/enum/float UUT results; float needs tolerance; long double refused (second pass); harness enum keyword fix; gcc:14 run: 4 kinds x pass+fail; 17 tests |
| A5 | DONE | this commit ([GLM-NIGHT] A5) | 130k (est) | n/a (no counter) | 32 mutants on A1-A4 code, canary first; 29 killed, 3 equivalent; 10 new tests; no src edit; report mutation-ana-gen.md |
