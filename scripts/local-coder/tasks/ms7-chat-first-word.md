---
id: ms7-chat-first-word
kind: feature
risk: R1
priority: 0
steps: 30
minutes: 25
data_class: public
allowed_paths:
  - src/aiplatform/inference/service.py
  - src/aiplatform/inference/first_word.py
  - tests/aiplatform/test_ms7_first_word.py
tests:
  - tests/aiplatform/test_ms7_first_word.py
checks:
  - python -c "import hashlib as h, pathlib as p; assert h.sha256(p.Path('src/aiplatform/inference/first_word.py').read_bytes()).hexdigest() == 'bf0c768e77d0bc8d051d3d7290937774de02b2caa983f02341b3715ffa43492d', 'not an exact copy'"
  - python -c "import hashlib as h, pathlib as p; assert h.sha256(p.Path('tests/aiplatform/test_ms7_first_word.py').read_bytes()).hexdigest() == 'd8845b50343f99889b0ead02d1c11647af28c15c5a0881f3218e427502b0b973', 'not an exact copy'"
  - python -m pytest -q tests/aiplatform/test_ms7_first_word.py tests/aiplatform/test_inference_engine_service.py tests/aiplatform/test_rw3a_window_service.py tests/aiplatform/test_service_batch_flags.py
  - ruff check src/aiplatform/inference/service.py src/aiplatform/inference/first_word.py tests/aiplatform/test_ms7_first_word.py
  - ruff format --check src/aiplatform/inference/service.py src/aiplatform/inference/first_word.py tests/aiplatform/test_ms7_first_word.py
  - mypy --follow-imports=silent src/aiplatform/inference/service.py src/aiplatform/inference/first_word.py
  - pydoclint src/aiplatform/inference/service.py src/aiplatform/inference/first_word.py
---
# Record how long chat waits for its first word (finished edit)

Adding build agents may not make chat slower (ADR-0002), and nothing records how long the Owner waits. The worker service now writes one line per interactive call to `first-word.jsonl` in its log folder: times and counts, never words.

This is finished and tested: copy it exactly. Do three things, each in its own command, then run the checks and submit. The first checks compare the new files byte for byte, so change nothing in them. If one fails, write that file again.

## 1. Create `src/aiplatform/inference/first_word.py`

```bash
cat > src/aiplatform/inference/first_word.py <<'PYEOF'
"""How long the Owner waits for chat: request to first token and first word (ADR-0002).

The worker service writes one JSON line per interactive call to ``first-word.jsonl`` in its log
folder. Adding build agents may not make chat slower than its target, and this is how that is
checked. A line holds times, counts and names of roles only, never any words of a call.
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.inference.engine import Token
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.worker import Call

DEFAULT_PATH = Path.home() / "Library" / "Logs" / "aiplatform" / "mlx-worker" / "first-word.jsonl"
"""Next to the worker's own logs, in a folder the installer makes for the Owner."""

log = logging.getLogger("aiplatform.mlx-worker")


class FirstWord:
    """The first token and first word of one call, timed from when the service took it on."""

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        """Start the clock."""
        self.clock = clock
        self.start = clock()
        self.first_token_ms: float | None = None
        self.first_word_ms: float | None = None

    def token(self, token: Token) -> None:
        """Note a token; only the first one, and the first with an answer in it, count."""
        if self.first_word_ms is not None:
            return
        passed = round((self.clock() - self.start) * 1000, 1)
        if self.first_token_ms is None:
            self.first_token_ms = passed
        if not token.reasoning and token.text.strip():
            self.first_word_ms = passed

    def line(self, call: Call, records: list[CallRecord]) -> dict[str, Any]:
        """The call as one line of the file.

        Args:
            call: The call; only its family and role are kept.
            records: The worker's records; empty when the call failed.

        Returns:
            The line. A call that ended before a token or a word has None there. ``streams``
            counts the calls running when this one started, itself included.
        """
        first = records[0] if records else None
        return {
            "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "family": str(call.family),
            "role": call.role[:40],
            "first_token_ms": self.first_token_ms,
            "first_word_ms": self.first_word_ms,
            "prompt_tokens": first.prompt_tokens if first else None,
            "cached_tokens": first.cached_tokens if first else None,
            "streams": first.streams if first else None,
            "stop_reason": records[-1].stop_reason if records else "error",
        }


def append(path: Path, line: dict[str, Any]) -> None:
    """Add ``line`` to the file; a write error is logged and never reaches the call."""
    try:
        with path.open("a") as out:
            out.write(json.dumps(line) + "\n")
    except OSError as exc:
        log.warning("first-word time not written: %s", type(exc).__name__)
PYEOF
```

