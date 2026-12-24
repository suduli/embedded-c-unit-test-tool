# verifies: TOOL-UIX-030, TOOL-UIX-060, TOOL-UIX-070
"""The Start page: what each step says for a set of facts, and the cards that show it (offscreen Qt)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ectt.gui import motion
from ectt.gui.startpage import Facts, StartPage, workflow_steps

KEYS = ["project", "scope", "build", "run", "coverage", "report"]


def facts(**changes: Any) -> Facts:
    base: dict[str, Any] = {"project": "demo", "environments": 1, "units": 2}
    return Facts(**{**base, **changes})


def counts(**given: int) -> dict[str, int]:
    return {"pass": 0, "fail": 0, "error": 0, "timeout": 0, "not_run": 0, **given}


# facts, states in KEYS order (first letters: d done, a attention, r ready, w waiting), current step
CASES: dict[str, tuple[Facts, str, str]] = {
    "nothing open": (Facts(), "rwwwww", "project"),
    "no environment": (facts(environments=0, units=0), "arwwww", "project"),
    "unusable environment": (facts(unusable=1, units=0), "arrwww", "project"),
    "new project": (facts(units=0), "drrwww", "build"),
    "never built": (facts(counts=counts(not_run=3)), "ddrrww", "build"),
    "building": (facts(build="running", counts=counts(not_run=3)), "ddrrww", "build"),
    "failed build": (facts(build="failed", counts=counts(not_run=3)), "ddarww", "build"),
    "built, not run": (facts(build="done", counts=counts(not_run=3)), "dddrww", "run"),
    "built, no tests": (facts(build="done"), "dddwww", "run"),
    "running": (facts(build="done", running=True, counts=counts(fail=1)), "dddrwr", "run"),
    "running, never built": (facts(running=True), "ddrrww", "run"),
    "failing tests": (facts(counts=counts(fail=1, error=1, timeout=1)), "ddrawr", "run"),
    "partly run": (facts(counts=counts(**{"pass": 2, "not_run": 1})), "ddrrwr", "run"),
    "low coverage": (facts(build="done", counts=counts(**{"pass": 3}), covered=79, lines=100), "ddddar", "coverage"),
    "at the limit": (facts(build="done", counts=counts(**{"pass": 3}), covered=80, lines=100), "dddddr", "report"),
    "no coverage measured": (facts(build="done", counts=counts(**{"pass": 3})), "ddddwr", "report"),
    "scope never current": (facts(units=0, build="done", covered=9, lines=10), "drdwdr", "report"),
}


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


@pytest.fixture
def page(app: QApplication) -> Iterator[StartPage]:
    widget = StartPage()
    yield widget
    widget.close()
    widget.deleteLater()


@pytest.mark.parametrize(("given", "states", "current"), CASES.values(), ids=CASES.keys())
def test_steps(given: Facts, states: str, current: str) -> None:
    steps = workflow_steps(given)
    assert [step.key for step in steps] == KEYS
    assert "".join(step.state[0] for step in steps) == states
    assert [step.key for step in steps if step.current] == [current]
    assert all(step.detail and not step.detail.startswith("gui.") for step in steps)


def test_details_carry_the_figures() -> None:
    steps = {s.key: s.detail for s in workflow_steps(facts(counts=counts(fail=2, timeout=1), covered=1, lines=3))}
    assert steps["run"].startswith("3 ")
    assert "33.3%" in steps["coverage"]
    assert "80%" in steps["coverage"]
    assert "demo" in steps["project"]


def test_cards_follow_the_facts_in_place(page: StartPage) -> None:
    cards = dict(page.cards)
    page.show_facts(facts(build="failed"))
    assert page.title.text() == "demo"
    assert cards["build"].current and cards["build"].button.property("primary")
    page.show_facts(facts(build="done", counts=counts(not_run=1)))
    assert page.cards == cards
    assert not cards["build"].current
    assert not cards["build"].button.property("primary") and not cards["build"].property("active")
    assert [key for key, card in cards.items() if card.current] == ["run"]
    assert cards["run"].state == "ready" and cards["run"].detail.startswith("1 ")


def test_each_button_emits_its_key(page: StartPage) -> None:
    chosen: list[str] = []
    page.step_chosen.connect(chosen.append)
    for card in page.cards.values():
        card.button.click()
    assert chosen == KEYS
    assert all(card.button.minimumHeight() >= 44 for card in page.cards.values())


def _all_there(page: StartPage) -> bool:
    return all(not card.isHidden() and card.graphicsEffect() is None for card in page.cards.values())


def test_without_motion_the_cards_are_simply_there(page: StartPage) -> None:
    page.show()
    assert _all_there(page)


def test_with_motion_every_card_arrives(page: StartPage, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)
    page.show()
    assert page.cards["report"].graphicsEffect().opacity() == 0.0  # type: ignore[attr-defined]
    QTest.qWait(900)
    assert _all_there(page)


def test_hiding_mid_entrance_leaves_no_card_faded(page: StartPage, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(motion, "reduced", lambda: False)
    page.show()
    QTest.qWait(60)
    page.hide()
    QTest.qWait(600)  # a timer left running would fade a card again
    page.show()
    assert _all_there(page)


@pytest.mark.parametrize(("width", "columns"), [(1000, 3), (600, 2), (360, 1)])
def test_grid_columns_follow_the_width(page: StartPage, width: int, columns: int) -> None:
    page.resize(width, 600)
    page.show()
    QTest.qWait(20)
    assert len({card.x() for card in page.cards.values()}) == columns
    assert all(card.geometry().right() <= width for card in page.cards.values())
