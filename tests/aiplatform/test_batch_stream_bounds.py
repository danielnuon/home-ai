"""Tests that invalid --batch-streams values are rejected before model initialization (R-64)."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from aiplatform.inference import service
from aiplatform.inference.worker import LOCAL_CONCURRENCY_LIMIT


class _MustNotStart(Exception):
    """Raised when code runs that must not start."""


@pytest.mark.parametrize(
    "value",
    [0, -1, LOCAL_CONCURRENCY_LIMIT + 1],
)
def test_main_rejects_invalid_batch_streams_before_init(
    value: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """service.main with invalid --batch-streams fails with argparse error before init."""
    monkeypatch.setattr(service.lockfile, "load", Mock(side_effect=_MustNotStart("must not start")))
    monkeypatch.setattr(service, "MlxLmEngine", Mock(side_effect=_MustNotStart("must not start")))
    monkeypatch.setattr(service, "serve", Mock(side_effect=_MustNotStart("must not start")))

    with pytest.raises(SystemExit) as exc_info:
        service.main(["--batch-streams", str(value), "--token-file", "unused"])
    assert exc_info.value.code == 2

    err = capsys.readouterr().err
    assert "--batch-streams" in err


def test_build_worker_rejects_invalid_batch_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """build_worker with invalid batch_streams raises ValueError before Arbiter construction."""
    lock = SimpleNamespace(plan=SimpleNamespace(batch_streams=2))
    engine: Any = object()

    arbiter_mock = Mock(side_effect=_MustNotStart("must not start"))
    monkeypatch.setattr(service, "Arbiter", arbiter_mock)

    with pytest.raises(ValueError):
        service.build_worker(lock, engine, batch_streams=0)

    arbiter_mock.assert_not_called()

    with pytest.raises(ValueError):
        service.build_worker(lock, engine, batch_streams=-1)

    arbiter_mock.assert_not_called()

    with pytest.raises(ValueError):
        service.build_worker(lock, engine, batch_streams=LOCAL_CONCURRENCY_LIMIT + 1)

    arbiter_mock.assert_not_called()
