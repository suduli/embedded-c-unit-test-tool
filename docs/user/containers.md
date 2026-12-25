# Containers and CI

Both files here are **untested**: nobody has built the image or run the pipeline yet.

## Toolchain image

`docker/Dockerfile.toolchains` holds Python, ectt, GCC, Clang, the Arm, RISC-V and AVR GCC
cross compilers and SDCC. Build it from the repository root with a base image you pin:

```
docker build -f docker/Dockerfile.toolchains --build-arg BASE_IMAGE=debian:trixie-slim@sha256:<digest> -t ectt-toolchains .
docker run --rm -v "$PWD:/work" ectt-toolchains python -m ectt.cli --list-commands
```

The base is Debian trixie (GCC 14.2): MC/DC needs GCC 14 or newer, which bookworm does not ship.
Debian package versions are not pinned, so two builds may differ by security updates.

## GitHub Actions

`docs/ci/github-actions-example.yml` analyses a project, generates one unit's harness and runs
its tests. It needs two things in your repository: a header beside the unit (the harness includes
`src/unit.h` for `src/unit.c`) and a `.tests` file, because a freshly generated harness has no tests.
It caches the analysis and build folder; harnesses are generated afresh and recompiled on every run,
because `generate-harness` refuses to overwrite an old harness whose unit changed its signature. Keep
hand-written tests in your repository. The three commands were run locally on Windows with GCC 14.2;
the workflow itself has not been run.
