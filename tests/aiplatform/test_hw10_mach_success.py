"""Test reading four synthetic tick counters and freeing the simulated port."""

from types import SimpleNamespace
from unittest.mock import Mock


def test_cpu_ticks_and_port_deallocate(monkeypatch):
    """Read four synthetic tick counters and free the simulated port."""

    class Word:
        """Tiny class that mimics c_uint32 for synthetic tick counters."""

        def __mul__(self, n):
            """Return a lambda that produces a zero list of length n."""
            return lambda: [0] * n

        def __call__(self, n):
            """Return a SimpleNamespace with value set to n."""
            return SimpleNamespace(value=n)

        def in_dll(self, lib, name):
            """Assert name and return SimpleNamespace with value 31."""
            assert name == "mach_task_self_"
            return SimpleNamespace(value=31)

    word = Word()
    lib = Mock()
    lib.mach_host_self.return_value = 9

    def side_effect(host, flavor, ticks, count):
        assert (host, flavor, len(ticks), count.value) == (9, 3, 4, 4)
        ticks[:] = [11, 12, 13, 14]
        return 0

    lib.host_statistics.side_effect = side_effect
    fake = SimpleNamespace(
        c_int=int,
        POINTER=lambda x: x,
        byref=lambda x: x,
        CDLL=Mock(return_value=lib),
        ArgumentError=ValueError,
        c_uint32=word,
    )
    import aiplatform.operations.mini_macos as mac

    monkeypatch.setattr(mac, "ctypes", fake)
    result = mac._cpu_ticks()
    assert result == (11, 12, 13, 14)
    lib.mach_port_deallocate.assert_called_once_with(31, 9)
