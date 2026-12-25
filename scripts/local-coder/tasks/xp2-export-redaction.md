---
id: xp2-export-redaction
kind: feature
risk: R2
priority: 4
steps: 25
minutes: 30
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_worker_number.py
  - tests/aiplatform/test_local_queue_metrics.py
  - tests/aiplatform/test_local_queue_split.py
  - tests/aiplatform/test_lr6a_review_run.py
  - tests/aiplatform/test_lr7b_hide_reviews.py
  - tests/aiplatform/test_rw6c_window_inputs.py
  - tests/control_center/test_local_queue.py
  - tests/aiplatform/test_xp2_export_redaction.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp2_export_redaction.py tests/aiplatform/test_queue_worker_number.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_rw6c_window_inputs.py tests/control_center/test_local_queue.py tests/aiplatform/test_wp4_export_items.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_worker_number.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_rw6c_window_inputs.py tests/control_center/test_local_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_worker_number.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_split.py tests/aiplatform/test_lr6a_review_run.py tests/aiplatform/test_lr7b_hide_reviews.py tests/aiplatform/test_rw6c_window_inputs.py tests/control_center/test_local_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue export: leave private jobs' words out of Brain's files

## Goal
`export_view` in scripts/local-coder/task_queue.py writes Brain's `queue.json` with the ids, titles, notes, waiting reasons and branches of private jobs; Brain only hides them on screen. The export now leaves them out itself, with the rules of scripts/local-coder/export_privacy.py. When that fails, the old `queue.json` is removed, because it may show too much. The seven existing test files queue public jobs explicitly, or pass the new argument. The work below is finished and tested: apply it exactly and change nothing else.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/task_queue.py",
        r"""import argparse
""",
        r"""import argparse
import contextlib
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""from typing import Any
""",
        r"""from typing import Any, NamedTuple
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""import diffcheck
""",
        r"""import diffcheck
import export_privacy
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            return
        try:
            export_status(self.export_dir, export_view(self, tasks, by_id, counts))
            work = {"version": 1, "updated": now(), "items": work_items.view(self.root)}
            export_status(self.export_dir, work, "work.json")
""",
        r'''            return
        if not self._export("queue.json", lambda: export_view(self, tasks, by_id, counts)):
            with contextlib.suppress(OSError):  # the old copy may show a job that is private now
                (self.export_dir / "queue.json").unlink(missing_ok=True)
        work = {"version": 1, "updated": now()}
        self._export("work.json", lambda: work | {"items": work_items.view(self.root)})

    def _export(self, name: str, build: Callable[[], dict[str, Any]]) -> bool:
        """Write one file for Brain; whether that worked. A fault is logged, never raised."""
        assert self.export_dir is not None
        try:
            export_status(self.export_dir, build(), name)
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            self.log(f"export to {self.export_dir} failed: {err}")
""",
        r"""            self.log(f"export to {self.export_dir} failed: {err}")
            return False
        return True
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''    """A task's initial state from its spec's front matter."""
''',
        r'''    """A task's initial state from its spec's front matter.

    A spec that does not say ``public`` is private, and so is a job that ever was.
    """
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "data_class": known(meta.get("data_class", "public"), DATA_CLASSES),
""",
        r"""        "data_class": known(meta.get("data_class", "public"), DATA_CLASSES),
        "was_private": meta.get("data_class") != "public"
        or bool(old and export_privacy.is_private(old)),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''def export_task(task: Task, by_id: dict[str, Task], q: Queue) -> dict[str, Any]:
    """One task as Brain sees it: an allowlist of fields, never the state file as it is."""
''',
        r'''class Hiding(NamedTuple):
    """What the export must leave out; ``export_privacy`` has the rules."""

    known: dict[str, Task]
    private: set[str]
    salt: bytes
    words: dict[str, str]

    def ident(self, task_id: Any) -> str:
        """An id for Brain; a private or unknown one becomes its neutral id."""
        shown = export_privacy.export_id(str(task_id), self.known, self.private, self.salt)
        return clean(shown, 64)

    def text(self, value: Any) -> str:
        """Text without any private job's id or title."""
        return export_privacy.redact(str(value or ""), self.words)

    def note(self, task_id: Any, value: Any) -> str:
        """A note of ``task_id`` for Brain: empty when that job is private or unknown."""
        if task_id not in self.known or task_id in self.private:
            return ""
        return clean_note(self.text(value))


def hiding(root: Path, tasks: list[Task]) -> Hiding:
    """The rules for these tasks. Raises OSError when the queue's key can't be trusted."""
    salt, private = export_privacy.load_salt(root), export_privacy.private_ids(tasks)
    words = export_privacy.private_words(tasks, private, salt)
    return Hiding({t["id"]: t for t in tasks}, private, salt, words)


def export_task(task: Task, by_id: dict[str, Task], q: Queue, hide: Hiding) -> dict[str, Any]:
    """One task as Brain sees it: an allowlist of fields, never the state file as it is.

    A private job keeps its state, kind, numbers and times, and loses its words.
    """
    private = task["id"] not in hide.known or task["id"] in hide.private
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "id": clean(task["id"], 64),
        "title": clean(task.get("title") or task["id"]),
""",
        r"""        "id": hide.ident(task["id"]),
        "title": export_privacy.PRIVATE_TITLE
        if private
        else clean(hide.text(task.get("title") or task["id"])),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "persona": clean(task.get("persona"), 64) or None,
        "data_class": known(task.get("data_class", "public"), DATA_CLASSES),
        "waiting": clean(waiting) if waiting else None,
        "depends_on": [clean(d, 64) for d in task.get("depends_on", [])][:20],
""",
        r"""        "persona": None if private else clean(task.get("persona"), 64) or None,
        # Also for a job that is private by its links, or Brain would ask for its timeline.
        "data_class": "restricted" if private else "public",
        "waiting": ("Waiting" if private else clean(hide.text(waiting))) if waiting else None,
        "depends_on": [hide.ident(d) for d in task.get("depends_on", [])][:20],
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "branch": clean(task["branch"], 80) if task.get("branch") else None,
        "replaced_by": [clean(r, 64) for r in task.get("replaced_by", [])][:20],
        "note": clean_note(task.get("note")),
""",
        r"""        "branch": clean(task["branch"], 80) if task.get("branch") and not private else None,
        "replaced_by": [hide.ident(r) for r in task.get("replaced_by", [])][:20],
        "note": hide.note(task["id"], task.get("note")),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            "exit_status": clean(last.get("exit_status"), 40) or None,
""",
        r"""            "exit_status": None if private else clean(last.get("exit_status"), 40) or None,
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            "note": clean_note(last.get("note")),
""",
        r"""            "note": hide.note(task["id"], last.get("note")),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""    path: Path, count: int = EXPORT_EVENTS, hidden: Collection[str] = ()
""",
        r"""    path: Path, hide: Hiding, count: int = EXPORT_EVENTS, hidden: Collection[str] = ()
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            keys = ("time", "id", "event")
            events.append({k: clean(event.get(k), 64) for k in keys})
            events[-1]["note"] = clean_note(event.get("note"))
""",
        r"""            task_id = str(event.get("id"))
            row = {k: clean(event.get(k), 64) for k in ("time", "event")}
            note = hide.note(task_id, event.get("note"))
            events.append(row | {"id": hide.ident(task_id), "note": note})
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''def review_lists(root: Path) -> list[dict[str, str]]:
    """The hand-written ``REVIEW-*.md`` lists in the queue folder, as plain text."""
''',
        r'''def review_lists(root: Path, words: dict[str, str]) -> list[dict[str, str]]:
    """The hand-written ``REVIEW-*.md`` lists in the queue folder, as plain text.

    A line that names a private job, by a key of ``words``, is left out.
    """
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""            out.append({"name": clean(path.stem, 64), "text": clean(text, EXPORT_REVIEW_CAP)})
""",
        r"""            name = export_privacy.redact(path.stem, words)
            text = export_privacy.redact_lines(text, words)
            out.append({"name": clean(name, 64), "text": clean(text, EXPORT_REVIEW_CAP)})
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''    Advisory reviews and the planner's own tasks are left out everywhere.
    """
    hidden = {t["id"]: t["state"] for t in tasks if t.get("job") == "review" or t.get("work_step")}
''',
        r'''    Advisory reviews and the planner's own tasks are left out everywhere, and so are the words of
    private jobs.
    """
    hide = hiding(q.root, tasks)
    hidden = {t["id"]: t["state"] for t in tasks if t.get("job") == "review" or t.get("work_step")}
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "tasks": [export_task(t, by_id, q) for t in window],
        "events": recent_events(events, hidden=hidden),
""",
        r"""        "tasks": [export_task(t, by_id, q, hide) for t in window],
        "events": recent_events(events, hide, hidden=hidden),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        "reviews": review_lists(q.root),
""",
        r"""        "reviews": review_lists(q.root, hide.words),
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''    """Copy the attempt's timeline into Brain's export; a failure is logged, never raised."""
''',
        r'''    """Copy the attempt's timeline into Brain's export; a failure is logged, never raised.

    A private job has none there: its folder would carry the real id.
    """
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""    try:
        run_export.export_run(q.export_dir, task, task["attempts"], trail, running=running)
""",
        r"""    try:
        if task["id"] in export_privacy.private_ids(q.tasks()):
            return
        run_export.export_run(q.export_dir, task, task["attempts"], trail, running=running)
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] == 1
""",
        r"""    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] == 1
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    claimed["state"] = "review"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] is None
""",
        r"""    claimed["state"] = "review"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    claimed = q.claim(task)  # no worker passed
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] is None
""",
        r"""    claimed = q.claim(task)  # no worker passed
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    claimed["worker"] = True
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] is None
""",
        r"""    claimed["worker"] = True
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    claimed["worker"] = 0
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] is None
""",
        r"""    claimed["worker"] = 0
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
""",
    ),
    (
        "tests/aiplatform/test_queue_worker_number.py",
        r"""    claimed["worker"] = "2"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q)
    assert exported["worker"] is None
""",
        r"""    claimed["worker"] = "2"
    by_id = {claimed["id"]: claimed}
    exported = tq.export_task(claimed, by_id, q, tq.hiding(q.root, [claimed]))
    assert exported["worker"] is None
""",
    ),
    (
        "tests/aiplatform/test_local_queue_metrics.py",
        r"""        a=spec("a", "job: draft\npersona: po-9-ledger\ndata_class: internal\n"),
        b=spec("b"),
""",
        r"""        a=spec("a", "job: draft\npersona: po-9-ledger\n"),
        b=spec("b"),
        c=spec("c", "job: draft\npersona: po-9-ledger\ndata_class: internal\n"),
""",
    ),
    (
        "tests/aiplatform/test_local_queue_metrics.py",
        r"""    a = tq.export_task(q.load("a"), by_id, q)
    b = tq.export_task(q.load("b"), by_id, q)
    assert (a["job"], a["persona"], a["data_class"]) == ("draft", "po-9-ledger", "internal")
    assert (b["job"], b["persona"], b["data_class"]) == ("code", None, "public")
""",
        r"""    hide = tq.hiding(q.root, q.tasks())
    a = tq.export_task(q.load("a"), by_id, q, hide)
    b = tq.export_task(q.load("b"), by_id, q, hide)
    assert (a["job"], a["persona"], a["data_class"]) == ("draft", "po-9-ledger", "public")
    assert (b["job"], b["persona"], b["data_class"]) == ("code", None, "public")
    c = next(t for t in tq.export_view(q, q.tasks(), by_id, {})["tasks"] if t["title"] != "A task")
    assert (c["job"], c["persona"], c["data_class"]) == ("draft", None, "restricted")
""",
    ),
    (
        "tests/aiplatform/test_local_queue_metrics.py",
        r"""    export = tq.export_task(task, {"a": task}, q)
    assert (export["job"], export["data_class"]) == ("unknown", "unknown")
""",
        r"""    export = tq.export_task(task, {"a": task}, q, tq.hiding(q.root, [task]))
    assert (export["job"], export["data_class"]) == ("unknown", "restricted")
""",
    ),
    (
        "tests/aiplatform/test_local_queue_split.py",
        r"""    task = tq.export_task(q.load("a"), {t["id"]: t for t in q.tasks()}, q)
""",
        r"""    task = tq.export_task(
        q.load("a"), {t["id"]: t for t in q.tasks()}, q, tq.hiding(q.root, q.tasks())
    )
""",
    ),
    (
        "tests/aiplatform/test_lr6a_review_run.py",
        r"""    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review"}, None)
""",
        r"""    task: dict[str, Any] = tq.new_task("rv-a", {"job": "review", "data_class": "public"}, None)
""",
    ),
    (
        "tests/aiplatform/test_lr7b_hide_reviews.py",
        r"""    q.save(tq.new_task("a", {}, None) | {"state": "review"}, "review", "4 checks passed")
""",
        r"""    q.save(
        tq.new_task("a", {"data_class": "public"}, None) | {"state": "review"},
        "review",
        "4 checks passed",
    )
""",
    ),
    (
        "tests/aiplatform/test_lr7b_hide_reviews.py",
        r"""    q.claim(tq.new_task("b", {}, None))
""",
        r"""    q.claim(tq.new_task("b", {"data_class": "public"}, None))
""",
    ),
    (
        "tests/aiplatform/test_rw6c_window_inputs.py",
        r"""    task = tq.new_task("a", {}, None)
""",
        r"""    task = tq.new_task("a", {"data_class": "public"}, None)
""",
    ),
    (
        "tests/aiplatform/test_rw6c_window_inputs.py",
        r"""    task = tq.new_task("a", {}, None) | {"branch": "local/a", "sha": "a" * 40}
""",
        r"""    task = tq.new_task("a", {"data_class": "public"}, None) | {"branch": "local/a", "sha": "a" * 40}
""",
    ),
    (
        "tests/control_center/test_local_queue.py",
        r"""    (q.root / "inbox" / "a.md").write_text("---\nid: a\nmax_attempts: 5\n---\n# A\n")
""",
        r"""    (q.root / "inbox" / "a.md").write_text(
        "---\nid: a\ndata_class: public\nmax_attempts: 5\n---\n# A\n"
    )
""",
    ),
    (
        "tests/control_center/test_local_queue.py",
        r"""        task = tq.export_task(q.load("a"), {"a": q.load("a")}, q)
""",
        r"""        task = tq.export_task(q.load("a"), {"a": q.load("a")}, q, tq.hiding(q.root, q.tasks()))
""",
    ),
    (
        "tests/control_center/test_local_queue.py",
        r"""    lists = tq.review_lists(root)
""",
        r"""    lists = tq.review_lists(root, {})
""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Create tests/aiplatform/test_xp2_export_redaction.py with exactly this text.
```python
"""Tests that a private job's words never reach the queue's files for Brain."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import export_privacy
import task_queue as tq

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
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This handles private data: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
