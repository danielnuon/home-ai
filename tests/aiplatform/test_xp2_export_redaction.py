"""Tests that a private job's words never reach the queue's files for Brain."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

export_privacy = tq.export_privacy  # the queue's own copy; other test files may load another

WORDS = ("zq-private-7", "zq-bare-2", "zq-unqueued-9", "zq-gone-5", "zebra quartz")
"""Made-up words of the private jobs. ``zq-unqueued-9`` and ``zq-gone-5`` have no record."""
PUBLIC = {"data_class": "public"}
SECRET = {"data_class": "restricted"}


def add(q: Any, task_id: str, meta: dict[str, Any], event: str = "", **fields: Any) -> None:
    """Save one task as its spec would make it, with an event."""
    q.save(tq.new_task(task_id, meta, None) | {"title": task_id} | fields, "queued", event)


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with private, half private and public jobs, and an old file that shows too much."""
    out = tmp_path / "export"
    out.mkdir()
    queue = tq.Queue(tmp_path / "q", None)
    add(
        queue,
        "zq-private-7",
        SECRET | {"persona": "zebra quartz clerk"},
        "pid 5 on refs/heads/local/zq-private-7",
        title="Zebra quartz ledger review",
        state="blocked",
        note="failed on zebra quartz secret",
        branch="local/zq-private-7",
        history=[{"ok": False, "note": "zebra quartz attempt", "exit_status": "zebra quartz"}],
    )
    add(queue, "zq-bare-2", SECRET, "zq-bare-2 started")
    add(queue, "pub-2", PUBLIC | {"depends_on": ["zq-private-7"]}, "waits for zq-private-7")
    add(queue, "pub-3", PUBLIC | {"depends_on": ["zq-unqueued-9"]}, "waits for zq-unqueued-9")
    add(queue, "pub-4", PUBLIC, "ordinary event", note="ordinary note")
    pub = queue.load("pub-4")
    queue.save(pub, "noted", "after local/ZQ-private-7, Zebra Quartz Ledger Review")
    with (queue.root / "events.jsonl").open("a") as events:
        gone = {"time": tq.now(), "id": "zq-gone-5", "event": "failed", "note": "zq-gone-5 secret"}
        events.write(json.dumps(gone) + "\n")
    (queue.root / "REVIEW-zq-private-7.md").write_text(
        "- local/zq-private-7 is odd\n- ZEBRA QUARTZ LEDGER REVIEW\n- a harmless line\n"
    )
    queue.export_dir = out
    (out / "queue.json").write_text('"zq-private-7"')
    return queue


def exported(q: Any) -> dict[str, Any]:
    """What Brain reads, after a write of the status."""
    q.write_status()
    view: dict[str, Any] = json.loads((q.export_dir / "queue.json").read_text())
    return view


def neutral(q: Any, task_id: str) -> str:
    """The id that stands for ``task_id``."""
    salt = (q.root / export_privacy.SALT_FILE).read_bytes()
    return export_privacy.neutral_id(task_id, salt)


def entry(q: Any, shown_id: str) -> dict[str, Any]:
    """The one exported task with this id."""
    [task] = [t for t in exported(q)["tasks"] if t["id"] == shown_id]
    return dict(task)


def test_no_private_word_is_in_any_file(q: Any) -> None:
    """Not in an id, title, note, event, dependency, branch or list."""
    q.write_status()
    for path in q.export_dir.iterdir():
        text = path.read_text().lower()
        assert [word for word in WORDS if word in text] == [], path.name


def test_a_private_job_keeps_its_state_and_loses_its_words(q: Any) -> None:
    """Brain can still count and time it."""
    q.write_status()
    task = entry(q, neutral(q, "zq-private-7"))
    assert (task["title"], task["state"]) == ("Private task", "blocked")
    assert (task["data_class"], task["job"]) == ("restricted", "code")
    assert (task["note"], task["branch"], task["persona"]) == ("", None, None)
    last = task["last_attempt"]
    assert (last["note"], last["exit_status"], last["ok"]) == ("", None, False)
    assert entry(q, neutral(q, "zq-bare-2"))["title"] == "Private task"


def test_a_job_after_a_private_or_unknown_one_is_private_too(q: Any) -> None:
    """Its branch starts from the other job's work. Why it waits stays out."""
    q.write_status()
    for task_id, before in (("pub-2", "zq-private-7"), ("pub-3", "zq-unqueued-9")):
        task = entry(q, neutral(q, task_id))
        assert (task["title"], task["data_class"]) == ("Private task", "restricted")
        assert (task["waiting"], task["depends_on"]) == ("Waiting", [neutral(q, before)])


def test_a_public_job_is_shown(q: Any) -> None:
    """With its own words, and private ones replaced in its notes."""
    task = entry(q, "pub-4")
    assert (task["title"], task["note"], task["data_class"]) == ("pub-4", "ordinary note", "public")
    noted, queued = [e["note"] for e in exported(q)["events"] if e["id"] == "pub-4"]
    assert queued == "ordinary event"
    assert neutral(q, "zq-private-7") in noted
    assert noted.endswith("Private task")


