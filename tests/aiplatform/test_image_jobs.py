"""Image jobs and image mode: chat stays on fallback, the pool always returns to L (Phase 15.2)."""

import hashlib
import inspect
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference import image_jobs
from aiplatform.inference.arbiter import IMAGE, ArbiterSettings, Mode
from aiplatform.inference.families import Family
from aiplatform.inference.image_jobs import (
    ImageError,
    ImageQueue,
    ImageRequest,
    ImageSession,
    MockImageEngine,
    parse_request,
    request_from_json,
)
from tests.aiplatform.inference_world import make_arbiter

ARGS = {"prompt": "a lighthouse at dusk", "workspace": "personal", "data_class": "internal"}


class SeededQueue(ImageQueue):
    """The queue bodies as tasks g1 to g3 must write them, for these tests."""

    def next_queued(self) -> tuple[str, ImageRequest] | None:
        """The oldest queued job."""
        row = self.conn.execute(
            "SELECT id, request_json FROM image_jobs WHERE status = 'queued' "
            "ORDER BY created, id LIMIT 1"
        ).fetchone()
        return None if row is None else (row["id"], request_from_json(row["request_json"]))

    def start(self, job_id: str) -> None:
        """Queued to running."""
        cursor = self.conn.execute(
            "UPDATE image_jobs SET status = 'running', started = ? "
            "WHERE id = ? AND status = 'queued'",
            (self.clock(), job_id),
        )
        if cursor.rowcount != 1:
            raise ImageError("not queued")

    def finish(self, job_id: str, status: str, *, output_path: str, error: str) -> None:
        """Running to done or failed."""
        self.conn.execute(
            "UPDATE image_jobs SET status = ?, output_path = ?, error = ?, finished = ? "
            "WHERE id = ? AND status = 'running'",
            (status, output_path or None, error or None, self.clock(), job_id),
        )

    def status(self, job_id: str) -> str:
        """A job's status (test helper)."""
        return str(
            self.conn.execute("SELECT status FROM image_jobs WHERE id = ?", (job_id,)).fetchone()[0]
        )


def _setup(tmp_path: Path, **settings: Any) -> tuple[ImageSession, SeededQueue, MockImageEngine]:
    """A started arbiter in mode L, an empty queue, a mock engine and an output folder."""
    arbiter, _, _ = make_arbiter(settings=ArbiterSettings(**settings) if settings else None)
    ticks = iter(range(1, 10_000))
    queue = SeededQueue(sqlite3.connect(":memory:", isolation_level=None), lambda: next(ticks))
    engine = MockImageEngine()
    return ImageSession(arbiter, queue, engine, tmp_path), queue, engine


def _request(**changes: Any) -> ImageRequest:
    """A checked request."""
    return parse_request({**ARGS, **changes}, "aitools")


def test_jobs_run_in_mode_i_with_chat_on_fallback(tmp_path: Path) -> None:
    """While images render the pool holds image, fallback and EMBED, and chat uses fallback."""
    session, queue, engine = _setup(tmp_path)
    arbiter = session.arbiter
    seen: list[tuple[Mode, str | None, bool]] = []

    def stop_reason() -> str | None:
        seen.append(
            (arbiter.mode, arbiter.serving_model(Family.CONVERSE), IMAGE in arbiter.state.loaded)
        )
        return None

    first, second = queue.enqueue(_request()), queue.enqueue(_request(seed=7))
    report = session.run(stop_reason)
    assert report.done == [first, second] and report.entered_image_mode
    assert seen[1:] == [(Mode.I, arbiter.lock.fallback, True)] * 2
    assert arbiter.mode is Mode.L and IMAGE not in arbiter.state.loaded
    assert (tmp_path / f"{first}.png").exists() and len(engine.rendered) == 2


def test_nothing_switches_without_queued_jobs(tmp_path: Path) -> None:
    """An empty queue never enters image mode or spends a switch."""
    session, _, _ = _setup(tmp_path)
    report = session.run(lambda: None)
    assert not report.entered_image_mode and session.arbiter.history == [(Mode.F, Mode.L)]


