"""Tests for local_start."""

from datetime import UTC, date, datetime

from aiplatform.operations.schedule import local_start


def test_winter_time():
    """January 15 at 06:30 local is 14:30 UTC."""
    assert local_start(date(2027, 1, 15), "06:30") == datetime(2027, 1, 15, 14, 30, tzinfo=UTC)


def test_summer_time():
    """July 15 at 06:30 local is 13:30 UTC."""
    assert local_start(date(2027, 7, 15), "06:30") == datetime(2027, 7, 15, 13, 30, tzinfo=UTC)


def test_skipped_time():
    """02:30 on spring-forward day 2027-03-14 gives 10:30 UTC."""
    assert local_start(date(2027, 3, 14), "02:30") == datetime(2027, 3, 14, 10, 30, tzinfo=UTC)


def test_repeated_time():
    """01:30 on fall-back day 2027-11-07 gives 08:30 UTC."""
    assert local_start(date(2027, 11, 7), "01:30") == datetime(2027, 11, 7, 8, 30, tzinfo=UTC)


def test_next_day():
    """16:00 on January 15 crosses midnight to 00:00 UTC next day."""
    assert local_start(date(2027, 1, 15), "16:00") == datetime(2027, 1, 16, 0, 0, tzinfo=UTC)
