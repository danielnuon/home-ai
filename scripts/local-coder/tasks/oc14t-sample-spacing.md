---
id: oc14t-sample-spacing
kind: tests
risk: R0
priority: 3
steps: 20
minutes: 20
data_class: public
replaces: [oc13t-sample-spacing]
allowed_paths:
  - tests/aiplatform/test_queue_sample_lines.py
  - tests/aiplatform/test_queue_sample_clock_high.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_sample_lines.py tests/aiplatform/test_queue_sample_clock_high.py
  - ruff check tests/aiplatform/test_queue_sample_lines.py tests/aiplatform/test_queue_sample_clock_high.py
  - ruff format --check tests/aiplatform/test_queue_sample_lines.py tests/aiplatform/test_queue_sample_clock_high.py
---
# Test the spacing and line format of queue occupancy samples

## Goal
Two mistakes in the queue's occupancy sampling would pass today's tests: records without a newline, and adding two clock values instead of subtracting them. Create the two test files below, exactly as written, then run the checks. The code already works: change no other file. If a check fails, compare your file with the text below before anything else.

You need to read no other file, and there is no git here.

## File 1: tests/aiplatform/test_queue_sample_lines.py
```python
"""Each occupancy sample is its own line of JSON."""

import json

from tests.aiplatform.test_queue_occupancy_log import tq


def test_two_samples_are_two_lines(tmp_path):
    """Two samples give two lines that each parse on their own."""
    q = tq.Queue(tmp_path / "q")
    tq._log_occupancy(q, 0, [])
    tq._log_occupancy(q, 1, [])
    lines = (q.root / "occupancy.jsonl").read_text().splitlines()
    assert [json.loads(line)["running"] for line in lines] == [0, 1]
```

## File 2: tests/aiplatform/test_queue_sample_clock_high.py
```python
"""Occupancy samples stay a minute apart when the clock starts high."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

from tests.aiplatform.test_queue_occupancy_log import tq


def test_samples_are_a_minute_apart_when_the_clock_starts_high(monkeypatch):
    """1001 and 1059.9 are too soon after the sample at 1000; 1060 is not."""
    clock = Mock(side_effect=[1000.0, 1000.0, 1001.0, 1059.9, 1060.0])
    q = MagicMock()
    q.eligible = Mock(side_effect=[[{"id": "a"}], [], [], []])
    rounds = []

    def fake_collect(_queue, running):
        rounds.append(1)
        if len(rounds) == 4:
            running.clear()

    samples = []
    monkeypatch.setattr(tq.occupancy, "SAMPLE_EVERY_S", 60)
    monkeypatch.setattr(tq, "ThreadPoolExecutor", MagicMock())
    monkeypatch.setattr(tq, "time", SimpleNamespace(monotonic=clock, sleep=Mock()))
    monkeypatch.setattr(tq, "_poll_update", lambda _q, _check, last, draining: (last, draining))
    monkeypatch.setattr(tq, "collect", fake_collect)
    monkeypatch.setattr(tq, "_log_occupancy", lambda *_args: samples.append(clock.call_count))

    tq.supervise(q, 1, Mock())

    assert samples == [2, 5]
```

## Done when
Every check passes in /work.
