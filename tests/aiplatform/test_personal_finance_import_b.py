"""Tests for finance_import.fingerprints and import_statement edge cases (spec 20.9)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.finance_import import (
    ParsedRow,
    ParsedStatement,
    fingerprints,
    import_statement,
)
from tests.aiplatform.restricted_world import account, world


def test_fingerprints_two_identical_rows():
    """Two identical rows give two different keys (different occurrence numbers)."""
    row = ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1)
    keys = fingerprints([row, row])
    assert keys[0] != keys[1]


def test_fingerprints_same_rows_another_list():
    """The same rows in another list give the same keys."""
    rows = (
        ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
        ParsedRow(date="2026-11-02", amount_cents=-1200, payee="Lunch", source_row=2),
    )
    keys1 = fingerprints(rows)
    keys2 = fingerprints(rows)
    assert keys1 == keys2


def test_fingerprints_payee_normalization():
    """Payee '  COFFEE   shop ' and 'coffee shop' give the same key."""
    row1 = ParsedRow(date="2026-11-01", amount_cents=-500, payee="  COFFEE   shop ", source_row=1)
    row2 = ParsedRow(date="2026-11-01", amount_cents=-500, payee="coffee shop", source_row=1)
    assert fingerprints([row1]) == fingerprints([row2])


def test_overlap_second_statement():
    """A second statement with 2 overlapping rows and 1 new row adds 1 and duplicates 2."""
    r = world()
    account(r, "me", "a1")

    # First import: 2 rows
    stmt1 = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-02", amount_cents=-1200, payee="Lunch", source_row=2),
        ),
    )
    sha1 = "a" * 64
    result1 = import_statement(
        r,
        "a1",
        stmt1,
        source_file="stmt.csv",
        source_sha256=sha1,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result1.rows_added == 2

    # Second import: 2 overlapping + 1 new
    stmt2 = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-02", amount_cents=-1200, payee="Lunch", source_row=2),
            ParsedRow(date="2026-11-03", amount_cents=-300, payee="Bus", source_row=3),
        ),
    )
    sha2 = "b" * 64
    result2 = import_statement(
        r,
        "a1",
        stmt2,
        source_file="stmt2.csv",
        source_sha256=sha2,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result2.rows_read == 3
    assert result2.rows_added == 1
    assert result2.rows_duplicate == 2


def test_duplicate_coffees_in_statement():
    """Two identical coffees in one statement are both added; later exports add none or one."""
    r = world()
    account(r, "me", "a1")

    # First import: two identical coffees
    stmt1 = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=2),
        ),
    )
    sha1 = "a" * 64
    result1 = import_statement(
        r,
        "a1",
        stmt1,
        source_file="stmt.csv",
        source_sha256=sha1,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result1.rows_added == 2

    # Second import: same two coffees (same rows, different hash)
    stmt2 = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=2),
        ),
    )
    sha2 = "b" * 64
    result2 = import_statement(
        r,
        "a1",
        stmt2,
        source_file="stmt2.csv",
        source_sha256=sha2,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result2.rows_added == 0

    # Third import: three identical coffees
    stmt3 = ParsedStatement(
        rows=(
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=1),
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=2),
            ParsedRow(date="2026-11-01", amount_cents=-500, payee="Coffee", source_row=3),
        ),
    )
    sha3 = "c" * 64
    result3 = import_statement(
        r,
        "a1",
        stmt3,
        source_file="stmt3.csv",
        source_sha256=sha3,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result3.rows_added == 1


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["2026-11-01", "2026-11-02", "2026-11-03"]),
            st.sampled_from([-500, -1200]),
            st.sampled_from(["Coffee", "Lunch"]),
        ),
        min_size=0,
        max_size=20,
    )
)
@settings(max_examples=100)
def test_hypothesis_duplicate_import(rows_data):
    """Importing the same rows twice with different hashes adds 0 on the second import."""
    r = world()
    account(r, "me", "a1")

    rows = tuple(
        ParsedRow(date=d, amount_cents=a, payee=p, source_row=i + 1)
        for i, (d, a, p) in enumerate(rows_data)
    )
    stmt = ParsedStatement(rows=rows)

    # First import
    sha1 = "a" * 64
    result1 = import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt.csv",
        source_sha256=sha1,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result1.rows_added == len(rows_data)

    # Second import with same rows, different hash
    sha2 = "b" * 64
    result2 = import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt2.csv",
        source_sha256=sha2,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result2.rows_added == 0

    # Store holds exactly len(rows) transactions
    count = r.conn.execute("SELECT COUNT(*) FROM transactions WHERE account_id = 'a1'").fetchone()[
        0
    ]
    assert count == len(rows_data)


def test_empty_statement():
    """Empty statement: counts 0/0/0, batch row written."""
    r = world()
    account(r, "me", "a1")

    stmt = ParsedStatement(rows=())
    sha = "a" * 64
    result = import_statement(
        r,
        "a1",
        stmt,
        source_file="stmt.csv",
        source_sha256=sha,
        fmt="csv",
        actor="owner",
        imported="2026-12-10T08:00:00Z",
    )
    assert result.rows_read == 0
    assert result.rows_added == 0
    assert result.rows_duplicate == 0

    # Batch row should still be written
    batch = r.conn.execute(
        "SELECT * FROM import_batches WHERE id = ?", (result.batch_id,)
    ).fetchone()
    assert batch is not None
    assert batch["rows_read"] == 0
    assert batch["rows_added"] == 0
    assert batch["rows_duplicate"] == 0
