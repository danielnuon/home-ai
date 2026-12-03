"""Shared fixtures: a short directory for sockets (Unix socket paths are limited to ~104 bytes)."""

import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture
def sock_dir() -> Iterator[Path]:
    """A fresh directory under /tmp whose paths fit a Unix socket address."""
    path = Path(tempfile.mkdtemp(prefix="aip-", dir="/tmp"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


class RecordingAudit:
    """An audit sink that keeps what it was given."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, object]] = []

    def emit(self, event: dict[str, object]) -> bool:
        """Keep the event."""
        self.events.append(event)
        return True


@pytest.fixture
def audit() -> RecordingAudit:
    """A fresh recording audit sink."""
    return RecordingAudit()
