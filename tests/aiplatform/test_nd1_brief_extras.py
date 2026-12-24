"""Tests for extras: nudges and renewals."""

import sqlite3
from datetime import UTC, date, datetime

import pytest

from aiplatform.aivault import extras
from aiplatform.vault.index import Index

TODAY = date(2026, 6, 15)


def _make_index() -> Index:
    """Build an in-memory index and migrate it."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    idx = Index(conn)
    idx.migrate()
    return idx


def _insert_note(  # noqa: PLR0913, PLR0917
    conn: sqlite3.Connection,
    rel: str,
    note_type: str,
    title: str,
    area: str | None,
    status: str | None,
    next_action: str | None,
    updated: str | None,
    mtime: float,
    body: str,
) -> None:
    """Insert a row into the notes table directly."""
    conn.execute(
        """
        INSERT INTO notes (rel, type, title, area, status, next_action, updated, mtime, body)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (rel, note_type, title, area, status, next_action, updated, mtime, body),
    )


def _mtime(days_ago: int) -> float:
    """Return a UTC mtime timestamp for the given number of days ago."""
    dt = datetime(2026, 6, 15) - __import__("datetime").timedelta(days=days_ago)
    return dt.replace(tzinfo=UTC).timestamp()


class TestNudges:
    """Tests for the nudges function."""

    def test_touched_3_days_ago_is_in(self) -> None:
        """A task touched 3 days ago is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/one.md",
            note_type="task",
            title="Fix the thing",
            area="work",
            status="active",
            next_action="Review the PR",
            updated=None,
            mtime=_mtime(3),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["title"] == "Fix the thing"
        assert result[0]["when"] == "2026-06-12"

    def test_touched_13_days_ago_is_in(self) -> None:
        """A task touched 13 days ago is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/two.md",
            note_type="task",
            title="Old task",
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(13),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-06-02"

    def test_touched_2_days_ago_is_out(self) -> None:
        """A task touched 2 days ago is not included (too recent)."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/three.md",
            note_type="task",
            title="Recent task",
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(2),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_touched_14_days_ago_is_out(self) -> None:
        """A task touched 14 days ago is not included (too stale)."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/four.md",
            note_type="task",
            title="Stale task",
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(14),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_old_updated_with_recent_mtime_is_out(self) -> None:
        """An old updated with a recent mtime is out (mtime wins, but updated is older)."""
        idx = _make_index()
        conn = idx.conn
        # updated is 20 days ago, mtime is yesterday -> last_date = yesterday -> out
        _insert_note(
            conn,
            rel="tasks/five.md",
            note_type="task",
            title="Mixed dates",
            area="work",
            status="active",
            next_action="Do it",
            updated="2026-06-01",
            mtime=_mtime(1),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_old_mtime_with_recent_updated_is_out(self) -> None:
        """An old mtime with a recent updated is out (updated wins, but mtime is older)."""
        idx = _make_index()
        conn = idx.conn
        # mtime is 20 days ago, updated is yesterday -> last_date = yesterday -> out
        _insert_note(
            conn,
            rel="tasks/six.md",
            note_type="task",
            title="Mixed dates 2",
            area="work",
            status="active",
            next_action="Do it",
            updated="2026-06-14",
            mtime=_mtime(20),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_status_waiting_is_out(self) -> None:
        """A task with status 'waiting' is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/waiting.md",
            note_type="task",
            title="Waiting task",
            area="work",
            status="waiting",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_status_done_is_out(self) -> None:
        """A task with status 'done' is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/done.md",
            note_type="task",
            title="Done task",
            area="work",
            status="done",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_status_null_is_out(self) -> None:
        """A task with NULL status is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/null.md",
            note_type="task",
            title="Null status task",
            area="work",
            status=None,
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_project_is_out(self) -> None:
        """A project is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="projects/one.md",
            note_type="project",
            title="A project",
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_no_next_action_no_waiting_line_is_out(self) -> None:
        """A task with no next_action and no waiting_on_owner line is out."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/plain.md",
            note_type="task",
            title="Plain task",
            area="work",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0

    def test_no_next_action_but_waiting_on_owner_is_in(self) -> None:
        """A task with no next_action but waiting_on_owner in body is in."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/waiting.md",
            note_type="task",
            title="Waiting on owner task",
            area="work",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(5),
            body="- status: waiting_on_owner\nSome notes",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["title"] == "Waiting on owner task"

    def test_waiting_on_owner_in_middle_of_sentence_is_out(self) -> None:
        """The phrase in the middle of a sentence is not matched."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/middle.md",
            note_type="task",
            title="Middle phrase",
            area="work",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(5),
            body="Someone said status: waiting_on_owner and left",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 0


class TestRenewals:
    """Tests for the renewals function."""

    def test_30_days_ago_is_in(self) -> None:
        """A warranty ending 30 days ago is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/one.md",
            note_type="asset",
            title="Old laptop",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(30),
            body="- warranty_end: 2026-05-16\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-05-16"

    def test_today_is_in(self) -> None:
        """A warranty ending today is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/two.md",
            note_type="asset",
            title="Current laptop",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-06-15"

    def test_30_days_ahead_is_in(self) -> None:
        """A warranty ending 30 days ahead is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/three.md",
            note_type="asset",
            title="Future laptop",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-07-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-07-15"

    def test_31_days_ago_is_out(self) -> None:
        """A warranty ending 31 days ago is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/four.md",
            note_type="asset",
            title="Very old laptop",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(31),
            body="- warranty_end: 2026-05-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_31_days_ahead_is_out(self) -> None:
        """A warranty ending 31 days ahead is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/five.md",
            note_type="asset",
            title="Far future laptop",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-07-16\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_task_with_warranty_line_is_out(self) -> None:
        """A task with a warranty_end line is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/warranty.md",
            note_type="task",
            title="Task with warranty",
            area="work",
            status="active",
            next_action="Check warranty",
            updated=None,
            mtime=_mtime(5),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_warranty_end_soon_is_out(self) -> None:
        """A warranty_end with 'soon' is not included and raises nothing."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/soon.md",
            note_type="asset",
            title="Soon warranty",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: soon\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_warranty_end_invalid_date_is_out(self) -> None:
        """An invalid warranty_end date is not included and raises nothing."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/invalid.md",
            note_type="asset",
            title="Invalid warranty",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-02-31\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_status_none_is_in(self) -> None:
        """An asset with status None is included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/null_status.md",
            note_type="asset",
            title="Null status asset",
            area="hardware",
            status=None,
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-06-15"

    def test_status_done_is_out(self) -> None:
        """An asset with status 'done' is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/done.md",
            note_type="asset",
            title="Done asset",
            area="hardware",
            status="done",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_status_dropped_is_out(self) -> None:
        """An asset with status 'dropped' is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/dropped.md",
            note_type="asset",
            title="Dropped asset",
            area="hardware",
            status="dropped",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 0

    def test_no_area_with_hidden_area_is_in(self) -> None:
        """An asset with no area is included even when some areas are hidden."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/noarea.md",
            note_type="asset",
            title="No area asset",
            area=None,
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nSome notes",
        )
        result = extras.renewals(conn, ["secret"], TODAY)
        assert len(result) == 1
        assert result[0]["area"] == ""

    def test_two_warranty_lines_invalid_then_valid(self) -> None:
        """First line has invalid date 2026-02-31, second has valid 2026-06-10.

        The second must be used.
        """
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/two_lines.md",
            note_type="asset",
            title="Two warranty lines",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-02-31\n- warranty_end: 2026-06-10\nSome notes",
        )
        result = extras.renewals(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["when"] == "2026-06-10"


class TestBoth:
    """Shared tests for both nudges and renewals."""

    def test_hidden_area_is_out(self) -> None:
        """A note in a hidden area is not included."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/hidden.md",
            note_type="task",
            title="Hidden task",
            area="secret",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, ["secret"], TODAY)
        assert len(result) == 0

    def test_no_area_with_hidden_area_is_in(self) -> None:
        """A task with no area is included even when some areas are hidden."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/noarea.md",
            note_type="task",
            title="No area task",
            area=None,
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, ["secret"], TODAY)
        assert len(result) == 1
        assert result[0]["area"] == ""

    def test_no_area_returns_empty_string(self) -> None:
        """A note with no area returns area as empty string."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/noarea.md",
            note_type="task",
            title="No area task",
            area=None,
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        assert result[0]["area"] == ""

    def test_long_title_is_cut(self) -> None:
        """A 5,000-character title comes back with 120 characters."""
        idx = _make_index()
        conn = idx.conn
        long_title = "A" * 5000
        _insert_note(
            conn,
            rel="tasks/long.md",
            note_type="task",
            title=long_title,
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        assert len(result[0]["title"]) == 120

    def test_extras_max_limits_results(self) -> None:
        """With EXTRAS_MAX patched to 2, three matches give the first two in order."""
        idx = _make_index()
        conn = idx.conn
        # Insert three tasks that would match
        for i in range(3):
            _insert_note(
                conn,
                rel=f"tasks/max{i}.md",
                note_type="task",
                title=f"Task {i}",
                area="work",
                status="active",
                next_action="Do it",
                updated=None,
                mtime=_mtime(5),
                body="Some body",
            )
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(extras, "EXTRAS_MAX", 2)
            result = extras.nudges(conn, [], TODAY)
            assert len(result) == 2
            assert result[0]["title"] == "Task 0"
            assert result[1]["title"] == "Task 1"

    def test_no_body_in_repr(self) -> None:
        """No body text is in repr of either answer."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="tasks/body.md",
            note_type="task",
            title="Body test",
            area="work",
            status="active",
            next_action="Do it",
            updated=None,
            mtime=_mtime(5),
            body="This is secret body text that should not appear",
        )
        result = extras.nudges(conn, [], TODAY)
        repr_str = repr(result)
        assert "secret" not in repr_str
        assert "body text" not in repr_str

    def test_when_is_later_of_updated_and_mtime(self) -> None:
        """When updated is 10 days ago and mtime is 4 days ago, when is the later (mtime)."""
        idx = _make_index()
        conn = idx.conn
        # updated is 10 days ago, mtime is 4 days ago
        # The later date is mtime (4 days ago), which is within the nudge range
        _insert_note(
            conn,
            rel="tasks/when.md",
            note_type="task",
            title="When test",
            area="work",
            status="active",
            next_action="Do it",
            updated=(TODAY - __import__("datetime").timedelta(days=10)).isoformat(),
            mtime=_mtime(4),
            body="Some body",
        )
        result = extras.nudges(conn, [], TODAY)
        assert len(result) == 1
        # mtime is 4 days ago, which is within NUDGE_AFTER_DAYS(3) to NUDGE_UNTIL_DAYS(14)
        assert result[0]["when"] == (TODAY - __import__("datetime").timedelta(days=4)).isoformat()

    def test_no_body_in_renewals_repr(self) -> None:
        """No body text is in repr of renewals answer."""
        idx = _make_index()
        conn = idx.conn
        _insert_note(
            conn,
            rel="assets/body.md",
            note_type="asset",
            title="Body test asset",
            area="hardware",
            status="active",
            next_action=None,
            updated=None,
            mtime=_mtime(1),
            body="- warranty_end: 2026-06-15\nThis is secret body text",
        )
        result = extras.renewals(conn, [], TODAY)
        repr_str = repr(result)
        assert "secret" not in repr_str
        assert "body text" not in repr_str
