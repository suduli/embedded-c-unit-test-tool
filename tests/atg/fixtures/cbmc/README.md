# Recorded CBMC output

`unit.c` is the sample. `record.py <folder>` writes one driver per function with
`ectt.atg.cbmc.build_driver`; the `*.driver.c` files here are those drivers.

The `*.cbmc.json` files are the unmodified standard output of **CBMC 6.11.0**
(`ubuntu-24.04-cbmc-6.11.0-Linux.deb`, sha256
`b3721aa541038384d7801ea3aeabbcddc3e8845ac8f1cbff637cf8dec7481ac8`), run on
2026-12-11 inside a `gcc:14` container with no network:

    cbmc <function>.driver.c --function ectt_cbmc_driver --cover <criterion> \
        --show-test-suite --unwind 8 --json-ui -I <this folder>

`classify` used `mcdc`; `spin` and `scale` used `branch`. CI does not run CBMC
(owner decision), so a change in its output format is only seen when these are
recorded again.
