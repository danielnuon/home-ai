"""Tests for concurrent commit and write-collision behaviour in the change journal."""

import json
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.aivault import changes as journal
from aiplatform.aivault.changes import ChangeConflictError, Edit
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from tests.aiplatform.test_uc1a_read_and_save import _build_vault


def _write_initial_note(vault: Path, cls: DataClass, rel: str, text: str) -> None:
    """Write initial text to a note on disk."""
    class_dir = vault / layout.CLASS_DIRS[cls]
    notes_dir = class_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / rel).write_text(text, encoding="utf-8")


def _list_done_records(vault: Path) -> list[dict[str, Any]]:
    """List all done change records on disk."""
    folder = vault / layout.SYSTEM / journal.FOLDER
    if not folder.exists():
        return []
    results: list[dict[str, Any]] = []
    for name in sorted(folder.iterdir()):
        if name.name.endswith(".json") and not name.name.startswith("."):
            with name.open("r", encoding="utf-8") as fh:
                rec = json.load(fh)
            if rec.get("state") == "done":
                results.append(rec)
    return results


FIXED_NOW = datetime(2025, 6, 15, 12, 0, 0, tzinfo=UTC)
ACTOR = "owner"
KIND = "edit"


class TestWriteCollision:
    """Concurrent commit tests for write-collision handling."""

    def test_ten_concurrent_replacements_one_success(self, tmp_path: Path) -> None:
        """Ten workers replace the same note; exactly one succeeds, nine conflict."""
        vault = _build_vault(tmp_path)
        initial_text = "original note content"
        _write_initial_note(vault, DataClass.PUBLIC, "a.md", initial_text)

        after_strings = [f"version {i}" for i in range(10)]
        results: list[Future | None] = [None] * 10
        barrier = threading.Barrier(10)

        def worker(idx: int) -> None:
            try:
                barrier.wait(timeout=10)
                edit = Edit(
                    rel="notes/a.md",
                    before=initial_text,
                    after=after_strings[idx],
                )
                result = journal.commit(
                    vault,
                    DataClass.PUBLIC,
                    (edit,),
                    actor=ACTOR,
                    kind=KIND,
                    now=FIXED_NOW,
                )
                results[idx] = result
            except ChangeConflictError:
                results[idx] = None

        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(worker, i) for i in range(10)]
            for f in futures:
                f.result(timeout=30)

        successes = [r for r in results if r is not None]
        conflicts = [r for r in results if r is None]

        assert len(successes) == 1
        assert len(conflicts) == 9

        winning = successes[0]
        assert isinstance(winning, journal.Change)
        assert winning.state == "done"
        assert winning.actor == ACTOR
        assert winning.kind == KIND
        assert winning.cls == DataClass.PUBLIC
        assert len(winning.edits) == 1
        assert winning.edits[0].rel == "notes/a.md"

        # Verify the winning after text is on disk
        note_path = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes" / "a.md"
        disk_bytes = note_path.read_bytes()
        assert disk_bytes == winning.edits[0].after.encode("utf-8")

        # Verify exactly one done record on disk
        done_records = _list_done_records(vault)
        assert len(done_records) == 1
        assert done_records[0]["id"] == winning.id
        assert done_records[0]["state"] == "done"
        assert done_records[0]["edits"][0]["after"] == winning.edits[0].after

        # Verify the record can be loaded
        loaded = journal.load(vault, winning.id)
        assert loaded is not None
        assert loaded.id == winning.id
        assert loaded.state == "done"

    def test_two_notes_same_timestamp_both_succeed(self, tmp_path: Path) -> None:
        """Two distinct notes edited at the same timestamp; both succeed."""
        vault = _build_vault(tmp_path)
        initial_a = "content a"
        initial_b = "content b"
        _write_initial_note(vault, DataClass.PUBLIC, "a.md", initial_a)
        _write_initial_note(vault, DataClass.PUBLIC, "b.md", initial_b)

        edit_a = Edit(rel="notes/a.md", before=initial_a, after="updated a")
        edit_b = Edit(rel="notes/b.md", before=initial_b, after="updated b")

        result_a = journal.commit(
            vault,
            DataClass.PUBLIC,
            (edit_a,),
            actor=ACTOR,
            kind=KIND,
            now=FIXED_NOW,
        )
        result_b = journal.commit(
            vault,
            DataClass.PUBLIC,
            (edit_b,),
            actor=ACTOR,
            kind=KIND,
            now=FIXED_NOW,
        )

        assert isinstance(result_a, journal.Change)
        assert isinstance(result_b, journal.Change)
        assert result_a.id != result_b.id
        assert result_a.state == "done"
        assert result_b.state == "done"

        # Verify distinct notes on disk
        note_a = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes" / "a.md"
        note_b = vault / layout.CLASS_DIRS[DataClass.PUBLIC] / "notes" / "b.md"
        assert note_a.read_bytes() == b"updated a"
        assert note_b.read_bytes() == b"updated b"

        # Verify both records on disk
        done_records = _list_done_records(vault)
        assert len(done_records) == 2
        record_ids = {r["id"] for r in done_records}
        assert result_a.id in record_ids
        assert result_b.id in record_ids

        # Verify exact records
        rec_a = journal.load(vault, result_a.id)
        assert rec_a is not None
        assert rec_a.edits[0].after == "updated a"
        rec_b = journal.load(vault, result_b.id)
        assert rec_b is not None
        assert rec_b.edits[0].after == "updated b"
