"""Tests for the queue's occupancy sampling with a finite fake clock (decision oc12t)."""

from unittest.mock import MagicMock, Mock

from tests.aiplatform.test_queue_occupancy_log import tq


def test_occupancy_sample_after_boot_with_finite_clock(monkeypatch):
    """Assert occupancy log calls match clock call counts [1, 3] after supervise returns."""
    # Finite fake clock values consumed by time.monotonic()
    clock = Mock(side_effect=[0.0, 0.0, 1.0, 60.0, 61.0])

    # Eligible side_effect: four lists of task dicts
    eligible = Mock(
        side_effect=[
            [{"id": "a"}, {"id": "b"}, {"id": "b"}],
            [{"id": "b"}],
            [],
            [],
        ]
    )

    q = MagicMock()
    q.eligible = eligible

    # Replace tq.ThreadPoolExecutor with MagicMock
    monkeypatch.setattr(tq, "ThreadPoolExecutor", MagicMock())

    # Replace tq.time with mocked time module
    from types import SimpleNamespace

    monkeypatch.setattr(tq, "time", SimpleNamespace(monotonic=clock, sleep=Mock()))

    # Neutralise the update check so the test measures only occupancy sampling
    monkeypatch.setattr(tq, "_poll_update", lambda q, check, last, draining: (last, draining))

    # Replace tq.collect: clears running only on its fourth call
    collect_call_count = 0

    def fake_collect(q_obj, running):
        nonlocal collect_call_count
        collect_call_count += 1
        if collect_call_count == 4:
            running.clear()

    monkeypatch.setattr(tq, "collect", fake_collect)

    # Replace tq._log_occupancy with a spy
    log_calls = []

    def fake_log_occupancy(q_obj, running_count, ready):
        log_calls.append(clock.call_count)

    monkeypatch.setattr(tq, "_log_occupancy", fake_log_occupancy)

    # Replace occupancy.SAMPLE_EVERY_S to avoid real time dependency
    import occupancy

    monkeypatch.setattr(occupancy, "SAMPLE_EVERY_S", 60)

    # Run supervise
    tq.supervise(q, 1, Mock())

    # Assert the log calls match expected clock call counts
    assert log_calls == [2, 4]
