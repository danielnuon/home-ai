"""Tests for _bounded_output limiting reads by bytes and time."""

from types import SimpleNamespace


def _make_reader():
    r = type(
        "R",
        (),
        {
            "_registered": False,
            "register": lambda s, fd, e: None,
            "select": lambda s, t: [True],
            "__enter__": lambda s: s,
            "__exit__": lambda s, *a: None,
        },
    )()
    return r


def _make_proc(read_chunks, fileno=3):
    class FS:
        def fileno(self):
            return fileno

    class FP:
        def __init__(self):
            self.stdout = FS()
            self._index = 0
            self._wait_timeout = None
            self.read_sizes = []

        def wait(self, timeout=None):
            self._wait_timeout = timeout
            return 0

    proc = FP()

    def fake_os_read(fd, nbytes):
        if fd == fileno:
            if proc._index < len(read_chunks):
                data = read_chunks[proc._index]
                proc._index += 1
                proc.read_sizes.append(nbytes)
                return data
            return b""
        return b""

    return proc, fake_os_read


def test_bounded_output_three_reads_limit_4(monkeypatch):
    """Three reads with limit 4 return b'abc' and correct read sizes."""
    import aiplatform.operations.mini_macos as mac

    read_chunks = [b"ab", b"c", b""]
    proc, fake_os_read = _make_proc(read_chunks)
    monkeypatch.setattr(mac, "os", SimpleNamespace(read=fake_os_read))
    monkeypatch.setattr(mac, "time", SimpleNamespace(monotonic=lambda: 1))
    monkeypatch.setattr(
        mac,
        "selectors",
        SimpleNamespace(DefaultSelector=_make_reader, EVENT_READ=1),
    )
    result = mac._bounded_output(proc, limit=4, deadline=1.25)
    assert result == b"abc"
    assert proc._index == 3
    assert proc.read_sizes == [5, 3, 2]


def test_bounded_output_limit_large_immediate_eof(monkeypatch):
    """Limit 100000 with immediate EOF: first read size is 65536."""
    import aiplatform.operations.mini_macos as mac

    first_chunk = b"x" * 65536
    proc, fake_os_read = _make_proc([first_chunk, b""])
    monkeypatch.setattr(mac, "os", SimpleNamespace(read=fake_os_read))
    monkeypatch.setattr(mac, "time", SimpleNamespace(monotonic=lambda: 1))
    monkeypatch.setattr(
        mac,
        "selectors",
        SimpleNamespace(DefaultSelector=_make_reader, EVENT_READ=1),
    )
    result = mac._bounded_output(proc, limit=100000, deadline=1.25)
    assert len(result) == 65536
    assert proc._index == 2
    assert proc.read_sizes[0] == 65536


def test_bounded_output_elapsed_deadline_skips_select_and_read(monkeypatch):
    """When deadline is elapsed, both select and read are skipped."""
    import aiplatform.operations.mini_macos as mac

    proc, fake_os_read = _make_proc([b"should_not_be_read"])
    monkeypatch.setattr(mac, "os", SimpleNamespace(read=fake_os_read))
    monkeypatch.setattr(mac, "time", SimpleNamespace(monotonic=lambda: 2.0))
    monkeypatch.setattr(
        mac,
        "selectors",
        SimpleNamespace(DefaultSelector=_make_reader, EVENT_READ=1),
    )
    result = mac._bounded_output(proc, limit=100, deadline=1.25)
    assert result == b""
    assert proc._index == 0


def test_bounded_output_wait_timeout(monkeypatch):
    """With limit 4, wait is called with timeout 0.25."""
    import aiplatform.operations.mini_macos as mac

    read_chunks = [b"ab", b"c", b""]
    proc, fake_os_read = _make_proc(read_chunks)
    monkeypatch.setattr(mac, "os", SimpleNamespace(read=fake_os_read))
    monkeypatch.setattr(mac, "time", SimpleNamespace(monotonic=lambda: 1))
    monkeypatch.setattr(
        mac,
        "selectors",
        SimpleNamespace(DefaultSelector=_make_reader, EVENT_READ=1),
    )
    result = mac._bounded_output(proc, limit=4, deadline=1.25)
    assert result == b"abc"
    assert proc._wait_timeout == 0.25