## 2. Create `tests/aiplatform/test_ms7_first_word.py`

```bash
cat > tests/aiplatform/test_ms7_first_word.py <<'PYEOF'
"""Tests for the first-word times the worker service writes for chat (ms7)."""

import json
import time
from pathlib import Path
from typing import Any

import pytest

from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.engine import Token
from aiplatform.inference.families import Family
from aiplatform.inference.first_word import DEFAULT_PATH, FirstWord, append
from aiplatform.inference.ledger import CallRecord
from aiplatform.inference.service import WorkerService, serve
from aiplatform.inference.worker import Call, EngineFailed, Priority
from aiplatform.pipeline_engine.standin import standin_lock
from tests.aiplatform.test_inference_engine_service import TOKEN, script_worker

SECRET = "blue-heron"


def timer_at(*seconds: float) -> FirstWord:
    """A timer whose clock reads ``seconds``, one value per look."""
    times = iter(seconds)
    return FirstWord(clock=lambda: next(times))


def record(**fields: Any) -> CallRecord:
    """A finished call's record."""
    base: dict[str, Any] = {"time": "t", "model": "m", "family": "CONVERSE", "role": "Atlas"}
    return CallRecord(**(base | {"stop_reason": "finished"} | fields))


def test_first_token_and_first_word_are_told_apart() -> None:
    """Thinking and blank tokens start the first number, only an answer sets the second."""
    timer = timer_at(10.0, 10.25, 10.5, 11.0)
    timer.token(Token("hm", reasoning=True))
    timer.token(Token("\n"))
    assert (timer.first_token_ms, timer.first_word_ms) == (250.0, None)
    timer.token(Token("Hi"))
    timer.token(Token(" there"))  # the clock has no more values: later tokens don't look at it
    assert (timer.first_token_ms, timer.first_word_ms) == (250.0, 1000.0)


def test_a_line_holds_numbers_and_names_only() -> None:
    """The first attempt gives the sizes, the last one the stop reason; no words are kept."""
    timer = timer_at(1.0, 1.1)
    timer.token(Token(SECRET))
    call = Call(Family.CONVERSE, "A" * 50, 9, messages=({"role": "user", "content": SECRET},))
    first = record(prompt_tokens=7, cached_tokens=3, streams=5, stop_reason="loop")
    line = timer.line(call, [first, record(prompt_tokens=8, streams=1)])
    assert SECRET not in json.dumps(line)
    assert line.pop("time").endswith("+00:00")
    assert line == {
        "family": "CONVERSE",
        "role": "A" * 40,
        "first_token_ms": 100.0,
        "first_word_ms": 100.0,
        "prompt_tokens": 7,
        "cached_tokens": 3,
        "streams": 5,
        "stop_reason": "finished",
    }


def test_a_failed_call_has_a_line_without_numbers() -> None:
    """No record and no token: the reason is ``error`` and every number is None."""
    line = timer_at(1.0).line(Call(Family.CONVERSE, "Atlas", 9), [])
    assert line.pop("stop_reason") == "error"
    numbers = ("first_token_ms", "first_word_ms", "prompt_tokens", "cached_tokens", "streams")
    assert [line[name] for name in numbers] == [None] * 5


def test_a_write_error_does_not_reach_the_call(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A missing folder is logged by the error's name, without the path."""
    append(tmp_path / "gone" / "x.jsonl", {"a": 1})
    assert "first-word time not written: FileNotFoundError" in caplog.text
    assert str(tmp_path) not in caplog.text


def test_the_default_file_is_in_the_workers_log_folder() -> None:
    """The installer makes this folder, so an update from Brain needs no desk step."""
    assert DEFAULT_PATH.parts[-5:] == (
        "Library",
        "Logs",
        "aiplatform",
        "mlx-worker",
        "first-word.jsonl",
    )


def lines_of(path: Path, count: int) -> list[dict[str, Any]]:
    """The file's lines, once ``count`` are there: they are written after the reply is sent."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        lines = path.read_text().splitlines() if path.exists() else []
        if len(lines) >= count:
            return [json.loads(line) for line in lines]
        time.sleep(0.01)
    raise AssertionError(f"fewer than {count} lines")


def test_the_service_writes_chat_calls_only(tmp_path: Path) -> None:
    """A batch call leaves no line, a chat call and a failing one leave one each."""
    path = tmp_path / "first-word.jsonl"
    service = WorkerService(script_worker(delay=0.01), TOKEN, path)
    server = serve(service, port=0)
    client = RemoteWorker(standin_lock(), TOKEN, port=server.server_address[1], timeout_s=10)

    def ask(text: str, priority: Priority) -> None:
        messages = ({"role": "user", "content": text},)
        client.run(Call(Family.CONVERSE, "Atlas", 10, priority=priority, messages=messages))

    try:
        ask("hi", Priority.BATCH)
        ask("hi", Priority.INTERACTIVE)
        with pytest.raises(EngineFailed):
            ask("boom", Priority.INTERACTIVE)
        chat, failed = lines_of(path, 2)
    finally:
        server.shutdown()
    assert (chat["role"], chat["stop_reason"], chat["prompt_tokens"]) == ("Atlas", "finished", 7)
    assert chat["streams"] == 1
    assert 0 < chat["first_token_ms"] == chat["first_word_ms"] < 5000
    assert (failed["stop_reason"], failed["first_token_ms"]) == ("error", None)


def test_no_file_means_no_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A service without a file, as in every other test, writes nothing."""
    monkeypatch.chdir(tmp_path)
    service = WorkerService(script_worker(), TOKEN)
    service.note_first_word(Call(Family.CONVERSE, "Atlas", 9), FirstWord(), [])
    assert list(tmp_path.iterdir()) == []
PYEOF
```

