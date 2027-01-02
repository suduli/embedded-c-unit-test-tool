# Spike E3.S3: does libclang `reparse` pay off? (#500)

2026-12-24. Script: `docs/spikes/e3s3_reparse.py`. libclang 18.1.1, Python 3.11.13, Windows,
MinGW GCC 14.2 headers. One file of 5000 small functions, median of 5 runs, one machine.

| Case | Options | Fresh parse | Reparse after an edit |
|---|---|---|---|
| no includes | plain | 0.53 s | 0.50 s |
| no includes | precompiled preamble | 0.55 s | 0.51 s |
| stdio, stdlib, string, stdint, math | plain | 0.61 s | 0.60 s |
| stdio, stdlib, string, stdint, math | precompiled preamble | 0.61 s | 0.54 s |

An earlier run with `windows.h` added went from 1.36 s to 0.51 s with the preamble (62 % saved),
but that parse had 19 errors, so it is an indication only.

## Result

**Not wired in.** The plan's bar is saving at least half. The time here is in the file's own code,
which a reparse does again; the preamble only saves header parsing.

A second reason: `analyze` is a one-shot command and keeps no translation unit alive, so there is
nothing to reparse. It would need a long-lived process first. The analysis cache of #498 already
avoids parsing unchanged files.

Look again if a long-lived process appears and real units are dominated by very large headers.
