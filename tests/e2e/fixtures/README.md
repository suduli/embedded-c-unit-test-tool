# Captured gcov documents for the sample chain (B1)

Produced on 2026-12-05 with the local Docker image `gcc:14` (GCC 14.4.0), no
network. Each run compiled the sample in a fresh temporary directory holding
copies of `tests/e2e/sample/*.c`. The directory was mounted at `/w`; nothing
was deleted inside the container.

Run A (`-DRUN_A`) and run B (the default branch of `driver.c`) differ only in
the inputs the driver passes. The exact container script, run from PowerShell
or Git Bash with `MSYS_NO_PATHCONV=1` so Docker does not rewrite the mount:

    MSYS_NO_PATHCONV=1 docker run --rm --network none -v "<absolute temp dir>:/w" gcc:14 sh -c "cd /w && gcc --version | head -1 && gcc --coverage -fcondition-coverage -O0 -DRUN_A -c unit.c dep.c driver.c && gcc --coverage unit.o dep.o driver.o -o prog && ./prog; echo prog_exit=\$? && gcov --conditions -b --json-format unit.o dep.o && zcat unit.gcov.json.gz > unit.gcov.json && zcat dep.gcov.json.gz > dep.gcov.json && ls *.json"

For run B, use `-DRUN_B`, or no define, which takes the `#else` branch in
`driver.c`; the captured B run used `-DRUN_B`.

Files committed here:

- `run_A/unit.gcov.json`, `run_A/dep.gcov.json`, `run_A/container.log`
- `run_B/unit.gcov.json`, `run_B/dep.gcov.json`, `run_B/container.log`

The `.gcov.json.gz` originals were decompressed with `zcat`. The
`container.log` files are the captured output of the container command.

The test suite (`tests/e2e/test_chain.py`) reads these files and does not
need Docker.
