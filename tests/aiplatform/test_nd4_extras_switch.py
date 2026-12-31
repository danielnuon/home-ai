"""Tests for the extras switch in run_daily and run_weekly (nd4).

Imports helpers from the bv5 tests and verifies that extras is wired in
only after the move, and called with the run's own today.
"""

import datetime as dt
import json
from pathlib import Path

from aiplatform.personal import brief_job, vault_extras
from aiplatform.vault.cutover import MARKER
from aiplatform.vault.notes import Note
from tests.aiplatform.test_bv5_after_move import add_due_case
from tests.aiplatform.test_bv5_after_week import _setup_db


def _make_extras_note(
    rel: str,
    note_type: str,
    title: str,
    area: str = "",
    status: str = "active",
    due: dt.date | None = None,
) -> Note:
    """A minimal note for testing, matching bv5_after_move's _make_note."""
    from aiplatform.tool_server.identity import DataClass

    return Note(
        rel=rel,
        cls=DataClass.INTERNAL,
        type=note_type,
        title=title,
        area=area or None,
        status=status,
        due=due,
    )


def _find_nudge(brief_json: dict, title: str) -> bool:
    """Whether exactly one nudge has the title, under the Me group."""
    me_groups = (
        g
        for g in brief_json["brief"]["groups"]
        if g["principal"] == "me" and g["display_name"] == "Me"
    )
    return sum(n["title"] == title for g in me_groups for n in g.get("nudges", [])) == 1


class TestExtrasNotCalledBeforeMove:
    """extras must not be called when the move marker is absent."""

    def test_extras_not_called_without_marker(self, tmp_path: Path) -> None:
        """Without the cutover marker, extras callback must never fire."""
        db = tmp_path / "personal.db"
        brief_dir = tmp_path / "briefs"
        brief_dir.mkdir()

        add_due_case(db)

        def extras_raises(today: dt.date) -> None:
            raise AssertionError("extras must not be called before move")

        brief_job.run_daily(
            dt.date(2026, 12, 5),
            db=db,
            folder=brief_dir,
            extras=extras_raises,
        )

        brief_data = (brief_dir / "daily-2026-12-05.json").read_text()
        brief_json = json.loads(brief_data)
        assert "brief" in brief_json
        assert brief_job.run_weekly(
            dt.date(2026, 12, 6), db=db, folder=brief_dir, extras=extras_raises
        ).startswith("weekly review for 2026-12-06")


