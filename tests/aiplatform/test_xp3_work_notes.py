"""A private job's words stay out of the requests' notes for Brain too (xp3)."""

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHOWN = "# What will be built\nNear zq-private-7.\n"


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one private job and one request whose note names it."""
    out = tmp_path / "export"
    out.mkdir()
    queue = tq.Queue(tmp_path / "q", None)
    job = tq.new_task("zq-private-7", {"data_class": "restricted"}, None)
    queue.save(job | {"title": "Zebra quartz ledger review"}, "queued")
    folder = queue.root / "work" / "idea-1"
    folder.mkdir(parents=True)
    note = "ZQ-private-7 failed: Zebra quartz ledger review. " + "x" * 500
    state = {"version": 1, "state": "parked", "note": note, "updated": tq.now()}
    (folder / "state.json").write_text(json.dumps(state))
    (folder / tq.work_items.SHOWN).write_text(SHOWN)
    queue.export_dir = out
    return queue


def item(q: Any) -> dict[str, Any]:
    """The request as Brain reads it, after a write of the status."""
    q.write_status()
    [found] = json.loads((q.export_dir / "work.json").read_text())["items"]
    assert isinstance(found, dict)
    return found


def test_the_note_names_no_private_job(q: Any) -> None:
    """Its id and title are replaced before the note is cut to length."""
    note = item(q)["note"]
    privacy = tq.export_privacy
    neutral = privacy.neutral_id("zq-private-7", privacy.load_salt(q.root))
    assert note.startswith(f"{neutral} failed: {privacy.PRIVATE_TITLE}. xxx")
    assert len(note) == tq.EXPORT_TEXT_CAP


def test_the_rest_stays(q: Any) -> None:
    """The requirements still match their digest, which the Owner's approval sends back."""
    found = item(q)
    assert (found["id"], found["state"]) == ("idea-1", "parked")
    assert found["requirements"] == SHOWN
    assert found["digest"] == hashlib.sha256(SHOWN.encode()).hexdigest()


def test_without_its_key_the_note_is_empty(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The request is still shown, so it can be approved or cancelled."""

    def fail(_root: Path) -> bytes:
        raise OSError("wrong size")

    monkeypatch.setattr(tq.export_privacy, "load_salt", fail)
    found = item(q)
    assert (found["note"], found["state"], found["requirements"]) == ("", "parked", SHOWN)
