# Dependency and licence audit (TASK-022), 2026-12-11

Report only; `pyproject.toml` is unchanged. Licences are what each installed package declares in its
metadata, from a Windows development environment; the texts were not reviewed and this is not legal advice.
Platform-conditional dependencies may differ elsewhere.

## Installed with the tool

| Package | Version | Declared licence |
|---|---|---|
| libclang | 18.1.1 | Apache Software License |
| PyYAML | 6.0.4 | MIT License |

## Development and test only (not distributed with the tool)

`pathspec` (MPL-2.0, file-level copyleft) is used by mypy only.

| Package | Version | Declared licence |
|---|---|---|
| ast_serialize | 0.13.1 | MIT |
| attrs | 26.1.0 | MIT |
| colorama | 0.4.6 | BSD License |
| coverage | 7.18.0 | Apache-2.0 |
| iniconfig | 2.3.1 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| librt | 0.17.0 | MIT |
| mypy | 2.4.1 | MIT |
| mypy_extensions | 1.2.0 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pathspec | 1.1.1 | Mozilla Public License 2.0 (MPL 2.0) |
| pluggy | 1.7.0 | MIT License |
| Pygments | 2.21.0 | BSD-2-Clause |
| pytest | 9.2.0 | MIT |
| pytest-cov | 7.1.0 | MIT |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| ruff | 0.17.7 | MIT |
| types-PyYAML | 6.0.12.20261206 | Apache-2.0 |
| typing_extensions | 4.16.0 | PSF-2.0 |

The `libclang` wheel carries a native LLVM library, which LLVM distributes under Apache-2.0 with LLVM exceptions.

## Run as separate programs, never installed by the tool

GCC, gcov and GDB (GPL), cross compilers, and CBMC (a modified 4-clause BSD licence, per `design/SDD-005`).

## Against the requirements

| Requirement | Finding |
|---|---|
| K-06, LIC-010 | The tool is Apache-2.0 (ADR-005). |
| LIC-020 | No strong-copyleft package is imported; GCC and GDB are run as processes. |
| LIC-030 | `ectt.sec.sbom` generates a CycloneDX SBOM from installed metadata (WP-SEC-01); no SBOM is published with a release, there being no release. |
| LIC-040 | **Not met:** no statement about the licence of generated code was found in `docs/user/`, `README.md` or `LICENSEES`. |
| LIC-050 | Nothing listed above prohibits commercial use or redistribution, going by the declared names. |
| LIC-060 | **Not met:** no automatic licence check fails the build (WP-PKG-07, deferred). |

## Recommendations

1. When WP-PKG-07 is resumed, add an allow-list check next to the dependency audit workflow.
2. Before bundling CBMC or any GPL program in a release, take the licence question to the owner.
3. Decide the wording for LIC-040 (generated code is unrestricted) and add it to the user documentation; the wording is the owner's.
4. Include the LLVM notice with any release that bundles the `libclang` wheel.
