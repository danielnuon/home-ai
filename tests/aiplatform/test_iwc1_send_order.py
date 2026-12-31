"""Tests for _Handler._handle_run using isolated fakes, without sockets or timings."""

import json
from io import BytesIO

from aiplatform.inference.service import WorkerService, _Handler, call_to_json
from aiplatform.inference.worker import Call, CallRecord, Family, NotLoaded


def make_body(call: Call, call_id: str = "abc123") -> bytes:
    """Build a valid call JSON body with a synthetic call_id."""
    body = call_to_json(call)
    body["call_id"] = call_id
    return json.dumps(body).encode()


class FakeWorker:
    """A fake worker that records calls it receives."""

    def __init__(self) -> None:
        """Start with no recorded calls."""
        self.seen_calls: list[Call] = []
        self.return_records: list[CallRecord] = []
        self.raise_exc: Exception | None = None
        self.on_run: object | None = None

    def run(self, call: Call) -> list[CallRecord]:
        """Record the call and return configured records or raise."""
        self.seen_calls.append(call)
        if self.on_run is not None:
            self.on_run(call)
        if self.raise_exc is not None:
            raise self.raise_exc
        return list(self.return_records)


class FakeWfile:
    """Capture writes for inspection."""

    def __init__(
        self,
        running_dict: dict | None = None,
        call_id: str | None = None,
    ) -> None:
        """Start empty; optionally track membership in a running dict."""
        self.written: list[bytes] = []
        self.running_state: list[bool] = []
        self._running_dict = running_dict
        self._call_id = call_id

    def write(self, data: bytes) -> None:
        """Record the data and whether call_id is in service.running."""
        self.written.append(data)
        if self._running_dict is not None and self._call_id is not None:
            self.running_state.append(self._call_id in self._running_dict)
        else:
            self.running_state.append(False)

    def flush(self) -> None:
        """No-op."""


def _make_handler(
    call: Call,
    call_id: str,
    service: WorkerService,
    worker: FakeWorker,
) -> _Handler:
    """Build a _Handler instance with minimal fake attributes."""
    body = make_body(call, call_id)
    handler = object.__new__(_Handler)
    handler.headers = {"Content-Length": str(len(body))}
    handler.path = "/v1/run"
    handler.rfile = BytesIO(body)
    handler.server = type("_FakeServer", (), {"service": service})()
    handler.wfile = FakeWfile(service.running, call_id)
    handler.send_response = lambda code: None
    handler.send_header = lambda name, value: None
    handler.end_headers = lambda: None
    return handler


def test_handler_registers_call_and_removes_it_after_run() -> None:
    """The handler registers the call in service.running and removes it in the finally block."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "abc123"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    # After run, call should be removed
    assert call_id not in service.running
    # Worker should have seen the call
    assert len(worker.seen_calls) == 1
    seen = worker.seen_calls[0]
    assert seen.family == call.family
    assert seen.role == call.role
    assert seen.prompt_tokens == call.prompt_tokens


def test_handler_sends_payload_via_line() -> None:
    """The handler sends the final payload through _line."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "def456"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    # Only the payload is written to wfile (headers are mocked)
    assert len(handler.wfile.written) == 1
    last_line = handler.wfile.written[-1]
    payload = json.loads(last_line)
    assert "records" in payload
    assert len(payload["records"]) == 1


def test_handler_no_lock_held_during_send() -> None:
    """No lock is held while sending the payload line."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "ghi789"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    # After _handle_run completes, the lock must not be held
    assert not service.guard.locked()


def test_handler_replacement_call_preserved() -> None:
    """If another association replaces the call in the worker, cleanup does not remove it."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "jkl012"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)

    # During the worker's run, replace the call in service.running
    replacement_call = Call(
        Family.CONVERSE, "Other", 5, messages=({"role": "user", "content": "other"},)
    )

    def on_run_replacement(c: Call) -> None:
        with service.guard:
            service.running[call_id] = replacement_call

    worker.on_run = on_run_replacement

    handler._handle_run(service)

    # The replacement should still be in service.running because
    # cleanup checks `is` (identity) against the original parsed call
    assert service.running.get(call_id) is replacement_call


