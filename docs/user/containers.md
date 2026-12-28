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
its tests. It needs two things in your repository: the unit (`src/unit.c`) and a `.tests` file,
because a freshly generated harness has no tests. No header beside the unit is required;
[Generation](generation.md) says when one still is.

`analyze` reads a `compile_commands.json`. When the repository has none, the example writes a
one-unit file in the job; add your include paths and macros there, or point `--compdb` at the one
your build makes. Such a file usually holds absolute paths, so make it in the job instead of
committing it. `build-run` does not read it: give it the same options with `--cflags`, for example
`--cflags '["-DNAME", "-Iinclude"]'`, or the tests are built without them.

The example installs ectt at the commit in `ECTT_REF` and keys its cache on that commit: ectt's
version number does not change between commits, so a cache kept from an older ectt would otherwise
be used again. It caches the analysis and build folder; harnesses are generated afresh and
recompiled on every run, because `generate-harness` refuses to overwrite an old harness whose unit
changed its signature. Keep hand-written tests in your repository. The example's Python commands
are run by `tests/tch/test_toolchain_image_files.py` on a unit with no header; the workflow itself
has not been run.
