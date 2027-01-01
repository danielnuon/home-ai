"""Tests for heavy_clash from aiplatform.operations.schedule."""

from aiplatform.operations.schedule import JobSpec, heavy_clash


def test_heavy_job_and_other_heavy_job_same_time():
    """A heavy job and another heavy job with id 'b' at the same time give that other job."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    other = JobSpec(id="b", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    result = heavy_clash(job, [other])
    assert result.id == "b"


def test_job_compared_with_itself_gives_none():
    """The job compared only with itself gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    result = heavy_clash(job, [job])
    assert result is None


def test_empty_list_gives_none():
    """An empty list gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    result = heavy_clash(job, [])
    assert result is None


def test_heavy_false_gives_none():
    """A job with heavy=False gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=False, job_class="c", at="02:00")
    other = JobSpec(id="b", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    result = heavy_clash(job, [other])
    assert result is None


def test_at_none_gives_none():
    """A job with at=None gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at=None)
    other = JobSpec(id="b", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    result = heavy_clash(job, [other])
    assert result is None


def test_other_heavy_false_gives_none():
    """Another job with heavy=False gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    other = JobSpec(id="b", name="Job", section="x", heavy=False, job_class="c", at="02:00")
    result = heavy_clash(job, [other])
    assert result is None


def test_different_at_time_gives_none():
    """Another job with at '02:01' gives None."""
    job = JobSpec(id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00")
    other = JobSpec(id="b", name="Job", section="x", heavy=True, job_class="c", at="02:01")
    result = heavy_clash(job, [other])
    assert result is None


def test_days_sun_against_mon_fri_gives_none():
    """days='sun' against days='mon-fri' at the same time gives None."""
    job = JobSpec(
        id="a", name="Job", section="x", heavy=True, job_class="c", at="02:00", days="sun"
    )
    other = JobSpec(
        id="b", name="Job", section="x", heavy=True, job_class="c", at="02:00", days="mon-fri"
    )
    result = heavy_clash(job, [other])
    assert result is None
