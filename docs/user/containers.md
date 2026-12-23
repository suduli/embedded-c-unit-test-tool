# Containers and CI

Both files here are **untested**: nobody has built the image or run the pipeline yet.

## Toolchain image

`docker/Dockerfile.toolchains` holds Python, ectt, GCC, Clang, the Arm, RISC-V and AVR GCC
cross compilers and SDCC. Build it from the repository root with a base image you pin:

```
docker build -f docker/Dockerfile.toolchains --build-arg BASE_IMAGE=debian:bookworm-slim@sha256:<digest> -t ectt-toolchains .
docker run --rm -v "$PWD:/work" ectt-toolchains python -m ectt.cli --list-commands
```

Debian package versions are not pinned, so two builds may differ by security updates.

## GitHub Actions

`docs/ci/github-actions-example.yml` analyses a project, generates one unit's harness and runs
its tests. It caches the output folder; harnesses are still recompiled on every run. A generated
harness that you edited belongs in your repository, not only in that cache.
