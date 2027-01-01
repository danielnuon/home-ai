"""Test failure paths for mini_macos._cpu_ticks using fake ctypes."""

from collections.abc import Callable
from types import SimpleNamespace
from unittest.mock import Mock

from _pytest.monkeypatch import MonkeyPatch


def _make_fake(
    host_stats_side_effect: Callable[..., int],
) -> tuple[Mock, SimpleNamespace]:
    """Create a fake ctypes module and return the mock lib and fake."""

    class Word:
        """Mimic c_uint32 for synthetic tick counters."""

        def __mul__(self, n: int) -> Callable[[], list[int]]:
            return lambda: [0] * n

        def __call__(self, n: int) -> SimpleNamespace:
            return SimpleNamespace(value=n)

        def in_dll(self, lib: Mock, name: str) -> SimpleNamespace:
            assert name == "mach_task_self_"
            return SimpleNamespace(value=31)

    word = Word()
    lib = Mock()
    lib.mach_host_self.return_value = 9
    lib.host_statistics.side_effect = host_stats_side_effect
    fake = SimpleNamespace(
        c_int=int,
        POINTER=lambda x: x,
        byref=lambda x: x,
        CDLL=Mock(return_value=lib),
        ArgumentError=ValueError,
        c_uint32=word,
    )
    return lib, fake


def test_host_statistics_returns_error(monkeypatch: MonkeyPatch) -> None:
    """host_statistics writes ticks but returns non-zero error code."""

    def side_effect(host: int, flavor: int, ticks: list[int], count: SimpleNamespace) -> int:
        assert (host, flavor, len(ticks), count.value) == (9, 3, 4, 4)
        ticks[:] = [100, 200, 300, 400]
        return -1

    lib, fake = _make_fake(side_effect)
    import aiplatform.operations.mini_macos as mac

    monkeypatch.setattr(mac, "ctypes", fake)
    assert mac._cpu_ticks() is None
    fake.CDLL.assert_called_once_with("/usr/lib/libSystem.B.dylib")
    lib.mach_port_deallocate.assert_called_once_with(31, 9)


def test_host_statistics_wrong_count(monkeypatch: MonkeyPatch) -> None:
    """host_statistics returns zero but count.value is 3 not 4."""

    def side_effect(host: int, flavor: int, ticks: list[int], count: SimpleNamespace) -> int:
        assert (host, flavor, len(ticks), count.value) == (9, 3, 4, 4)
        ticks[:] = [100, 200, 300, 400]
        count.value = 3
        return 0

    lib, fake = _make_fake(side_effect)
    import aiplatform.operations.mini_macos as mac

    monkeypatch.setattr(mac, "ctypes", fake)
    assert mac._cpu_ticks() is None
    fake.CDLL.assert_called_once_with("/usr/lib/libSystem.B.dylib")
    lib.mach_port_deallocate.assert_called_once_with(31, 9)
