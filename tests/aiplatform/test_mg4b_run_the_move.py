"""The dry run and the real run of the move to the vault, with a stand-in child (mg4b)."""

import json
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from aiplatform.personal import store
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import cutover, layout, migration_run, migration_write
from aiplatform.vault.migrate import MigrationError

SECRET = "secret-sentinel"
STAMPS = ("2026-01-01T00:00:00", "2026-01-02T00:00:00")
Done = subprocess.CompletedProcess[bytes]


def _case(conn: sqlite3.Connection, row_id: str) -> None:
    """One open case."""
    conn.execute(
        "INSERT INTO cases (id, domain, principal, title, source, created, updated) "
        "VALUES (?, 'home', 'me', ?, 'owner', ?, ?)",
        (row_id, f"{SECRET} {row_id}", *STAMPS),
    )


class Desk:
    """A database, an empty vault, a marker path and a child that records its calls."""

    def __init__(self, folder: Path, *, rows: bool = True) -> None:
        """Two cases and a project, or no rows at all."""
        folder.mkdir(exist_ok=True)
        self.db, self.root = folder / "personal.db", folder / "Vault"
        self.marker = folder / "cutover.json"
        for sub in layout.SUBDIRS[DataClass.INTERNAL]:
            (self.root / "internal" / sub).mkdir(parents=True)
        conn = self.open()
        store.migrate(conn)
        conn.execute("INSERT INTO principals VALUES ('me', 'Me', 'self', NULL)")
        if rows:
            _case(conn, "c1")
            _case(conn, "c2")
            conn.execute(
                "INSERT INTO projects (id, domain, principal, name, status, created, updated) "
                "VALUES ('p1', 'home', 'me', 'Shed', 'open', ?, ?)",
                STAMPS,
            )
        conn.close()
        self.calls: list[list[str]] = []
        self.after: Callable[[Done], Done] = lambda done: done

    def open(self) -> sqlite3.Connection:
        """A connection that saves at once."""
        return sqlite3.connect(self.db, isolation_level=None)

    def child(self, argv: list[str], data: bytes) -> Done:
        """Write the notes as the real child does, then let the test change the outcome."""
        self.calls.append(argv)
        asked = migration_write._request(data)
        assert asked is not None
        moved = migration_write.set_aside(*asked)
        counts = migration_write.write_notes(*asked)
        line = json.dumps({"ok": True, "counts": counts, "set_aside": moved}) + "\n"
        return self.after(subprocess.CompletedProcess(argv, 0, line.encode(), b""))

    def run(self, *, apply: bool, running: Callable[[], bool] = lambda: False) -> dict[str, object]:
        """The command's work, without a real child or socket."""
        return migration_run.run(
            self.db,
            self.root,
            self.marker,
            apply=apply,
            child=self.child,
            writer_running=running,
        )

    def refusal(self, *, apply: bool = True, running: Callable[[], bool] = lambda: False) -> str:
        """The sentence the run stops with; it holds nothing of a row or of the child's words."""
        with pytest.raises(MigrationError) as caught:
            self.run(apply=apply, running=running)
        assert SECRET not in str(caught.value)
        assert caught.value.__context__ is None or caught.value.__suppress_context__
        return str(caught.value)

    def notes(self) -> int:
        """How many notes the vault holds, without the copies that were set aside."""
        return len([rel for rel in self.names() if "stopped-move-" not in rel])

    def names(self) -> list[str]:
        """Every note's path in the internal class."""
        top = self.root / "internal"
        return sorted(str(p.relative_to(top)) for p in top.rglob("*.md"))


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    """Three records and an empty vault."""
    return Desk(tmp_path)


COUNTS = {"assets": 0, "cases": 2, "leads": 0, "obligations": 0, "projects": 1}


def test_a_dry_run_writes_nothing(desk: Desk) -> None:
    """Counts only; it doesn't even start the child."""
    before = desk.db.read_bytes()
    summary = desk.run(apply=False)
    assert (summary["applied"], summary["total"], summary["counts"]) == (False, 3, COUNTS)
    assert set(summary) == {"version", "counts", "total", "bytes", "applied"}
    assert (desk.calls, desk.notes(), desk.marker.exists()) == ([], 0, False)
    assert desk.db.read_bytes() == before


def test_the_real_run_writes_the_notes_and_then_the_marker(desk: Desk) -> None:
    """The child is this Python, cut off from the user's own packages and settings."""
    before = desk.db.read_bytes()

    def no_marker_yet(done: Done) -> Done:
        assert not desk.marker.exists()
        return done

    desk.after = no_marker_yet
    summary = desk.run(apply=True)
    assert (summary["applied"], summary["total"], summary["set_aside"]) == (True, 3, 0)
    assert desk.calls == [[sys.executable, "-I", "-m", "aiplatform.vault.migration_write"]]
    assert desk.notes() == 3
    marker = json.loads(desk.marker.read_text())
    assert (marker["counts"], marker["total"]) == (COUNTS, 3)
    assert marker["migrated_at"].endswith("+00:00")
    assert desk.db.read_bytes() == before


def _printed(text: str, code: int = 0) -> Callable[[Done], Done]:
    """A child that ends with this output and exit status, and complains on stderr."""
    return lambda done: subprocess.CompletedProcess(done.args, code, text.encode(), SECRET.encode())


