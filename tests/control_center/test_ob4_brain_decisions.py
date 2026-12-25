"""Brain hands the Owner's approval or cancel to the queue (ob4)."""

import hashlib
import importlib
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.outbox import Outbox

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
queue_side: Any = importlib.import_module("outbox")

DIGEST = "0123456789abcdef" * 4
DECISIONS: list[tuple[str, Callable[[Outbox, str], None], dict[str, object]]] = [
    ("approved", lambda box, item: box.approve(item, DIGEST), {"version": 1, "digest": DIGEST}),
    ("cancelled", lambda box, item: box.cancel(item), {"version": 1}),
]


@pytest.mark.parametrize(("kind", "decide", "content"), DECISIONS)
def test_a_decision_is_one_small_file(
    tmp_path: Path, kind: str, decide: Callable[[Outbox, str], None], content: dict[str, object]
) -> None:
    """Compact JSON and a newline that the queue may read; a second one is refused."""
    decide(Outbox(tmp_path), "idea-1")
    (file,) = tmp_path.iterdir()
    assert file.name == f"idea-1.{kind}.json"
    assert file.read_text() == json.dumps(content, separators=(",", ":")) + "\n"
    assert file.stat().st_mode & 0o777 == 0o644
    file.write_text("kept")
    with pytest.raises(ConflictError, match="already waiting"):
        decide(Outbox(tmp_path), "idea-1")
    assert file.read_text() == "kept"
    assert len(os.listdir(tmp_path)) == 1


@pytest.mark.parametrize("item", ["", "../x", "A", "-a", "a" * 41, "a\n", "a/b", "a.b"])
@pytest.mark.parametrize(("_kind", "decide", "_content"), DECISIONS)
def test_a_bad_item(
    tmp_path: Path, _kind: str, decide: Callable[[Outbox, str], None], _content: object, item: str
) -> None:
    """Nothing is written, and the refusal doesn't repeat the value."""
    with pytest.raises(RefusedError) as refused:
        decide(Outbox(tmp_path), item)
    assert str(refused.value) == "invalid work item id"
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize(
    "digest", ["", DIGEST[1:], DIGEST + "0", DIGEST.upper(), "g" + DIGEST[1:], DIGEST + "\n"]
)
def test_a_bad_digest(tmp_path: Path, digest: str) -> None:
    """Only 64 lowercase hex digits can name what the Owner was shown."""
    with pytest.raises(RefusedError) as refused:
        Outbox(tmp_path).approve("idea-1", digest)
    assert str(refused.value) == "invalid digest"
    assert os.listdir(tmp_path) == []


def test_without_the_folder(tmp_path: Path) -> None:
    """The Owner is told to try again."""
    box = Outbox(tmp_path / "none")
    for decide in (lambda: box.approve("idea-1", DIGEST), lambda: box.cancel("idea-1")):
        with pytest.raises(ConflictError, match="couldn't reach the queue's folder"):
            decide()


def test_the_queue_takes_all_three(tmp_path: Path) -> None:
    """Both sides agree on every name and shape, and the outbox is empty again."""
    folder, work = tmp_path / "outbox", tmp_path / "work"
    folder.mkdir()
    work.mkdir()
    box = Outbox(folder)
    assert box.request("idea-1", "Build a thing") == "queue/work/idea-1/request.md"
    queue_side.collect(folder, work)
    shown = b"# What will be built\n"
    (work / "idea-1" / "requirements.md").write_bytes(shown)
    digest = hashlib.sha256(shown).hexdigest()
    box.approve("idea-1", digest)
    box.cancel("idea-1")
    queue_side.collect(folder, work)
    assert os.listdir(folder) == []
    item = work / "idea-1"
    assert (item / "request.md").read_text() == "Build a thing"
    assert json.loads((item / "approved.json").read_text()) == {"version": 1, "digest": digest}
    assert json.loads((item / "cancelled.json").read_text()) == {"version": 1}
    box.approve("idea-1", digest)
