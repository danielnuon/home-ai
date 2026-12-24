"""install-queue.sh reloads the queue's LaunchAgent without racing launchd's bootout."""

from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "install-queue.sh"


def _lines() -> list[str]:
    """The script's lines, stripped."""
    return [line.strip() for line in SCRIPT.read_text().splitlines()]


def test_waits_for_unload_between_bootout_and_bootstrap() -> None:
    """The wait on ``launchctl print`` comes after bootout and before the first bootstrap."""
    lines = _lines()
    bootout = next(i for i, x in enumerate(lines) if "launchctl bootout" in x)
    wait = next(i for i, x in enumerate(lines) if "launchctl print" in x and "seq 20" in x)
    load = next(i for i, x in enumerate(lines) if "launchctl bootstrap" in x)
    assert bootout < wait < load


def test_bootstrap_is_retried() -> None:
    """The first bootstrap sits in a retry loop, not on a line of its own."""
    loads = [x for x in _lines() if "launchctl bootstrap" in x]
    assert loads[0].startswith("for _ in 1 2 3 4 5;")
    assert len(loads) == 2
