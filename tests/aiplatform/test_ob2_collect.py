"""The queue takes Brain's decisions out of the outbox (ob2)."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402

CANCEL = '{"version":1}\n'


def approval(digit: str) -> str:
    """An approval as it is stored."""
    return json.dumps({"digest": digit * 64, "version": 1}, separators=(",", ":")) + "\n"


class Bench:
    """An outbox and a work folder."""

    def __init__(self, root: Path) -> None:
        """Make the outbox only; the work folder comes with the first request."""
        self.outbox = root / "outbox"
        self.work = root / "queue" / "work"
        self.outbox.mkdir()

    def send(self, name: str, text: str) -> None:
        """Leave a file as Brain does."""
        (self.outbox / name).write_text(text)

    def look(self) -> list[str]:
        """One pass."""
        return outbox.collect(self.outbox, self.work)

    def waiting(self) -> list[str]:
        """What is still in the outbox."""
        return sorted(os.listdir(self.outbox))

    def stored(self) -> dict[str, str]:
        """Every file of the work items with its text."""
        files = [path for path in self.work.rglob("*") if path.is_file()]
        return {str(path.relative_to(self.work)): path.read_text() for path in files}


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    """An empty outbox."""
    return Bench(tmp_path)


@pytest.fixture
def item(bench: Bench) -> Path:
    """The folder of work item idea-a."""
    bench.send("idea-a.request.md", "Build a thing\n")
    assert bench.look() == ["idea-a: took request.md"]
    return bench.work / "idea-a"


def test_a_request_becomes_a_work_item(bench: Bench, item: Path) -> None:
    """Only the Owner's account can read it, and nothing else is left."""
    assert bench.stored() == {"idea-a/request.md": "Build a thing\n"}
    assert os.listdir(bench.work) == ["idea-a"]
    assert stat.S_IMODE(item.stat().st_mode) == 0o700
    assert stat.S_IMODE((item / "request.md").stat().st_mode) == 0o600
    assert bench.waiting() == []


def test_a_second_request_changes_nothing(bench: Bench, item: Path) -> None:
    """The first text stays."""
    bench.send("idea-a.request.md", "Another thing\n")
    assert bench.look() == ["idea-a: ignored request.md (already there)"]
    assert (item / "request.md").read_text() == "Build a thing\n"
    assert bench.waiting() == []


def test_decisions_that_wait_together(bench: Bench) -> None:
    """Requests come first, then approvals, cancels and unknown names, each sorted."""
    bench.send("b.cancelled.json", CANCEL)
    bench.send("a.cancelled.json", CANCEL)
    bench.send("Bad.request.md", "secret")
    bench.send("b.approved.json", approval("1"))
    bench.send("b.request.md", "B")
    bench.send("a.request.md", "A")
    assert bench.look() == [
        "a: took request.md",
        "b: took request.md",
        "b: took approved.json",
        "a: took cancelled.json",
        "b: took cancelled.json",
        "refused: unknown file name",
    ]
    assert bench.stored() == {
        "a/request.md": "A",
        "a/cancelled.json": CANCEL,
        "b/request.md": "B",
        "b/approved.json": approval("1"),
        "b/cancelled.json": CANCEL,
    }


def test_a_newer_approval_replaces_the_older(bench: Bench, item: Path) -> None:
    """The same approval again is ignored."""
    lines = []
    for digit in "112":
        bench.send("idea-a.approved.json", approval(digit))
        lines += bench.look()
    took, ignored = "took approved.json", "ignored approved.json (already there)"
    assert lines == [f"idea-a: {done}" for done in (took, ignored, took)]
    assert (item / "approved.json").read_text() == approval("2")
    assert sorted(os.listdir(item)) == ["approved.json", "request.md"]


def test_a_second_cancel_is_ignored(bench: Bench, item: Path) -> None:
    """Whatever is there under that name stays."""
    (item / "cancelled.json").write_text("first")
    bench.send("idea-a.cancelled.json", CANCEL)
    assert bench.look() == ["idea-a: ignored cancelled.json (already there)"]
    assert (item / "cancelled.json").read_text() == "first"


def test_a_decision_needs_its_work_item(bench: Bench) -> None:
    """An approval or a cancel makes no folder."""
    bench.send("idea-a.approved.json", approval("1"))
    bench.send("idea-a.cancelled.json", CANCEL)
    assert bench.look() == [
        "idea-a: refused approved.json (no such work item)",
        "idea-a: refused cancelled.json (no such work item)",
    ]
    assert bench.waiting() == []
    assert not bench.work.exists()


def test_bad_content_is_refused_and_removed(bench: Bench) -> None:
    """The reason is one of the fixed words."""
    bench.send("idea-a.request.md", "a\0b")
    bench.send("idea-b.approved.json", "secret")
    assert bench.look() == [
        "idea-a: refused request.md (holds a NUL)",
        "idea-b: refused approved.json (not valid JSON)",
    ]
    assert bench.waiting() == []


@pytest.mark.parametrize(
    "name", ["Bad.request.md", "x", "x.merge.json", f"{'a' * 41}.request.md", "a.b.request.md"]
)
def test_an_unknown_name_is_not_repeated(bench: Bench, name: str) -> None:
    """The file goes, and the line holds nothing of it."""
    bench.send(name, "text")
    assert bench.look() == ["refused: unknown file name"]
    assert bench.waiting() == []
    assert not bench.work.exists()


