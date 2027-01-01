"""Tests for runs_on."""

from datetime import date

from aiplatform.operations.schedule import JobSpec, runs_on


def test_daily_job_runs_on_date():
    """A daily job on date(2027, 1, 1) gives True."""
    spec = JobSpec(id="1", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    assert runs_on(spec, date(2027, 1, 1)) is True


def test_mon_fri_false_on_saturday():
    """days='mon-fri' on date(2027, 1, 2), a Saturday, gives False."""
    spec = JobSpec(
        id="2", name="Job", section="x", heavy=True, job_class="c", at="02:00", days="mon-fri"
    )
    assert runs_on(spec, date(2027, 1, 2)) is False


def test_nth_sunday_true():
    """days='sun', nth=1 gives True on date(2027, 1, 3)."""
    spec = JobSpec(
        id="3", name="Job", section="x", heavy=True, job_class="c", at="02:00", days="sun", nth=1
    )
    assert runs_on(spec, date(2027, 1, 3)) is True


def test_nth_sunday_false():
    """days='sun', nth=1 gives False on date(2027, 1, 10)."""
    spec = JobSpec(
        id="4", name="Job", section="x", heavy=True, job_class="c", at="02:00", days="sun", nth=1
    )
    assert runs_on(spec, date(2027, 1, 10)) is False


def test_except_nth_sunday_false():
    """days='sun', except_nth=1 gives False on date(2027, 1, 3)."""
    spec = JobSpec(
        id="5",
        name="Job",
        section="x",
        heavy=True,
        job_class="c",
        at="02:00",
        days="sun",
        except_nth=1,
    )
    assert runs_on(spec, date(2027, 1, 3)) is False


def test_except_nth_sunday_true():
    """days='sun', except_nth=1 gives True on date(2027, 1, 10)."""
    spec = JobSpec(
        id="6",
        name="Job",
        section="x",
        heavy=True,
        job_class="c",
        at="02:00",
        days="sun",
        except_nth=1,
    )
    assert runs_on(spec, date(2027, 1, 10)) is True


def test_month_day_true():
    """month_day=31 gives True on date(2027, 1, 31)."""
    spec = JobSpec(
        id="7",
        name="Job",
        section="x",
        heavy=True,
        job_class="c",
        at="02:00",
        month_day=31,
    )
    assert runs_on(spec, date(2027, 1, 31)) is True


def test_month_day_false():
    """month_day=31 gives False on date(2027, 2, 28)."""
    spec = JobSpec(
        id="8",
        name="Job",
        section="x",
        heavy=True,
        job_class="c",
        at="02:00",
        month_day=31,
    )
    assert runs_on(spec, date(2027, 2, 28)) is False
