---
id: rw3-window-request
kind: feature
risk: R2
priority: 1
steps: 30
minutes: 25
data_class: public
depends_on: [rw3a-window-service]
allowed_paths:
  - src/aiplatform/inference/service.py
  - tests/aiplatform/test_rw3_window_request.py
checks:
  - python -m pytest -q tests/aiplatform/test_rw3_window_request.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_service_batch_flags.py tests/aiplatform/test_rw3a_window_service.py
  - ruff check src/aiplatform/inference/service.py tests/aiplatform/test_rw3_window_request.py
  - ruff format --check src/aiplatform/inference/service.py tests/aiplatform/test_rw3_window_request.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py
---
# Model worker: a request that opens and closes the review window

## Goal
Add `POST /v1/mode` on the worker's loopback port, behind the same token check as every other request. It can open the review window or close it, and nothing else. This file is protected: an independent reviewer reads every line. Run this script:
```python
from pathlib import Path

path = Path("src/aiplatform/inference/service.py")
text = path.read_text()
old = """``GET /v1/status`` reports the pool for the router and Brain.
"""
new = """``GET /v1/status`` reports the pool for the router and Brain. ``POST /v1/mode`` opens the nightly
review window for some minutes, or closes it. Only the task queue calls it, with the token it
already holds; the coding sandbox never has that token.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if self.path not in ("/v1/run", "/v1/cancel"):
"""
new = """        if self.path not in ("/v1/run", "/v1/cancel", "/v1/mode"):
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            if self.path == "/v1/cancel":
                self._json(200, {"cancelled": service.cancel(call_id)})
                return
"""
new = """            if self.path != "/v1/run":
                self._control(body, call_id)
                return
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    def _line(self, body: dict[str, Any], call: Call) -> None:
"""
new = '''    def _control(self, body: dict[str, Any], call_id: str) -> None:
        """Answer ``/v1/cancel`` and ``/v1/mode``; a bad mode request raises ``ValueError``."""
        service = self.server.service
        if self.path == "/v1/cancel":
            self._json(200, {"cancelled": service.cancel(call_id)})
            return
        opens = body.keys() == {"mode", "family", "minutes"}
        opens = opens and (body["mode"], body["family"]) == ("S", "REVIEW")
        if not opens and body != {"mode": "L"}:
            raise ValueError("a mode request opens the review window or closes it")
        try:
            if opens:
                service.open_window(body["minutes"])
            else:
                service.close_window()
        except ValueError:
            raise
        except SwitchRefused as exc:
            self._json(409, {"error": "refused", "message": str(exc)})
        except Exception as exc:  # a model did not load; the worker lives on
            log.exception("mode switch failed")
            self._json(500, {"error": "engine_error", "message": type(exc).__name__})
        else:
            self._json(200, service.status())

    def _line(self, body: dict[str, Any], call: Call) -> None:
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_rw3_window_request.py with exactly this:
```python
# FILE tests/aiplatform/test_rw3_window_request.py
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
```
Leave out the `# FILE` line.

## Read only these
- `grep -n '^def \|^class \|    def ' src/aiplatform/inference/service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
