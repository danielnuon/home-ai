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