OK = json.dumps({"ok": True, "counts": COUNTS, "set_aside": 0})
FAILED = "The vault writer failed; nothing was switched over."
DIFFER = "The vault writer's counts differ; nothing was switched over."


@pytest.mark.parametrize(
    ("text", "code", "said"),
    [
        (OK, 1, FAILED),
        ("", 0, FAILED),
        (SECRET, 0, FAILED),
        (OK + OK, 0, FAILED),
        ("[" * 100_000, 0, FAILED),
        (json.dumps([SECRET]), 0, FAILED),
        (json.dumps({"ok": False, "error": SECRET}), 0, FAILED),
        (json.dumps({"ok": 1, "counts": COUNTS}), 0, FAILED),
        (json.dumps({"ok": True, "counts": COUNTS}), 0, FAILED),
        (json.dumps({"ok": True, "counts": COUNTS, "set_aside": SECRET}), 0, FAILED),
        (json.dumps({"ok": True, "set_aside": 0}), 0, DIFFER),
        (json.dumps({"ok": True, "counts": COUNTS | {"cases": 1}, "set_aside": 0}), 0, DIFFER),
    ],
)
def test_a_child_that_failed_switches_nothing(desk: Desk, text: str, code: int, said: str) -> None:
    """No marker, and a second run then finishes the first."""
    desk.after = _printed(text, code)
    assert desk.refusal() == said
    assert not desk.marker.exists()
    desk.after = lambda done: done
    assert desk.run(apply=True)["applied"] is True
    assert desk.notes() == 3


@pytest.mark.parametrize("apply", [False, True])
def test_it_runs_once(desk: Desk, apply: bool) -> None:
    """Anything at the marker's path counts, also a broken file."""
    desk.marker.write_text("")
    assert desk.refusal(apply=apply) == "The records were already moved."
    assert desk.calls == []


@pytest.mark.parametrize("apply", [False, True])
def test_a_missing_database_is_not_made(desk: Desk, apply: bool) -> None:
    """SQLite would make an empty file, and an empty store looks like a finished move."""
    desk.db.unlink()
    assert desk.refusal(apply=apply) == "There is no personal.db at that path."
    assert not desk.db.exists()


def test_an_empty_store_is_moved_too(tmp_path: Path) -> None:
    """Nothing to move is still a switch to the vault."""
    desk = Desk(tmp_path, rows=False)
    summary = desk.run(apply=True)
    assert (summary["applied"], summary["total"], len(desk.calls)) == (True, 0, 1)
    assert cutover.moved(desk.marker)


def test_a_folder_name_is_never_read_as_an_option(tmp_path: Path) -> None:
    """``?``, ``#`` and ``%`` mean something in SQLite's file address."""
    desk = Desk(tmp_path / "a b?mode=rwc#c%20d")
    assert desk.run(apply=True)["total"] == 3


def test_a_running_tool_server_stops_the_move(desk: Desk) -> None:
    """Before the child starts; the dry run doesn't mind."""
    said = "Stop the tool server first; it could change a record during the move."
    assert desk.refusal(running=lambda: True) == said
    assert (desk.calls, desk.notes()) == ([], 0)
    assert desk.run(apply=False, running=lambda: True)["total"] == 3


def test_a_tool_server_started_during_the_move_stops_the_switch(desk: Desk) -> None:
    """It is asked again after the notes are written."""
    answers = iter([False, True])
    said = desk.refusal(running=lambda: next(answers))
    assert said.startswith("Stop the tool server first")
    assert (len(desk.calls), desk.marker.exists()) == (1, False)


@pytest.mark.parametrize("change", ["added", "edited"])
def test_a_record_changed_during_the_move_stops_the_switch(desk: Desk, change: str) -> None:
    """The marker would hide the change."""

    def meanwhile(done: Done) -> Done:
        conn = desk.open()
        if change == "added":
            _case(conn, "c3")
        else:
            conn.execute("UPDATE projects SET name = 'Barn'")
        conn.close()
        return done

    desk.after = meanwhile
    assert desk.refusal() == "A record changed during the move; nothing was switched over."
    assert not desk.marker.exists()


def test_a_second_run_leaves_no_old_copy_behind(desk: Desk) -> None:
    """One record renamed, one deleted and one edited while the first run was busy."""

    def meanwhile(done: Done) -> Done:
        conn = desk.open()
        conn.execute("UPDATE projects SET name = 'Barn'")
        conn.execute("DELETE FROM cases WHERE id = 'c2'")
        conn.execute("UPDATE cases SET next_action = 'Call the plumber' WHERE id = 'c1'")
        conn.close()
        return done

    desk.after = meanwhile
    assert desk.refusal().startswith("A record changed")
    old = {rel.rpartition("/")[2] for rel in desk.names()}
    desk.after = lambda done: done
    summary = desk.run(apply=True)
    assert (summary["applied"], summary["total"], summary["set_aside"]) == (True, 2, 3)

    aside = [rel for rel in desk.names() if rel.startswith("stopped-move-")]
    kept = [rel for rel in desk.names() if rel not in aside]
    assert {rel.rpartition("/")[2] for rel in aside} == old
    assert sorted(rel.split("/")[1] for rel in aside) == ["cases", "cases", "projects"]
    assert [rel.rpartition("/")[2] for rel in kept] == [f"{SECRET}-c1-c1.md", "barn-p1.md"]
    text = (desk.root / "internal" / kept[0]).read_text()
    assert "Call the plumber" in text