def test_a_public_job_shows_its_last_attempt(q: Any) -> None:
    """Exit status and note as they are, and the time of its events."""
    last = {"ok": False, "exit_status": "LimitsExceeded", "note": "after zq-bare-2"}
    q.save(q.load("pub-4") | {"history": [last]}, "failed")
    shown = entry(q, "pub-4")["last_attempt"]
    assert shown["exit_status"] == "LimitsExceeded"
    assert shown["note"] == f"after {neutral(q, 'zq-bare-2')}"
    assert exported(q)["events"][0]["time"] == q.load("pub-4")["updated"]


def test_events_of_private_and_unknown_jobs_have_no_note(q: Any) -> None:
    """Their time and kind stay."""
    events = {e["id"]: e for e in exported(q)["events"]}
    for task_id in ("zq-private-7", "zq-bare-2", "pub-2", "zq-gone-5"):
        assert events[neutral(q, task_id)]["note"] == ""
    assert events[neutral(q, "zq-gone-5")]["event"] == "failed"


def test_review_lists_lose_the_lines_about_private_jobs(q: Any) -> None:
    """The name is redacted; other lines stay."""
    [review] = exported(q)["reviews"]
    assert review["name"] == f"REVIEW-{neutral(q, 'zq-private-7')}"
    assert review["text"].strip() == "- a harmless line"


def test_once_private_always_private(q: Any) -> None:
    """Queueing it again as public does not show its old events and history."""
    again = tq.new_task("zq-private-7", PUBLIC, q.load("zq-private-7"))
    assert (again["was_private"], again["data_class"]) == (True, "public")
    q.save(again | {"title": "Zebra quartz ledger review"}, "queued")
    assert entry(q, neutral(q, "zq-private-7"))["title"] == "Private task"
    third = tq.new_task("zq-private-7", PUBLIC, again)
    assert third["was_private"] is True


@pytest.mark.parametrize(
    ("meta", "private"), [({}, True), ({"data_class": "Public"}, True), (PUBLIC, False)]
)
def test_only_a_spec_that_says_public_is_public(meta: dict[str, Any], private: bool) -> None:
    """A spec without the line, or with a front matter nobody could read, is private."""
    assert tq.new_task("a", meta, None)["was_private"] is private


def test_a_record_from_before_this_field_stays_public(q: Any) -> None:
    """The queue's old records have no ``was_private``."""
    old = q.load("pub-4")
    del old["was_private"]
    assert tq.new_task("pub-4", PUBLIC, old)["was_private"] is False
    q.save(old, "queued")
    assert entry(q, "pub-4")["title"] == "pub-4"


def test_the_replacement_of_a_private_job_is_private(q: Any) -> None:
    """It is often named after the job it replaces."""
    add(q, "zq-private-7-docs", PUBLIC)
    q.save(q.load("zq-private-7") | {"replaced_by": ["zq-private-7-docs"]}, "superseded")
    shown = neutral(q, "zq-private-7-docs")
    assert entry(q, shown)["title"] == "Private task"
    assert entry(q, neutral(q, "zq-private-7"))["replaced_by"] == [shown]


def test_neutral_ids_stay_the_same(q: Any) -> None:
    """Brain's page follows a job from one write to the next."""
    first, second = exported(q), exported(q)
    assert [t["id"] for t in first["tasks"]] == [t["id"] for t in second["tasks"]]


def test_only_a_public_job_shares_its_timeline(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The folder and the steps would show a private job."""
    shared: list[str] = []
    monkeypatch.setattr(
        tq.run_export, "export_run", lambda _o, t, *_a, **_k: shared.append(t["id"])
    )
    for task_id in ("zq-private-7", "pub-2", "pub-3", "pub-4"):
        tq.share_timeline(q, q.load(task_id), q.root / "trail", running=False)
    assert shared == ["pub-4"]


def test_without_its_key_the_old_file_goes(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """No report is better than an old one with private words, and the queue goes on."""

    def fail(_root: Path) -> bytes:
        raise OSError("wrong size")

    monkeypatch.setattr(export_privacy, "load_salt", fail)
    logged: list[str] = []
    monkeypatch.setattr(q, "log", logged.append)
    q.write_status()
    assert not (q.export_dir / "queue.json").exists()
    assert (q.export_dir / "work.json").exists()
    assert [line for line in logged if "wrong size" in line] == logged != []


def test_a_stuck_request_names_no_private_job(q: Any) -> None:
    """The alert for Brain says why it is stuck, without the job's id or title, and stays short."""
    folder = q.root / "work" / "idea-1"
    folder.mkdir(parents=True)
    note = "ZQ-private-7 failed: Zebra quartz ledger review. " + "x" * 500
    state = {"version": 1, "state": "parked", "note": note, "updated": tq.now()}
    (folder / "state.json").write_text(json.dumps(state))
    [row] = exported(q)["attention"]
    shown = f"idea-1: {neutral(q, 'zq-private-7')} failed: {export_privacy.PRIVATE_TITLE}. xxx"
    assert row["detail"].startswith(shown)
    assert len(row["detail"]) == tq.EXPORT_TEXT_CAP