class TestExtrasCalledAfterMove:
    """After the move, extras is called and its results are wired in."""

    def test_nudge_in_brief_after_move(self, tmp_path: Path) -> None:
        """A nudge from extras appears once under Me in the brief."""
        db = tmp_path / "personal.db"
        brief_dir = tmp_path / "briefs"
        brief_dir.mkdir()

        add_due_case(db)
        (tmp_path / MARKER.name).write_text("{}")

        today = dt.date(2026, 12, 5)

        call_today: list[dt.date] = []

        def vault_cb() -> tuple[Note, ...]:
            return (
                _make_extras_note(
                    "notes/task.md",
                    "task",
                    "Vault test case bv5",
                    "work",
                    due=today,
                ),
            )

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            call_today.append(today_arg)
            item = vault_extras.Item(
                "Reminder nudge",
                today_arg.isoformat(),
                "internal/notes/remind.md",
                "work",
            )
            return vault_extras.Extras(nudges=(item,), renewals=())

        brief_job.run_daily(
            today,
            db=db,
            folder=brief_dir,
            vault=vault_cb,
            extras=extras_cb,
        )

        assert call_today == [today], "extras must be called with run's today"

        brief_data = (brief_dir / "daily-2026-12-05.json").read_text()
        brief_json = json.loads(brief_data)

        assert _find_nudge(brief_json, "Reminder nudge"), "nudge must appear under Me in the brief"

    def test_warranty_in_weekly_after_move(self, tmp_path: Path) -> None:
        """A warranty from extras appears in the weekly review after move."""
        today = dt.date(2026, 1, 11)
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        _setup_db(db)
        marker.write_text(json.dumps({"version": 1, "total": 0}))

        call_today: list[dt.date] = []

        def vault_cb() -> tuple[Note, ...]:
            return ()

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            call_today.append(today_arg)
            item = vault_extras.Item(
                "Vault warranty",
                today_arg.isoformat(),
                "internal/notes/warranty.md",
                "tech",
            )
            return vault_extras.Extras(nudges=(), renewals=(item,))

        brief_job.run_weekly(
            today,
            db=db,
            folder=folder,
            vault=vault_cb,
            extras=extras_cb,
        )

        assert call_today == [today], "extras must be called with run's today"

        brief_path = folder / f"weekly-{today.isoformat()}.json"
        data = json.loads(brief_path.read_text())
        review_data = data["review"]

        vault_warranty_found = False
        for r in review_data["renewals"]:
            if r["title"] == "Vault warranty":
                vault_warranty_found = True
        assert vault_warranty_found, "vault warranty must appear in weekly review"

        old_warranty_found = False
        for r in review_data["renewals"]:
            if r["title"] == "Laptop warranty ends":
                old_warranty_found = True
        assert not old_warranty_found, (
            "old database warranty must not appear after extras overrides"
        )

    def test_extras_none_brief_has_vault_extras_line(self, tmp_path: Path) -> None:
        """When extras returns None, the brief has the vault-extras ref line."""
        db = tmp_path / "personal.db"
        brief_dir = tmp_path / "briefs"
        brief_dir.mkdir()

        add_due_case(db)
        (tmp_path / MARKER.name).write_text("{}")

        today = dt.date(2026, 12, 5)

        def vault_cb() -> tuple[Note, ...]:
            return (
                _make_extras_note(
                    "notes/task.md",
                    "task",
                    "Vault test case bv5",
                    "work",
                    due=today,
                ),
            )

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            return None

        brief_job.run_daily(
            today,
            db=db,
            folder=brief_dir,
            vault=vault_cb,
            extras=extras_cb,
        )

        brief_data = (brief_dir / "daily-2026-12-05.json").read_text()
        brief_json = json.loads(brief_data)

        extras_down_found = False
        for approval in brief_json["brief"]["approvals"]:
            if approval["ref"] == "vault-extras":
                extras_down_found = True
        assert extras_down_found, "vault-extras line must be present when extras returns None"

    def test_vault_none_extras_none_only_vault_ref(self, tmp_path: Path) -> None:
        """When vault returns None and extras returns None, only vault line."""
        db = tmp_path / "personal.db"
        brief_dir = tmp_path / "briefs"
        brief_dir.mkdir()

        add_due_case(db)
        (tmp_path / MARKER.name).write_text("{}")

        today = dt.date(2026, 12, 5)

        def vault_cb() -> tuple[Note, ...] | None:
            return None

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            return None

        brief_job.run_daily(
            today,
            db=db,
            folder=brief_dir,
            vault=vault_cb,
            extras=extras_cb,
        )

        brief_data = (brief_dir / "daily-2026-12-05.json").read_text()
        brief_json = json.loads(brief_data)

        vault_line_count = 0
        for approval in brief_json["brief"]["approvals"]:
            if approval["ref"] == "vault":
                vault_line_count += 1
        assert vault_line_count == 1, "exactly one vault line when both are None"
        refs = [approval["ref"] for approval in brief_json["brief"]["approvals"]]
        assert "vault-extras" not in refs

    def test_extras_daily_called_with_today(self, tmp_path: Path) -> None:
        """extras is called with the run's own today in run_daily."""
        db = tmp_path / "personal.db"
        brief_dir = tmp_path / "briefs"
        brief_dir.mkdir()

        add_due_case(db)
        (tmp_path / MARKER.name).write_text("{}")

        today = dt.date(2026, 12, 5)

        call_today: list[dt.date] = []

        def vault_cb() -> tuple[Note, ...]:
            return ()

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            call_today.append(today_arg)
            return None

        brief_job.run_daily(
            today,
            db=db,
            folder=brief_dir,
            vault=vault_cb,
            extras=extras_cb,
        )

        assert call_today == [today]

    def test_extras_weekly_called_with_today(self, tmp_path: Path) -> None:
        """extras is called with the run's own today in run_weekly."""
        today = dt.date(2026, 1, 11)
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        _setup_db(db)
        marker.write_text(json.dumps({"version": 1, "total": 0}))

        call_today: list[dt.date] = []

        def vault_cb() -> tuple[Note, ...]:
            return ()

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            call_today.append(today_arg)
            return None

        brief_job.run_weekly(
            today,
            db=db,
            folder=folder,
            vault=vault_cb,
            extras=extras_cb,
        )

        assert call_today == [today]

    def test_weekly_keeps_old_warranty_when_extras_none(self, tmp_path: Path) -> None:
        """Weekly review keeps the old database's warranty line when extras returns None."""
        today = dt.date(2026, 1, 11)
        db = tmp_path / "personal.db"
        marker = tmp_path / "vault-cutover.json"
        folder = tmp_path / "briefs"

        _setup_db(db)
        marker.write_text(json.dumps({"version": 1, "total": 0}))

        def vault_cb() -> tuple[Note, ...]:
            return ()

        def extras_cb(today_arg: dt.date) -> vault_extras.Extras | None:
            return None

        brief_job.run_weekly(
            today,
            db=db,
            folder=folder,
            vault=vault_cb,
            extras=extras_cb,
        )

        brief_path = folder / f"weekly-{today.isoformat()}.json"
        data = json.loads(brief_path.read_text())
        review_data = data["review"]

        old_warranty_found = False
        for r in review_data["renewals"]:
            if r["title"] == "Laptop warranty ends":
                old_warranty_found = True
        assert old_warranty_found, "old database warranty must appear when extras returns None"
