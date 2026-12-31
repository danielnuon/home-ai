"""Tests that a local review has the time it needs (lr10)."""

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import review_job
import review_window


def test_a_review_gets_sixty_steps_and_forty_five_minutes() -> None:
    """The queue reads the limits from the front matter, the reviewer from the text."""
    text = review_job.review_spec("abc", "a" * 40, "T", "body", "ok")
    front, body = text.split("---\n")[1], text.split("---\n", 2)[2]
    assert "\nsteps: 60\nminutes: 45\n" in front
    assert "You have 60 steps and 45 minutes" in body


def test_a_review_started_at_the_last_moment_can_finish() -> None:
    """The worker keeps the reviewer model for a whole review after the window's end."""
    settings = review_window.Settings(enabled=True, start_hour=1, hours=4)
    last = datetime.datetime(2026, 1, 2, 4, 59)
    assert review_window.ask_minutes(last, settings) >= 1 + review_job.REVIEW_MINUTES


def test_the_longest_window_stays_inside_the_workers_limit() -> None:
    """The worker refuses a window of more than 360 minutes."""
    settings = review_window.Settings(enabled=True, start_hour=1, hours=review_window.MAX_HOURS)
    first = datetime.datetime(2026, 1, 2, 1, 0)
    assert review_window.ask_minutes(first, settings) <= 360
