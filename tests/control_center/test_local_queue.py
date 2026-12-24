"""Local agents (decision 230): the queue's export, read safely by Brain and shown read-only."""

import dataclasses
import importlib.util
import json
import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.app import create_app
from control_center.backends.local_queue import MAX_BYTES, FileLocalQueue, parse_export
from control_center.backends.mock.local_queue import fixture
from tests.control_center.conftest import make_config

API = "/api/v1"
OWNER = {"Tailscale-User-Login": "owner@example.com"}
NOW = datetime(2026, 12, 10, 19, 0, tzinfo=UTC)

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_export", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def export(**changes: Any) -> dict[str, Any]:
    """The mock fixture as of NOW, with top-level changes."""
    return fixture(NOW) | changes


def write(path: Path, data: Any) -> FileLocalQueue:
    """Write `data` as the export and return a reader for it."""
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return FileLocalQueue(path)


# ── Brain's reader ─────────────────────────────────────────────────────────


def test_fixture_parses_into_each_state() -> None:
    """The fixture reads back with its tasks, events and review list."""
    view = parse_export(export(), NOW)
    assert view.available and not view.stale
    states = {t.id: t.state for t in view.tasks}
    assert states["i1-idea-create"] == "running"
    assert states["wi2-work-item-list"] == "review"
    assert states["p2-finance-ofx"] == "blocked"
    review = next(t for t in view.tasks if t.state == "review")
    assert review.branch == "local/wi2-work-item-list"
    assert view.events[0].task == "i1-idea-create"
    assert view.reviews[0].name == "REVIEW-phase11"


def test_the_worker_is_read_only_for_a_running_task() -> None:
    """A worker number reaches a running task; an odd value or a stopped task has none."""

    def worker(state: str, **raw: Any) -> int | None:
        task = next(t for t in fixture(NOW)["tasks"] if t["state"] == state)
        return parse_export(export(tasks=[task | raw]), NOW).tasks[0].worker

    assert worker("running", worker=2) == 2
    assert worker("running") is None
    for odd in ("2", True, 0, -1, 1.5, None):
        assert worker("running", worker=odd) is None
    assert worker("review", worker=2) is None


def test_the_number_of_workers_is_reported_or_two() -> None:
    """How many jobs run at once: what the queue says, two if it doesn't, never under what runs."""

    def workers(running: int = 1, **raw: Any) -> int:
        task = next(t for t in fixture(NOW)["tasks"] if t["state"] == "running")
        tasks = [task | {"id": f"t{i}"} for i in range(running)]
        return parse_export(export(tasks=tasks, **raw), NOW).workers

    assert workers(workers=4) == 4
    assert workers(workers=1) == 1
    assert workers(workers=16) == 16
    assert workers() == 2
    for odd in ("4", True, 0, -1, 2.5, None, 17, 10**30):
        assert workers(workers=odd) == 2
    assert workers(running=3) == 3


def test_missing_export_says_not_reported(tmp_path: Path) -> None:
    """No file yet: an empty page that says the queue has not reported."""
    view = FileLocalQueue(tmp_path / "queue.json").overview()
    assert not view.available
    assert view.problem is not None and "not reported" in view.problem
    assert view.tasks == []


def test_symlinked_export_is_refused(tmp_path: Path) -> None:
    """A link in place of the export is not followed, so it cannot point Brain at its own files."""
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps(export()))
    link = tmp_path / "queue.json"
    link.symlink_to(secret)
    view = FileLocalQueue(link).overview()
    assert not view.available
    assert view.tasks == []


def test_fifo_export_is_refused_without_hanging(tmp_path: Path) -> None:
    """A FIFO in place of the export is refused rather than read (which would block)."""
    path = tmp_path / "queue.json"
    os.mkfifo(path)
    assert not FileLocalQueue(path).overview().available


def test_oversize_export_is_refused(tmp_path: Path) -> None:
    """An export over the cap is refused unread."""
    reader = write(tmp_path / "queue.json", " " * (MAX_BYTES + 1))
    view = reader.overview()
    assert not view.available
    assert view.problem is not None and "small file" in view.problem


@pytest.mark.parametrize(
    "data",
    ["not json", "[]", json.dumps({"version": 2, "tasks": [], "events": [], "reviews": []}),
     json.dumps({"version": 1, "tasks": {}, "events": [], "reviews": []})],
)  # fmt: skip
def test_bad_shapes_show_a_problem(tmp_path: Path, data: str) -> None:
    """Anything but a version 1 object with lists is a problem, not page content."""
    view = write(tmp_path / "queue.json", data).overview()
    assert not view.available
    assert view.problem is not None and "shape" in view.problem