def test_hidden_files_are_left_alone(bench: Bench) -> None:
    """Brain writes under such a name first."""
    bench.send(".idea-a.request.md", "half")
    assert bench.look() == []
    assert bench.waiting() == [".idea-a.request.md"]


def test_a_link_in_the_outbox(bench: Bench, tmp_path: Path) -> None:
    """The link goes and its target stays."""
    target = tmp_path / "private.txt"
    target.write_text("private")
    (bench.outbox / "idea-a.request.md").symlink_to(target)
    assert bench.look() == ["idea-a: refused request.md (unreadable)"]
    assert bench.waiting() == []
    assert target.read_text() == "private"


def test_a_folder_in_the_outbox(bench: Bench) -> None:
    """An empty one goes; a full one stays, is named, and stops nothing."""
    (bench.outbox / "a.request.md").mkdir()
    (bench.outbox / "b.request.md").mkdir()
    (bench.outbox / "b.request.md" / "file").touch()
    (bench.outbox / "Bad").mkdir()
    (bench.outbox / "Bad" / "file").touch()
    bench.send("c.request.md", "C")
    lines = bench.look()
    assert lines[0].startswith("a: refused request.md (")
    assert lines[1].startswith("b: refused request.md (")
    assert lines[2:] == [
        "b: could not remove request.md",
        "c: took request.md",
        "refused: unknown file name",
        "could not remove a file",
    ]
    assert bench.waiting() == ["Bad", "b.request.md"]


@pytest.mark.parametrize("name", ["idea-a.request.md", "idea-a.cancelled.json"])
@pytest.mark.parametrize("kind", ["link", "dangling", "file"])
def test_a_work_item_that_is_no_folder(bench: Bench, tmp_path: Path, name: str, kind: str) -> None:
    """Nothing is written through a link or over a file."""
    other = tmp_path / "other"
    bench.work.mkdir(parents=True)
    if kind == "file":
        (bench.work / "idea-a").touch()
    else:
        (bench.work / "idea-a").symlink_to(other)
    if kind == "link":
        other.mkdir()
    bench.send(name, CANCEL)
    sent = name.partition(".")[2]
    assert bench.look() == [f"idea-a: refused {sent} (bad work folder)"]
    assert bench.waiting() == []
    assert not other.exists() or os.listdir(other) == []


def test_what_a_crash_left_is_no_obstacle(bench: Bench, tmp_path: Path) -> None:
    """Half an item goes; behind a link nothing is touched."""
    other = tmp_path / "other"
    other.mkdir()
    (other / "file").touch()
    (bench.work / ".new-a").mkdir(parents=True)
    (bench.work / ".new-a" / "request.md").write_text("half")
    (bench.work / ".new-b").symlink_to(other)
    bench.send("a.request.md", "A")
    bench.send("b.request.md", "B")
    assert bench.look() == ["a: took request.md", "b: took request.md"]
    assert sorted(os.listdir(bench.work)) == ["a", "b"]
    assert os.listdir(other) == ["file"]

    (bench.work / "a" / ".new-approved.json").write_text("half")
    bench.send("a.approved.json", approval("1"))
    assert bench.look() == ["a: took approved.json"]
    assert sorted(os.listdir(bench.work / "a")) == ["approved.json", "request.md"]


@pytest.mark.parametrize("odd", ["link", "bytes"])
def test_an_approval_we_did_not_write_is_replaced(
    bench: Bench, item: Path, tmp_path: Path, odd: str
) -> None:
    """Also a link to the very same text, whose target stays as it is."""
    target = tmp_path / "approval"
    target.write_text(approval("1"))
    if odd == "link":
        (item / "approved.json").symlink_to(target)
    else:
        (item / "approved.json").write_bytes(b"\xff")
    bench.send("idea-a.approved.json", approval("1"))
    assert bench.look() == ["idea-a: took approved.json"]
    assert not (item / "approved.json").is_symlink()
    assert (item / "approved.json").read_text() == approval("1")
    assert target.read_text() == approval("1")


def test_a_full_disk_keeps_the_file_for_later(
    bench: Bench, item: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing half done shows, and the next pass takes both."""
    bench.send("idea-b.request.md", "B")
    bench.send("idea-a.approved.json", approval("1"))

    def full(_handle: int) -> None:
        """Fail as a full disk does."""
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(outbox.os, "fsync", full)
        assert bench.look() == [
            "idea-b: failed request.md, will try again",
            "idea-a: failed approved.json, will try again",
        ]
    assert bench.waiting() == ["idea-a.approved.json", "idea-b.request.md"]
    assert not (bench.work / "idea-b").exists()
    assert not (item / "approved.json").exists()
    assert bench.look() == ["idea-b: took request.md", "idea-a: took approved.json"]
    assert bench.waiting() == []


def test_fifty_files_in_one_pass(bench: Bench) -> None:
    """The rest waits; hidden files don't count."""
    bench.send(".hidden", "")
    for number in range(51):
        bench.send(f"i{number:02}.request.md", "text")
    assert len(bench.look()) == 50
    assert bench.waiting() == [".hidden", "i50.request.md"]
    assert bench.look() == ["i50: took request.md"]


def test_no_outbox_yet(bench: Bench) -> None:
    """Before the install at the desk there is no folder."""
    bench.outbox.rmdir()
    assert bench.look() == []
