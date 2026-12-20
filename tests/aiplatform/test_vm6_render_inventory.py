"""Tests for aiplatform.vault.migration_check.prepare_notes.

Covers reverse input order, matching obligation links, no mutation of
input mappings, same id in different tables, duplicate id within table,
restricted domain refused by render, missing id, and empty iterator.
"""

import copy
from collections import OrderedDict

import pytest

from aiplatform.vault.migrate import MigrationError
from aiplatform.vault.migration_check import prepare_notes


def _make_row(
    id_val: str = "r1",
    domain: str = "home",
    title: str = "Test Case",
    name: str = "Test Asset",
    status: str = "open",
    **extra: object,
) -> OrderedDict:
    """Build a synthetic row mapping for testing."""
    row: OrderedDict = OrderedDict()
    row["id"] = id_val
    row["domain"] = domain
    row["title"] = title
    row["name"] = name
    row["status"] = status
    row.update(extra)
    return row


def test_empty_iterator_returns_empty_list() -> None:
    """An empty iterable yields an empty list."""
    result = prepare_notes([])
    assert result == []


def test_reverse_input_order_is_sorted() -> None:
    """Rows in reverse order are returned sorted by table then row_id."""
    rows = [
        ("assets", _make_row(id_val="b2", name="Asset B")),
        ("cases", _make_row(id_val="a1", title="Case A")),
        ("assets", _make_row(id_val="a1", name="Asset A")),
        ("cases", _make_row(id_val="b2", title="Case B")),
    ]
    result = prepare_notes(rows)
    assert len(result) == 4
    # Sorted by (table, row_id)
    assert result[0][0] == "assets"
    assert result[0][1] == "a1"
    assert result[1][0] == "assets"
    assert result[1][1] == "b2"
    assert result[2][0] == "cases"
    assert result[2][1] == "a1"
    assert result[3][0] == "cases"
    assert result[3][1] == "b2"


def test_matching_obligation_links() -> None:
    """Obligation rows reference asset slugs correctly."""
    rows = [
        ("assets", _make_row(id_val="a1", name="Laptop")),
        (
            "obligations",
            _make_row(
                id_val="o1",
                title="Warranty",
                asset_id="a1",
                rule="monthly",
            ),
        ),
    ]
    result = prepare_notes(rows)
    assert len(result) == 2
    # The obligation text contains the asset slug
    obligation_text = result[1][3]
    assert "laptop-a1" in obligation_text


def test_no_mutation_of_input_mappings() -> None:
    """Input row mappings are not mutated by prepare_notes."""
    original = _make_row(id_val="r1", title="Original")
    rows = [("cases", original)]
    original_copy = copy.deepcopy(original)
    prepare_notes(rows)
    assert original == original_copy


def test_same_id_in_different_tables() -> None:
    """Same id in different tables is allowed."""
    rows = [
        ("cases", _make_row(id_val="x1", title="Case X")),
        ("assets", _make_row(id_val="x1", name="Asset X")),
    ]
    result = prepare_notes(rows)
    assert len(result) == 2


def test_duplicate_id_within_table_raises() -> None:
    """Duplicate id within the same table raises MigrationError."""
    rows = [
        ("cases", _make_row(id_val="r1", title="Case A")),
        ("cases", _make_row(id_val="r1", title="Case B")),
    ]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_restricted_domain_refused() -> None:
    """A restricted domain is refused by render."""
    rows = [
        ("cases", _make_row(domain="restricted", id_val="r1", title="Bad")),
    ]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_missing_id_raises() -> None:
    """A row with a missing id raises MigrationError."""
    row: OrderedDict = OrderedDict()
    row["domain"] = "home"
    row["title"] = "No ID"
    row["name"] = "No Name"
    rows = [("cases", row)]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_none_id_raises() -> None:
    """A row with a None id raises MigrationError."""
    row = _make_row(id_val=None, title="None ID")
    rows = [("cases", row)]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_empty_id_raises() -> None:
    """A row with an empty string id raises MigrationError."""
    row = _make_row(id_val="", title="Empty ID")
    rows = [("cases", row)]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_whitespace_only_id_raises() -> None:
    """A row with a whitespace-only id raises MigrationError."""
    row = _make_row(id_val="   ", title="Whitespace ID")
    rows = [("cases", row)]
    with pytest.raises(MigrationError):
        prepare_notes(rows)


def test_single_row() -> None:
    """A single row is rendered and returned."""
    rows = [("cases", _make_row(id_val="r1", title="Single"))]
    result = prepare_notes(rows)
    assert len(result) == 1
    assert result[0][0] == "cases"
    assert result[0][1] == "r1"
    assert result[0][2].endswith(".md")
    assert "Single" in result[0][3]


def test_generator_input_is_materialized() -> None:
    """Generator inputs are consumed exactly once."""

    def gen():
        yield ("cases", _make_row(id_val="r1", title="Gen"))

    result = prepare_notes(gen())
    assert len(result) == 1


def test_unknown_table_raises() -> None:
    """A sentinel unknown table raises MigrationError."""
    row = _make_row(id_val="r1", title="Unknown")
    rows = [("unknown_table", row)]
    with pytest.raises(MigrationError) as exc_info:
        prepare_notes(rows)
    assert str(exc_info.value) == "invalid migration entry"


def test_disallowed_domain_raises() -> None:
    """A sentinel disallowed domain raises MigrationError."""
    row = _make_row(domain="forbidden", id_val="r1", title="Forbidden")
    rows = [("cases", row)]
    with pytest.raises(MigrationError) as exc_info:
        prepare_notes(rows)
    assert str(exc_info.value) == "invalid migration entry"


def test_missing_title_raises() -> None:
    """A missing required title raises MigrationError."""
    row: OrderedDict = OrderedDict()
    row["id"] = "r1"
    row["domain"] = "home"
    row["name"] = "No Title"
    rows = [("cases", row)]
    with pytest.raises(MigrationError) as exc_info:
        prepare_notes(rows)
    assert str(exc_info.value) == "invalid migration entry"