def test_odd_task_is_left_out_alone() -> None:
    """A task with an unknown state, or not an object, is dropped; the rest still show."""
    data = export()
    data["tasks"] = [*data["tasks"], {"id": "x", "state": "exploded"}, "junk", 7]
    view = parse_export(data, NOW)
    assert len(view.tasks) == len(fixture(NOW)["tasks"])
    assert "x" not in {t.id for t in view.tasks}


def test_text_is_capped_and_control_characters_dropped() -> None:
    """Notes are capped and lose control characters; review text keeps its newlines."""
    data = export()
    data["tasks"][0]["note"] = "\x1b[31mred\x07" + "n" * 1000
    data["reviews"][0]["text"] = "line 1\nline 2\x00"
    view = parse_export(data, NOW)
    note = view.tasks[0].note
    assert note.startswith("[31mred") and "\x1b" not in note and "\x07" not in note
    assert len(note) == 300
    assert view.reviews[0].text == "line 1\nline 2"


def test_non_numbers_become_zero() -> None:
    """Attempts and priorities that are not whole numbers read as 0."""
    data = export()
    data["tasks"][0]["attempts"] = "lots"
    data["tasks"][1]["priority"] = True
    view = parse_export(data, NOW)
    assert view.tasks[0].attempts == 0
    assert view.tasks[1].priority == 0


def test_stale_when_silent_for_hours() -> None:
    """An export over two hours old is stale; one with no time is too."""
    old = (NOW - timedelta(hours=3)).isoformat()
    idle = [t for t in fixture(NOW)["tasks"] if t["state"] != "running"]
    assert parse_export(export(updated=old, tasks=idle), NOW).stale
    assert parse_export(export(updated=None), NOW).stale
    assert not parse_export(export(updated=(NOW - timedelta(minutes=50)).isoformat()), NOW).stale


def test_running_task_past_its_limit_is_overdue() -> None:
    """A run past its minutes plus 90 minutes (kill margin, checks, push) is flagged overdue."""
    data = export()
    run = next(t for t in data["tasks"] if t["state"] == "running")
    run["minutes"] = 30
    run["started"] = (NOW - timedelta(minutes=119)).isoformat()
    assert not next(t for t in parse_export(data, NOW).tasks if t.state == "running").overdue
    run["started"] = (NOW - timedelta(minutes=121)).isoformat()
    assert next(t for t in parse_export(data, NOW).tasks if t.state == "running").overdue


def test_fingerprint_changes_with_the_file(tmp_path: Path) -> None:
    """The fingerprint changes when the export is replaced, and is empty when it is gone."""
    path = tmp_path / "queue.json"
    reader = FileLocalQueue(path)
    assert reader.fingerprint() == ""
    write(path, export())
    first = reader.fingerprint()
    tmp = tmp_path / "next.json"
    tmp.write_text(json.dumps(export(updated=NOW.isoformat())) + " ")
    tmp.replace(path)
    assert first and reader.fingerprint() != first


# ── The queue's export, read back by Brain ─────────────────────────────────


def test_queue_export_round_trips_and_leaks_nothing_else(tmp_path: Path) -> None:
    """The queue's own export reads back in Brain; pids, task folders and specs stay out."""
    out = tmp_path / "export"
    out.mkdir()
    q = tq.Queue(tmp_path / "q", out)
    for task_id, extra in (("a", ""), ("b", "depends_on: [a]\n")):
        (q.root / "inbox" / f"{task_id}.md").write_text(
            f"---\nid: {task_id}\ndata_class: public\n{extra}---\n"
            f"# Task {task_id}\n\nSECRET SPEC BODY\n"
        )
    q.ingest()
    task = q.claim(q.load("a"))
    task["pid"] = 4242
    q.save(task, "started", "pid 4242")
    q.finish(
        q.load("a"),
        {"ok": True, "branch": "local/a", "note": "2 checks passed",
         "task_dir": "/var/aiplatform/data/work/local-coder/run-a", "exit_status": "Submitted"},
    )  # fmt: skip
    (q.root / "REVIEW-phase11.md").write_text("# Review\n- local/a\n")
    (q.root / "REVIEW-phase11.md.bak").write_text("old")
    q.write_status()
    path = out / "queue.json"
    raw = path.read_text()
    assert oct(path.stat().st_mode & 0o777) == "0o640"
    for leak in ("4242", "run-a", "SECRET SPEC BODY", '"pid"', "task_dir", "old"):
        assert leak not in raw, leak
    view = FileLocalQueue(path).overview()
    assert view.available
    by_id = {t.id: t for t in view.tasks}
    assert by_id["a"].state == "review" and by_id["a"].branch == "local/a"
    assert by_id["a"].last_attempt is not None and by_id["a"].last_attempt.ok
    assert by_id["b"].waiting is None  # a is in review, so b may start on its branch
    assert [r.name for r in view.reviews] == ["REVIEW-phase11"]
    assert view.events[0].event == "review"