## 3. Change the existing files with this script

Run it once. It stops without writing a file if a part is not found exactly once.

```bash
python - <<'PYEOF'
import pathlib


def swap(path, pairs):
    file = pathlib.Path(path)
    text = file.read_text()
    for old, new in pairs:
        assert text.count(old) == 1, (path, old)
        text = text.replace(old, new)
    file.write_text(text)


swap("src/aiplatform/inference/service.py", [
(r'''from aiplatform.inference.families import Family
''', r'''from aiplatform.inference.families import Family
from aiplatform.inference.first_word import DEFAULT_PATH, FirstWord, append
from aiplatform.inference.ledger import CallRecord
'''),
(r'''    def __init__(self, worker: Worker, token: str) -> None:
        """Serve ``worker`` to callers holding ``token``."""
''', r'''    def __init__(self, worker: Worker, token: str, timings: Path | None = None) -> None:
        """Serve ``worker`` to callers holding ``token``; chat's times go to ``timings``."""
'''),
(r'''        self.token = token
''', r'''        self.token = token
        self.timings = timings
'''),
(r'''        self.window_timer: threading.Timer | None = None
''', r'''        self.window_timer: threading.Timer | None = None

    def note_first_word(self, call: Call, timer: FirstWord, records: list[CallRecord]) -> None:
        """Write an interactive call's first-word time, when a file was given for it."""
        if self.timings is not None and call.priority is Priority.INTERACTIVE:
            append(self.timings, timer.line(call, records))
'''),
(r'''            self._run(service.worker, call)
''', r'''            self._run(service, call)
'''),
(r'''    def _run(self, worker: Worker, call: Call) -> None:
        def sink(token: Token, attempt: int) -> None:
''', r'''    def _run(self, service: WorkerService, call: Call) -> None:
        timer = FirstWord()
        records: list[CallRecord] = []

        def sink(token: Token, attempt: int) -> None:
            timer.token(token)
'''),
(r'''            records = worker.run(call)
''', r'''            records = service.worker.run(call)
'''),
(r'''            self._line({"records": [asdict(r) for r in records]}, call)
''', r'''            self._line({"records": [asdict(r) for r in records]}, call)
        finally:
            service.note_first_word(call, timer, records)
'''),
(r'''    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
''', r'''    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument(
        "--timings", type=Path, default=DEFAULT_PATH, help="append chat's first-word times here"
    )
    parser.add_argument(
'''),
(r'''    service = WorkerService(worker, args.token_file.read_text().strip())
''', r'''    service = WorkerService(worker, args.token_file.read_text().strip(), args.timings)
'''),
])
PYEOF
```

## Read only these
- `grep -n "def _run" -A25 src/aiplatform/inference/service.py`

## Boundaries
Only the listed paths, and no other change to them. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages.

## Done when
All checks pass.