def test_a_stop_reason_before_start_leaves_jobs_queued(tmp_path: Path) -> None:
    """Quiet hours, pressure or an end-image-mode record keep the pool in L."""
    session, queue, _ = _setup(tmp_path)
    job = queue.enqueue(_request())
    assert session.run(lambda: "quiet hours").stopped == "quiet hours"
    assert queue.status(job) == "queued" and session.arbiter.mode is Mode.L


def test_a_stop_between_jobs_returns_to_l(tmp_path: Path) -> None:
    """Ending image mode stops after the running job, and the rest stay queued."""
    session, queue, _ = _setup(tmp_path)
    jobs = [queue.enqueue(_request()) for _ in range(3)]
    answers = iter([None, None, "end_image_mode"])
    report = session.run(lambda: next(answers))
    assert report.done == jobs[:1] and report.stopped == "end_image_mode"
    assert queue.status(jobs[2]) == "queued" and session.arbiter.mode is Mode.L


def test_a_failed_job_does_not_stop_the_rest(tmp_path: Path) -> None:
    """An engine failure fails only that job; the pool still returns to L."""
    session, queue, engine = _setup(tmp_path)
    first, second = queue.enqueue(_request()), queue.enqueue(_request())
    engine.fail = True
    report = session.run(lambda: None)
    assert report.failed == [first] and report.done == [second]
    assert queue.status(first) == "failed" and session.arbiter.mode is Mode.L


def test_an_unexpected_error_still_returns_to_l(tmp_path: Path) -> None:
    """Even a queue error mid-run leaves the pool in L."""
    session, queue, _ = _setup(tmp_path)
    queue.enqueue(_request())

    def broken(*_: Any, **__: Any) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    queue.finish = broken  # type: ignore[method-assign]
    with pytest.raises(sqlite3.OperationalError):
        session.run(lambda: None)
    assert session.arbiter.mode is Mode.L


def test_a_busy_pool_or_spent_switches_leave_jobs_queued(tmp_path: Path) -> None:
    """Image mode never preempts S or B, and the hourly switch cap holds."""
    session, queue, _ = _setup(tmp_path, max_switches_per_hour=1)
    job = queue.enqueue(_request())
    session.arbiter.enter(Mode.S, family=Family.CODE)
    assert "busy in mode S" in session.run(lambda: None).stopped
    session.arbiter.enter(Mode.L)
    assert "switch cap" in session.run(lambda: None).stopped
    assert queue.status(job) == "queued" and session.arbiter.mode is Mode.L


def test_a_job_that_cannot_start_ends_the_run(tmp_path: Path) -> None:
    """A start that keeps failing cannot loop forever."""
    session, queue, _ = _setup(tmp_path)
    queue.enqueue(_request())

    def refuse(_: str) -> None:
        raise ImageError("not queued")

    queue.start = refuse  # type: ignore[method-assign]
    assert "could not be started" in session.run(lambda: None).stopped
    assert session.arbiter.mode is Mode.L


def test_enqueue_caps_the_waiting_jobs(tmp_path: Path) -> None:
    """The 21st waiting job is refused."""
    _, queue, _ = _setup(tmp_path)
    ids = {queue.enqueue(_request()) for _ in range(image_jobs.MAX_QUEUED)}
    assert len(ids) == image_jobs.MAX_QUEUED and all(i.startswith("img_") for i in ids)
    with pytest.raises(ImageError, match="already waiting"):
        queue.enqueue(_request())


def test_a_good_request_round_trips() -> None:
    """Defaults fill in, the prompt is stripped, and the stored JSON reads back equal."""
    request = parse_request({**ARGS, "prompt": "  a cat\n", "seed": 0}, "aitools")
    assert (request.prompt, request.width, request.height, request.steps) == (
        "a cat",
        1024,
        1024,
        4,
    )
    stored = image_jobs.json.dumps(image_jobs.asdict(request))
    assert request_from_json(stored) == request


