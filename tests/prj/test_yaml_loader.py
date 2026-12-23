# verifies: DSN-PRJ-010, DSN-PRJ-030, DSN-SEC-060
"""Which PyYAML parser the restricted adapter uses (issue #477).

libyaml is used for speed; the pure parser still decides wherever the two differ.
"""

from __future__ import annotations

import contextlib
from typing import Any

import pytest
import yaml

from ectt.prj import yaml_adapter

_REAL_PARSE = yaml.parse


def _loaders(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    used: list[Any] = []

    def parse(text: str, Loader: Any = yaml.Loader) -> Any:
        used.append(Loader)
        return _REAL_PARSE(text, Loader=Loader)

    monkeypatch.setattr(yaml, "parse", parse)
    return used


@pytest.mark.skipif(not yaml.__with_libyaml__, reason="PyYAML built without libyaml")
def test_a_valid_document_is_parsed_once_by_libyaml(monkeypatch: pytest.MonkeyPatch) -> None:
    used = _loaders(monkeypatch)
    assert yaml_adapter.RestrictedYamlAdapter().load('a: "1"\n') == {"a": "1"}
    assert used == [yaml.CSafeLoader]


@pytest.mark.parametrize("text", ['a: "\t\ufeff"\n', 'a: "\x85"\n', 'a: "\u2028"\n', "a: |#\n"])
def test_text_libyaml_reads_differently_goes_to_the_pure_parser(text: str, monkeypatch: pytest.MonkeyPatch) -> None:
    used = _loaders(monkeypatch)
    with contextlib.suppress(yaml_adapter.YamlSyntaxError):
        yaml_adapter.RestrictedYamlAdapter().load(text)
    assert used == [yaml.Loader]


def test_a_byte_order_mark_inside_a_document_stays_part_of_the_key() -> None:
    # libyaml drops it, which would make this a different key.
    assert yaml_adapter.RestrictedYamlAdapter().load("\n\ufeffa: 1\n") == {"\ufeffa": "1"}


def test_a_syntax_error_is_reported_as_the_pure_parser_words_it() -> None:
    with pytest.raises(yaml_adapter.YamlSyntaxError) as raised:
        yaml_adapter.RestrictedYamlAdapter().load('a: "1"\nb: "x\n')
    assert "found unexpected end of stream" in str(raised.value)
    assert (raised.value.line, raised.value.column) == (3, 1)
