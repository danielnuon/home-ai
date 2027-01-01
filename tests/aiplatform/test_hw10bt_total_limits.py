"""Tests for RAM page multiplication and storage boundaries without host probes."""

from types import SimpleNamespace

import pytest


@pytest.fixture
def fake_sysconf(monkeypatch):
    """Replace mac.os.sysconf with a dict-backed fake."""
    _vals = {}
    monkeypatch.setattr("aiplatform.operations.mini_macos.os.sysconf", lambda k: _vals[k])
    return _vals


@pytest.fixture
def fake_disk_usage(monkeypatch):
    """Replace mac.shutil.disk_usage with a path-keyed fake."""
    _vals = {}
    monkeypatch.setattr("aiplatform.operations.mini_macos.shutil.disk_usage", lambda p: _vals[p])
    return _vals


@pytest.mark.parametrize("pages,size,expected", [(7, 4096, 28672), (1, 1, 1)])
def test_physical_memory_ok(fake_sysconf, pages, size, expected):
    """Valid (pages, size) yields correct multiplication."""
    fake_sysconf["SC_PHYS_PAGES"] = pages
    fake_sysconf["SC_PAGE_SIZE"] = size
    import aiplatform.operations.mini_macos as mac

    assert mac._physical_memory() == expected


def test_physical_memory_invalid(fake_sysconf):
    """Zero or negative in either field yields None."""
    for pages, size in [(0, 4096), (7, 0), (-1, 4096), (7, -1)]:
        fake_sysconf["SC_PHYS_PAGES"] = pages
        fake_sysconf["SC_PAGE_SIZE"] = size
        import aiplatform.operations.mini_macos as mac

        assert mac._physical_memory() is None


def test_physical_memory_overflow(fake_sysconf):
    """(2**52,2) yields None."""
    fake_sysconf["SC_PHYS_PAGES"] = 2**52
    fake_sysconf["SC_PAGE_SIZE"] = 2
    import aiplatform.operations.mini_macos as mac

    assert mac._physical_memory() is None


def test_physical_memory_oserror(fake_sysconf, monkeypatch):
    """OSError from sysconf leaves reading absent."""
    monkeypatch.setattr(
        "aiplatform.operations.mini_macos.os.sysconf",
        lambda k: (_ for _ in ()).throw(OSError),
    )
    import aiplatform.operations.mini_macos as mac

    assert mac._physical_memory() is None


@pytest.mark.parametrize(
    "free,total,expected",
    [
        (0, 1, (0, 1)),
        (1, 1, (1, 1)),
        (2, 9, (2, 9)),
        (0, 2**53 - 1, (0, 2**53 - 1)),
    ],
)
def test_storage_ok(fake_disk_usage, free, total, expected):
    """Basic storage values return (free, total)."""
    fake_disk_usage["/"] = SimpleNamespace(free=free, total=total)
    import aiplatform.operations.mini_macos as mac

    assert mac._storage() == expected


@pytest.mark.parametrize("free,total", [(-1, 8), (9, 8), (0, 0), (0, 2**53)])
def test_storage_invalid(fake_disk_usage, free, total):
    """Bad values yield (None, None)."""
    fake_disk_usage["/"] = SimpleNamespace(free=free, total=total)
    import aiplatform.operations.mini_macos as mac

    assert mac._storage() == (None, None)


def test_storage_oserror(fake_disk_usage, monkeypatch):
    """OSError from disk_usage leaves reading absent."""
    monkeypatch.setattr(
        "aiplatform.operations.mini_macos.shutil.disk_usage",
        lambda p: (_ for _ in ()).throw(OSError),
    )
    import aiplatform.operations.mini_macos as mac

    assert mac._storage() == (None, None)