@pytest.mark.parametrize(
    "changes",
    [
        {"prompt": ""},
        {"prompt": "   "},
        {"prompt": 5},
        {"prompt": "x" * 1001},
        {"prompt": "a\x00b"},
        {"prompt": "a\x1bb"},
        {"width": 1000},
        {"height": 2048},
        {"width": True},
        {"steps": True},
        {"width": "1024"},
        {"steps": 0},
        {"steps": 9},
        {"seed": -1},
        {"seed": 2**32},
        {"workspace": "Personal"},
        {"workspace": "../x"},
        {"data_class": "restricted"},
        {"data_class": None},
        {"model": "other"},
        {"out_path": "/etc/x"},
    ],
)
def test_bad_requests_are_refused(changes: dict[str, Any]) -> None:
    """Every argument is checked strictly, and nothing else may be passed."""
    with pytest.raises(ImageError):
        parse_request({**ARGS, **changes}, "aitools")


def test_non_object_arguments_are_refused() -> None:
    """A list or string is not an argument object."""
    with pytest.raises(ImageError):
        parse_request(["prompt"], "aitools")  # type: ignore[arg-type]


SOURCE_PINS = {
    "parse_request": "978a62ee443265f2",
    "_int": "f2262338790dfb13",
    "request_from_json": "f812a6e12275f588",
    "ImageRequest": "9fb94b99247ecd81",
    "ImageQueue.__init__": "1de93100fcfb2115",
    "ImageQueue.enqueue": "5e0eda1b47fbf4e9",
    "ImageSession.run": "665bc5e3c2fb1fd2",
    "ImageSession._drain": "6ccfc8b657ceac77",
}
"""sha256 prefix of the source Claude wrote; queue tasks write the queue's stub bodies only."""

DOC_PINS = {
    "ImageQueue.next_queued": "e95691a2dadfbdf8",
    "ImageQueue.start": "7d9b25845c8d8bfa",
    "ImageQueue.finish": "58edbd5c9efe520b",
    "ImageQueue.cancel": "551d1ad98455da30",
    "ImageQueue.requeue_running": "e872bab8668494cf",
    "ImageQueue.jobs": "3f4ff6dbe0a4ae9d",
}


def _prefix(text: str) -> str:
    """A 16-character sha256 prefix."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _named(name: str) -> Any:
    """The object ``name`` (dotted) in ``image_jobs``."""
    obj: Any = image_jobs
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


@pytest.mark.parametrize("name", sorted(SOURCE_PINS))
def test_the_checked_code_is_unchanged(name: str) -> None:
    """The checks and the session are Claude's; a queue task that edits them fails here."""
    assert _prefix(inspect.getsource(_named(name))) == SOURCE_PINS[name]


@pytest.mark.parametrize("name", sorted(DOC_PINS))
def test_the_stub_contracts_are_unchanged(name: str) -> None:
    """The docstrings the queue tasks implement against are Claude's."""
    assert _prefix(inspect.getdoc(_named(name)) or "") == DOC_PINS[name]


def test_the_schema_and_limits_are_unchanged() -> None:
    """The table and the request limits are Claude's."""
    limits = (
        image_jobs.SCHEMA,
        sorted(image_jobs.SIDES),
        image_jobs.STEPS_DEFAULT,
        image_jobs.STEPS_MAX,
        image_jobs.MAX_PROMPT,
        image_jobs.MAX_QUEUED,
        image_jobs.SEED_MAX,
        sorted(image_jobs.DATA_CLASSES),
        sorted(image_jobs.ARG_KEYS),
        image_jobs.STATUSES,
        image_jobs.WORKSPACE.pattern,
        image_jobs.CONTROL.pattern,
    )
    assert _prefix(repr(limits)) == "cb70e7b3e73efa9b"