def test_queue_without_export_folder_writes_nothing(tmp_path: Path) -> None:
    """No export folder (install.sh has not run): the queue goes on and writes nothing there."""
    q = tq.Queue(tmp_path / "q", tmp_path / "missing")
    (q.root / "inbox" / "a.md").write_text("---\nid: a\ndata_class: public\n---\n# A\n")
    q.ingest()
    assert q.load("a")["state"] == "pending"
    assert not (tmp_path / "missing").exists()


def test_queue_tests_never_export_by_default(tmp_path: Path) -> None:
    """A queue made without an export folder (as in every test) never touches the real one."""
    assert tq.Queue(tmp_path / "q").export_dir is None


# ── The page's API ─────────────────────────────────────────────────────────


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    """The installed Brain, reading the export from tmp_path."""
    path = tmp_path / "queue.json"
    config = dataclasses.replace(
        make_config(dev_identity=False, owner_login="owner@example.com"),
        data="live",
        queue_export=path,
    )
    with TestClient(create_app(config), headers=OWNER) as client:
        yield client, path


def test_live_brain_reads_the_configured_export(live: tuple[TestClient, Path]) -> None:
    """On the installed Brain the page is built and shows the file, never the fixture."""
    client, path = live
    assert client.get(f"{API}/local-queue").json()["available"] is False
    path.write_text(json.dumps(export()))
    body = client.get(f"{API}/local-queue").json()
    assert body["available"] is True
    assert len(body["tasks"]) == len(fixture(NOW)["tasks"])
    area = next(a for a in client.get(f"{API}/build").json()["areas"] if a["path"] == "/agents")
    assert area["status"] == "built"


def test_page_is_read_only(live: tuple[TestClient, Path]) -> None:
    """Only GET exists on the queue's API: nothing can start, stop or change a task."""
    client, _ = live
    schema = client.app.openapi()  # type: ignore[attr-defined]
    ops = {m for p, o in schema["paths"].items() if "local-queue" in p for m in o}
    assert ops == {"get"}


def test_someone_else_is_refused(live: tuple[TestClient, Path]) -> None:
    """Like every Brain page, only the Owner's login gets the queue."""
    client, _ = live
    answer = client.get(f"{API}/local-queue", headers={"Tailscale-User-Login": "x@example.com"})
    assert answer.status_code == 403


def test_mock_brain_shows_the_fixture(client: TestClient) -> None:
    """On mock data (development and tests) the page shows the fixture queue."""
    body = client.get(f"{API}/local-queue").json()
    assert body["available"] is True
    assert {t["state"] for t in body["tasks"]} >= {"running", "review", "blocked", "pending"}


# ── Adversarial review cases ───────────────────────────────────────────────


def test_deep_nesting_shows_a_problem_not_a_500(tmp_path: Path) -> None:
    """JSON nested past Python's recursion limit is a problem line, not a crash."""
    view = write(tmp_path / "queue.json", "[" * 100_000).overview()
    assert not view.available


@pytest.mark.parametrize("minutes", [10**400, float("nan"), float("inf"), True, "5"])
def test_odd_minutes_read_as_zero(minutes: Any) -> None:
    """Huge, NaN, infinite, boolean or text minutes read as 0 and the page still serializes."""
    data = export()
    done = next(t for t in data["tasks"] if t["last_attempt"])
    done["last_attempt"]["minutes"] = minutes
    view = parse_export(data, NOW)
    assert next(t for t in view.tasks if t.id == done["id"]).last_attempt.minutes == 0.0  # type: ignore[union-attr]
    view.model_dump_json()


def test_nan_in_the_file_still_answers(live: tuple[TestClient, Path]) -> None:
    """A NaN written into the export still gives the page, not a 500."""
    client, path = live
    path.write_text(json.dumps(export()).replace('"minutes": 3.3', '"minutes": NaN'))
    assert client.get(f"{API}/local-queue").status_code == 200


def test_counts_come_from_the_tasks_shown() -> None:
    """Brain counts the tasks it shows; the export's own counts are ignored."""
    data = export(counts={"running": 99})
    data["tasks"].append({"id": "x", "state": "exploded"})
    view = parse_export(data, NOW)
    assert view.counts["running"] == 1
    assert sum(view.counts.values()) == len(view.tasks)


