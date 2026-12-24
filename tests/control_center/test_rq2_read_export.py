"""The list of factory requests and one request, read from the queue's report (rq2)."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from control_center.backends import local_queue
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.outbox import Outbox
from control_center.backends.requests import MAX_REQUESTS, FileRequests

TEXT = "# Reading list\n\nMade up.\n"
DIGEST = hashlib.sha256(TEXT.encode()).hexdigest()
MISSING = "The queue has not reported any requests yet."
UNREADABLE = "The queue's report could not be read."
SHAPE = "The queue's report is not in a shape Brain understands."


def item(item_id: str, updated: str = "", **more: Any) -> dict[str, Any]:
    """One entry of the report."""
    entry = {"id": item_id, "state": "wait_owner", "note": "read it", "updated": updated}
    return entry | {"requirements": TEXT, "digest": DIGEST} | more


def report(items: Any, version: Any = 1) -> str:
    """The report's text."""
    return json.dumps({"version": version, "items": items})


def requests(folder: Path, text: str | bytes | None = None) -> FileRequests:
    """The backend over ``work.json`` in ``folder``, written first when ``text`` is given."""
    path = folder / "work.json"
    if text is not None:
        path.write_bytes(text.encode() if isinstance(text, str) else text)
    return FileRequests(path, Outbox(folder / "outbox"))


def ids(backend: FileRequests) -> list[str]:
    """The ids in the list's order."""
    return [row.id for row in backend.overview().requests]


def test_the_list_leaves_out_the_requirements(tmp_path: Path) -> None:
    """A row has what the list shows and nothing more."""
    listed = requests(tmp_path, report([item("idea-a", "2026-01-02T10:00:00+00:00")])).overview()
    assert (listed.available, listed.problem) == (True, "")
    assert [row.model_dump(mode="json") for row in listed.requests] == [
        {
            "id": "idea-a",
            "title": "Reading list",
            "state": "wait_owner",
            "note": "read it",
            "updated": "2026-01-02T10:00:00Z",
        }
    ]


def test_the_latest_change_comes_first(tmp_path: Path) -> None:
    """Times are compared across time zones; no time comes last; a tie goes by id."""
    items = [
        item("idea-z"),
        item("idea-b", "2026-01-02T10:00:00+00:00"),
        item("idea-y"),
        item("idea-late", "2026-01-02T09:00:00-05:00"),
        item("idea-a", "2026-01-02T10:00:00+00:00"),
        item("idea-early", "2026-01-02T12:00:00+05:00"),
    ]
    order = ["idea-late", "idea-a", "idea-b", "idea-early", "idea-y", "idea-z"]
    assert ids(requests(tmp_path, report(items))) == order


def test_one_request(tmp_path: Path) -> None:
    """The view holds the text the Owner approves; an unknown id says so."""
    backend = requests(tmp_path, report([item("idea-a"), item("idea-b")]))
    view = backend.get("idea-b")
    assert (view.id, view.requirements, view.digest) == ("idea-b", TEXT, DIGEST)
    with pytest.raises(NotFoundError) as caught:
        backend.get("idea-c")
    assert caught.value.reason == "No such request."


def refused(backend: FileRequests, problem: str) -> None:
    """The list says why it is empty, and a request can't be read for the same reason."""
    listed = backend.overview()
    assert (listed.available, listed.problem, listed.requests) == (False, problem, [])
    with pytest.raises(ConflictError) as caught:
        backend.get("idea-a")
    assert caught.value.reason == problem


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (None, MISSING),
        ("x" * (local_queue.MAX_BYTES + 1), UNREADABLE),
        ("not json", SHAPE),
        (b"\xff\xfe\x00", SHAPE),
        ("[" * 100_000, SHAPE),
        ("[]", SHAPE),
        (report([item("idea-a")], version=2), SHAPE),
        (report([item("idea-a")], version=True), SHAPE),
        (report([item("idea-a")], version=1.0), SHAPE),
        ('{"version": 1}', SHAPE),
        (report({"idea-a": item("idea-a")}), SHAPE),
    ],
    ids=[
        "missing",
        "too large",
        "not json",
        "not text",
        "too deep",
        "a list",
        "version 2",
        "version true",
        "version 1.0",
        "no items",
        "items not a list",
    ],
)
def test_a_report_that_cannot_be_used(
    tmp_path: Path, text: str | bytes | None, problem: str
) -> None:
    """Each kind of bad report gives its own words, never an error page."""
    refused(requests(tmp_path, text), problem)


def test_a_link_or_a_folder_is_not_read(tmp_path: Path) -> None:
    """A good report behind a link is refused, and so is a folder."""
    (tmp_path / "good.json").write_text(report([item("idea-a")]))
    (tmp_path / "work.json").symlink_to(tmp_path / "good.json")
    refused(requests(tmp_path), UNREADABLE)
    (tmp_path / "work.json").unlink()
    (tmp_path / "work.json").mkdir()
    refused(requests(tmp_path), UNREADABLE)


def test_bad_and_repeated_entries_are_left_out(tmp_path: Path) -> None:
    """The rest still shows, and the first entry with an id wins."""
    items = [item("idea-a", note="first"), 3, item("NO"), item("idea-a", note="second")]
    backend = requests(tmp_path, report([*items, item("idea-b")]))
    assert ids(backend) == ["idea-a", "idea-b"]
    assert backend.get("idea-a").note == "first"


def test_the_list_has_a_limit(tmp_path: Path) -> None:
    """Only the first entries are read, bad ones included."""
    items = [item(f"idea-{n:03d}") for n in range(MAX_REQUESTS + 1)]
    assert ids(requests(tmp_path, report(items))) == [i["id"] for i in items[:MAX_REQUESTS]]
    assert len(ids(requests(tmp_path, report([3, *items])))) == MAX_REQUESTS - 1


def test_every_call_reads_the_file_again(tmp_path: Path) -> None:
    """A new report shows without a restart."""
    backend = requests(tmp_path, report([item("idea-a")]))
    assert ids(backend) == ["idea-a"]
    (tmp_path / "work.json").write_text(report([item("idea-b")]))
    assert ids(backend) == ["idea-b"]
