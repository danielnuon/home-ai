"""Tests for the request that opens and closes the review window."""

import json
import urllib.error
import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest

from aiplatform.inference.arbiter import Arbiter, Mode, SwitchRefused
from aiplatform.inference.families import Family
from aiplatform.inference.lock import Assignment
from aiplatform.inference.service import WorkerService, serve
from aiplatform.inference.worker import Worker
from tests.aiplatform.inference_world import make_engine, make_lock

OPEN: dict[str, object] = {"mode": "S", "family": "REVIEW", "minutes": 5}
CLOSE: dict[str, object] = {"mode": "L"}


class World:
    """A running service on a free port."""

    def __init__(self) -> None:
        """Start the service in mode L."""
        lock = make_lock()
        lock.assignments[Family.CODE] = Assignment("conv")
        lock.assignments[Family.REVIEW] = Assignment("conv", strong_model="coder")
        arbiter = Arbiter(lock, make_engine())
        arbiter.start()
        self.service = WorkerService(Worker(arbiter), "t" * 40)
        self.server = serve(self.service, 0)

    def mode(self) -> Mode:
        """The pool's mode."""
        return self.service.worker.arbiter.mode

    def ask(self, body: object, token: str = "t" * 40) -> tuple[int, dict[str, Any]]:
        """Send one mode request; returns the status and the answer."""
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.server.server_address[1]}/v1/mode",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read())


@pytest.fixture
def world() -> Iterator[World]:
    """The service, shut down afterwards."""
    made = World()
    yield made
    made.server.shutdown()
    made.server.server_close()
    if made.service.window_timer is not None:
        made.service.window_timer.cancel()


def test_a_wrong_token_changes_nothing(world: World) -> None:
    """The request needs the worker's token like every other one."""
    assert world.ask(OPEN, "x" * 40)[0] == 401
    assert world.mode() is Mode.L


def test_open_and_close(world: World) -> None:
    """Both answer with the pool's state; a second window is refused."""
    code, status = world.ask(OPEN)
    assert (code, status["mode"], "coder" in status["loaded"]) == (200, "S", True)
    code, refused = world.ask(OPEN)
    assert (code, refused["error"]) == (409, "refused")
    for _ in range(2):
        code, status = world.ask(CLOSE)
        assert (code, status["mode"]) == (200, "L")


@pytest.mark.parametrize(
    "body",
    [
        {**OPEN, "mode": "B"},
        {"mode": "I"},
        {**OPEN, "family": "CODE"},
        {"mode": "S", "family": "REVIEW"},
        {**OPEN, "minutes": 0},
        {**OPEN, "minutes": 361},
        {**OPEN, "minutes": True},
        {**OPEN, "minutes": "5"},
        {**OPEN, "minutes": 5.0},
        {**OPEN, "extra": 1},
        {**CLOSE, "extra": 1},
        {},
        [OPEN],
    ],
)
def test_anything_else_is_a_bad_request(world: World, body: object) -> None:
    """Only the two exact requests are accepted."""
    code, answer = world.ask(body)
    assert (code, answer["error"]) == (400, "bad_request")
    assert world.mode() is Mode.L


@pytest.mark.parametrize(
    ("fault", "code", "answer"),
    [
        (SwitchRefused("a call is running"), 409, ("refused", "a call is running")),
        (MemoryError("made-up detail"), 500, ("engine_error", "MemoryError")),
    ],
)
def test_a_switch_that_fails(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    fault: Exception,
    code: int,
    answer: tuple[str, str],
) -> None:
    """A refusal says why; an engine error gives only its kind."""

    def fails(*_args: object) -> None:
        raise fault

    monkeypatch.setattr(world.service.worker, "switch", fails)
    got, body = world.ask(OPEN)
    assert (got, (body["error"], body["message"])) == (code, answer)
