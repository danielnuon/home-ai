"""The plain report names accounts that don't cover the whole month (om2). Values are made up."""

import pytest

from aiplatform.personal.monthly import collect, render
from aiplatform.personal.store import Records
from tests.aiplatform.restricted_world import account, balance, txn, world


@pytest.fixture
def store() -> Records:
    """The Owner with one card."""
    records = world()
    account(records, "me", "card", "credit")
    return records


def _statements(store: Records) -> str:
    text = render(collect(store.conn, "me", "2026-11"), "Me")
    return text.split("## Statements\n")[1].split("\n## ")[0]


def test_a_statement_that_stops_on_the_12th(store: Records) -> None:
    """Half a month isn't "all in"; the next statement completes it."""
    txn(store, "card", "2026-10-20", -500)
    txn(store, "card", "2026-11-12", -500)
    assert _statements(store) == "- Bank: no full month yet (last import never)"
    txn(store, "card", "2026-12-10", -500)
    assert _statements(store) == "All statements are in."


def test_an_account_that_starts_later_is_not_waited_for(store: Records) -> None:
    """Its first row comes after the month."""
    txn(store, "card", "2026-12-10", -500)
    assert _statements(store) == "All statements are in."


def test_a_card_out_of_use_is_not_waited_for(store: Records) -> None:
    """At 0 with nothing in the month or the two before."""
    txn(store, "card", "2026-06-10", -500)
    balance(store, "card", "2026-07-01", 0)
    assert _statements(store) == "All statements are in."


def test_nothing_imported_is_still_named(store: Records) -> None:
    """An account without a single row has no dates to go by."""
    assert _statements(store) == "- Bank: no full month yet (last import never)"
