# implements: TOOL-ATG-020
"""Struct and fixed-size array inputs (#48).

Globals work, read from recorded CBMC 6.11.0 output. A struct parameter stays
refused (``test_cbmc.py``): a test case holds one value per parameter, so the
harness could not build it.
"""

from __future__ import annotations

from ectt.atg.cbmc import parse_cbmc_output
from tests.atg.test_cbmc import _driver, _recorded


def test_a_struct_global_with_an_array_member_becomes_one_value_per_leaf() -> None:
    result = parse_cbmc_output(_recorded("classify"), _driver("classify"))
    for candidate in result.candidates:
        assert {"cfg.low", "cfg.flags[0]", "cfg.flags[1]", "table[0]", "table[1]"} <= set(candidate.inputs.global_inits)