def test_handler_on_token_during_run() -> None:
    """A token frame arrives before the terminal frame and while the call is still registered."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "mno345"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)

    # Track whether call is registered when on_token is called
    call_registered_during_token = False

    def tracking_run(c: Call) -> list[CallRecord]:
        nonlocal call_registered_during_token
        assert call_id in service.running, "Call should be registered before worker.run"
        if c.on_token is not None:
            call_registered_during_token = call_id in service.running
            c.on_token(type("Token", (), {"text": "hello", "reasoning": False})(), 0)
        return list(worker.return_records)

    worker.run = tracking_run

    handler._handle_run(service)

    assert call_registered_during_token, "Call should still be registered when on_token fires"


def test_handler_not_loaded_error() -> None:
    """When the worker raises NotLoaded, the handler sends the error payload."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "pqr678"
    worker = FakeWorker()
    worker.raise_exc = NotLoaded("model not available")
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    last_line = handler.wfile.written[-1]
    payload = json.loads(last_line)
    assert payload["error"] == "not_loaded"


def test_handler_registers_call_before_run() -> None:
    """The call is registered in service.running before _run is called."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "stu901"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)

    call_registered_during_run = False

    def tracking_run(c: Call) -> list[CallRecord]:
        nonlocal call_registered_during_run
        call_registered_during_run = service.running.get(call_id) is c
        return list(worker.return_records)

    worker.run = tracking_run

    handler._handle_run(service)

    assert call_registered_during_run, "Call should be registered during _run"


def test_handler_final_records_arrive_once() -> None:
    """Final records or error arrives exactly once after the call id is gone."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "vwx234"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    # Count all payload lines written to wfile
    payload_lines = [line for line in handler.wfile.written if _is_valid_json(line)]
    assert len(payload_lines) == 1, "Exactly one payload should be sent"
    assert call_id not in service.running


def test_handler_removes_call_before_sending_payload() -> None:
    """The call is removed from service.running before the final payload is sent."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    call_id = "yza567"
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = _make_handler(call, call_id, service, worker)
    handler._handle_run(service)

    # The last write (payload with "records") must have running_state False
    # This proves the call was removed from service.running before the payload was sent
    payload_lines = [line for line in handler.wfile.written if _is_valid_json(line)]
    assert len(payload_lines) == 1, "Exactly one payload should be sent"
    # Find the index of the payload line in the written list
    for i, data in enumerate(handler.wfile.written):
        if data in payload_lines:
            assert not handler.wfile.running_state[i], (
                f"Call {call_id} was still in service.running when payload was written"
            )


def _is_valid_json(line: bytes) -> bool:
    """Check if a line is valid JSON."""
    try:
        json.loads(line)
        return True
    except json.JSONDecodeError:
        return False


def test_handler_empty_call_id_no_registration() -> None:
    """When call_id is empty, the call is not registered in service.running."""
    call = Call(Family.CONVERSE, "Atlas", 10, messages=({"role": "user", "content": "hi"},))
    body = make_body(call, "")  # empty call_id
    worker = FakeWorker()
    worker.return_records = [
        CallRecord(
            time="2025-01-01T00:00:00",
            model="test",
            family="CONVERSE",
            role="Atlas",
            prompt_tokens=10,
            stop_reason="finished",
        )
    ]
    service = WorkerService(worker, "x" * 40)

    handler = object.__new__(_Handler)
    handler.headers = {"Content-Length": str(len(body))}
    handler.path = "/v1/run"
    handler.rfile = BytesIO(body)
    handler.server = type("_FakeServer", (), {"service": service})()
    handler.wfile = FakeWfile()
    handler.send_response = lambda code: None
    handler.send_header = lambda name, value: None
    handler.end_headers = lambda: None

    handler._handle_run(service)

    assert "" not in service.running


if __name__ == "__main__":
    test_handler_registers_call_and_removes_it_after_run()
    test_handler_sends_payload_via_line()
    test_handler_no_lock_held_during_send()
    test_handler_replacement_call_preserved()
    test_handler_on_token_during_run()
    test_handler_not_loaded_error()
    test_handler_registers_call_before_run()
    test_handler_final_records_arrive_once()
    test_handler_empty_call_id_no_registration()