def test_stale_allows_a_long_run_but_not_a_future_time() -> None:
    """A long healthy run is not stale; an export dated in the future is."""
    data = export(updated=(NOW - timedelta(hours=3)).isoformat())
    run = next(t for t in data["tasks"] if t["state"] == "running")
    run["minutes"], run["started"] = 240, (NOW - timedelta(hours=3)).isoformat()
    assert not parse_export(data, NOW).stale
    assert parse_export(export(updated=(NOW + timedelta(hours=1)).isoformat()), NOW).stale


def test_export_cuts_paths_and_agent_output(tmp_path: Path) -> None:
    """Notes lose paths and the agent's output tail before they reach Brain's copy."""
    q = tq.Queue(tmp_path / "q")
    (q.root / "inbox" / "a.md").write_text(
        "---\nid: a\ndata_class: public\nmax_attempts: 5\n---\n# A\n"
    )
    q.ingest()
    for note in (
        "run.py gave no result: SECRET AGENT OUTPUT",
        "supervisor error: FileNotFoundError('/Users/owner/home-ai/repo/x')",
    ):
        q.finish(q.claim(q.load("a")), {"ok": False, "note": note})
        task = tq.export_task(q.load("a"), {"a": q.load("a")}, q, tq.hiding(q.root, q.tasks()))
        text = json.dumps(task)
        assert "SECRET" not in text and "/Users/owner" not in text, text


def test_review_lists_skip_links_dirs_and_unreadable(tmp_path: Path) -> None:
    """Only plain, single-link REVIEW files are exported; the others are skipped, not fatal."""
    root = tmp_path / "q"
    root.mkdir()
    other = tmp_path / "secret.txt"
    other.write_text("owner secret")
    (root / "REVIEW-a.md").write_text("good")
    (root / "REVIEW-b.md").mkdir()
    (root / "REVIEW-c.md").symlink_to(other)
    os.link(other, root / "REVIEW-d.md")
    unreadable = root / "REVIEW-e.md"
    unreadable.write_text("x")
    unreadable.chmod(0)
    lists = tq.review_lists(root, {})
    assert [r["name"] for r in lists][:1] == ["REVIEW-a"]
    assert "owner secret" not in json.dumps(lists)


def test_export_failure_never_stops_the_queue(tmp_path: Path, monkeypatch: Any) -> None:
    """Any error while building Brain's copy is logged; the queue's own save goes through."""
    out = tmp_path / "export"
    out.mkdir()
    q = tq.Queue(tmp_path / "q", out)

    def boom(*_: Any) -> None:
        raise KeyError("odd history")

    monkeypatch.setattr(tq, "export_view", boom)
    (q.root / "inbox" / "a.md").write_text("---\nid: a\ndata_class: public\n---\n# A\n")
    q.ingest()
    assert q.load("a")["state"] == "pending"
    assert "export to" in (q.root / "logs" / "supervisor.log").read_text()


def test_export_refuses_nan_and_leaves_no_temp_file(tmp_path: Path) -> None:
    """The queue never writes NaN for Brain, and a refused write leaves nothing behind."""
    with pytest.raises(ValueError):
        tq.export_status(tmp_path, {"minutes": float("nan")})
    assert list(tmp_path.iterdir()) == []


def test_superseded_task_reads_back_with_its_replacements() -> None:
    """Brain shows a split task as superseded, linked to its replacements."""
    view = parse_export(export(), NOW)
    split = next(t for t in view.tasks if t.state == "superseded")
    assert split.replaced_by == ["p1a-csv-amount"]
    data = export()
    data["tasks"][0]["replaced_by"] = "not a list"
    assert parse_export(data, NOW).tasks[0].replaced_by == []


def test_activity_keeps_the_latest_24_hours_once_each() -> None:
    """Only the newest 24 buckets are kept, one per hour, with bad counts as 0."""
    hours = [
        {
            "hour": (NOW - timedelta(hours=30 - i)).isoformat(),
            "started": 1,
            "finished": i,
            "failed": -3,
        }
        for i in range(30)
    ]
    hours.append(dict(hours[-1]))
    hours.append({"hour": "nonsense", "started": 1})
    view = parse_export(export(activity=hours), NOW)
    assert len(view.activity) == 22  # newest 24 entries: one repeat hour, one without a time
    assert view.activity[-1].finished == 29
    assert all(h.failed == 0 for h in view.activity)
