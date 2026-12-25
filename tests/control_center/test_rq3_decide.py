"""Approve and cancel requests (rq3)."""

import hashlib
import json
from pathlib import Path

import pytest

from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.outbox import Outbox
from control_center.backends.requests import FileRequests

TEXT = "# Reading list\n\nMade up.\n"
DIGEST = hashlib.sha256(TEXT.encode()).hexdigest()
MISSING = "The queue has not reported any requests yet."
OTHER_DIGEST = hashlib.sha256(b"other").hexdigest()


def item(item_id: str, updated: str = "", state: str = "wait_owner", **more) -> dict:
    """One entry of the report."""
    entry = {"id": item_id, "state": state, "note": "read it", "updated": updated}
    return entry | {"requirements": TEXT, "digest": DIGEST} | more


def report(items, version=1):
    """The report's text."""
    return json.dumps({"version": version, "items": items})


def requests(folder: Path, text=None):
    """The backend over work.json in folder."""
    path = folder / "work.json"
    if text is not None:
        path.write_bytes(text.encode() if isinstance(text, str) else text)
    outbox_folder = folder / "outbox"
    outbox_folder.mkdir(exist_ok=True)
    return FileRequests(path, Outbox(outbox_folder))


def test_approve_leaves_approved_file(tmp_path: Path) -> None:
    """Approve of a wait_owner request with its digest leaves exactly one file."""
    backend = requests(tmp_path, report([item("idea-a", "2026-01-02T10:00:00+00:00")]))
    backend.approve("idea-a", DIGEST)
    approved = tmp_path / "outbox" / "idea-a.approved.json"
    assert approved.exists()
    data = json.loads(approved.read_text())
    assert data == {"version": 1, "digest": DIGEST}
    # Only one file
    outbox_files = list((tmp_path / "outbox").glob("*.json"))
    assert len(outbox_files) == 1


def test_approve_wrong_state_raises(tmp_path: Path) -> None:
    """Approve raises ConflictError for each non-wait_owner state."""
    for state in ("planning", "building", "review", "merged", "parked", "cancelled"):
        folder = tmp_path / state
        folder.mkdir()
        backend = requests(folder, report([item("idea-a", state=state)]))
        with pytest.raises(ConflictError, match="isn't waiting for your approval"):
            backend.approve("idea-a", DIGEST)
        outbox_files = list((folder / "outbox").glob("*.json"))
        assert len(outbox_files) == 0


def test_approve_wrong_digest_raises(tmp_path: Path) -> None:
    """Approve raises ConflictError when the digest is another valid one."""
    folder = tmp_path / "wrong_digest"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a")]))
    with pytest.raises(ConflictError, match="changed"):
        backend.approve("idea-a", OTHER_DIGEST)
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_approve_empty_digest_raises(tmp_path: Path) -> None:
    """Approve raises ConflictError when the request's digest is "" and caller sends ""."""
    folder = tmp_path / "empty_digest"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a", digest="")]))
    with pytest.raises(ConflictError, match="changed"):
        backend.approve("idea-a", "")
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_approve_requirements_changed_after_get(tmp_path: Path) -> None:
    """Approve raises ConflictError when the export's requirements and digest changed after get."""
    folder = tmp_path / "changed"
    folder.mkdir()
    # First get works
    backend = requests(folder, report([item("idea-a")]))
    view = backend.get("idea-a")
    assert view.digest == DIGEST
    # Now the export changes: different requirements, different digest
    new_text = "# Changed\n\nDifferent.\n"
    new_digest = hashlib.sha256(new_text.encode()).hexdigest()
    backend = requests(folder, report([item("idea-a", requirements=new_text, digest=new_digest)]))
    with pytest.raises(ConflictError, match="changed"):
        backend.approve("idea-a", DIGEST)
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_approve_unknown_id_raises(tmp_path: Path) -> None:
    """An unknown id raises NotFoundError."""
    folder = tmp_path / "unknown"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a")]))
    with pytest.raises(NotFoundError):
        backend.approve("unknown-id", DIGEST)
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_approve_missing_export_raises(tmp_path: Path) -> None:
    """Approve with a missing export raises ConflictError."""
    folder = tmp_path / "missing"
    folder.mkdir()
    backend = requests(folder, text=None)
    with pytest.raises(ConflictError, match="not reported"):
        backend.approve("idea-a", DIGEST)
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_cancel_leaves_cancelled_file(tmp_path: Path) -> None:
    """Cancel leaves <id>.cancelled.json for planning, wait_owner, building, review, parked."""
    for state in ("planning", "wait_owner", "building", "review", "parked"):
        folder = tmp_path / state
        folder.mkdir()
        backend = requests(folder, report([item("idea-a", state=state)]))
        backend.cancel("idea-a")
        cancelled = folder / "outbox" / "idea-a.cancelled.json"
        assert cancelled.exists()
        data = json.loads(cancelled.read_text())
        assert data == {"version": 1}


def test_cancel_merged_raises(tmp_path: Path) -> None:
    """Cancel raises ConflictError for merged."""
    folder = tmp_path / "merged"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a", state="merged")]))
    with pytest.raises(ConflictError, match="already finished"):
        backend.cancel("idea-a")
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_cancel_cancelled_state_raises(tmp_path: Path) -> None:
    """Cancel raises ConflictError for cancelled state."""
    folder = tmp_path / "cancelled"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a", state="cancelled")]))
    with pytest.raises(ConflictError, match="already finished"):
        backend.cancel("idea-a")
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_cancel_unknown_id_raises(tmp_path: Path) -> None:
    """An unknown id raises NotFoundError for cancel."""
    folder = tmp_path / "unknown"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a")]))
    with pytest.raises(NotFoundError):
        backend.cancel("unknown-id")
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_cancel_missing_export_raises(tmp_path: Path) -> None:
    """Cancel with a missing export raises ConflictError."""
    folder = tmp_path / "missing"
    folder.mkdir()
    backend = requests(folder, text=None)
    with pytest.raises(ConflictError, match="not reported"):
        backend.cancel("idea-a")
    outbox_files = list((folder / "outbox").glob("*.json"))
    assert len(outbox_files) == 0


def test_second_approve_raises(tmp_path: Path) -> None:
    """A second approve while the first file waits raises ConflictError from the outbox."""
    folder = tmp_path / "second"
    folder.mkdir()
    backend = requests(folder, report([item("idea-a")]))
    backend.approve("idea-a", DIGEST)
    # First approve succeeded. Second should raise ConflictError from outbox.
    with pytest.raises(ConflictError, match="already waiting"):
        backend.approve("idea-a", DIGEST)
