"""Verify the exact hardware utility arguments and output limits (hw10at)."""

from types import SimpleNamespace


def test_gpu_vm_swap_exact_args() -> None:
    """_GPU, _VM and _SWAP hold the exact expected command tuples."""
    import aiplatform.operations.mini_macos as mac

    assert mac._GPU == (
        "/usr/sbin/ioreg",
        "-r",
        "-c",
        "AGXAccelerator",
        "-d",
        "1",
        "-a",
    )
    assert mac._VM == ("/usr/bin/vm_stat",)
    assert mac._SWAP == ("/usr/sbin/sysctl", "-n", "vm.swapusage")


def test_output_calls_collect_with_entered_object_and_limit(
    monkeypatch,
) -> None:
    """_output uses subprocess.Popen as context manager and passes the result to _collect."""
    import aiplatform.operations.mini_macos as mac

    class FakeContext:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    fake_ctx = FakeContext()

    class FakeSubprocess:
        Popen = staticmethod(lambda *a, **kw: fake_ctx)
        DEVNULL = -3
        PIPE = -1
        SubprocessError = RuntimeError

    monkeypatch.setattr(mac, "subprocess", FakeSubprocess())

    collected: list = []

    def stub_collect(proc, limit):
        collected.append((proc, limit))
        return b"safe"

    monkeypatch.setattr(mac, "_collect", stub_collect)

    mac._output(mac._GPU)
    assert len(collected) == 1
    assert collected[0][0] is fake_ctx
    assert collected[0][1] == 2097152

    collected.clear()
    mac._output(mac._VM)
    assert collected[0][1] == 16384

    collected.clear()
    mac._output(mac._SWAP)
    assert collected[0][1] == 16384


def test_collect_records_limit_and_deadline(
    monkeypatch,
) -> None:
    """mac._collect calls _bounded_output with limit and deadline = monotonic() + 1.0."""
    import aiplatform.operations.mini_macos as mac

    class FakeProc:
        def poll(self):
            return 0

    proc = FakeProc()
    monkeypatch.setattr(mac, "time", SimpleNamespace(monotonic=lambda: 10))

    recorded: list = []

    def fake_bounded_output(process, limit, deadline):
        assert process is proc
        recorded.append((limit, deadline))
        return b"abc"

    monkeypatch.setattr(mac, "_bounded_output", fake_bounded_output)

    mac._collect(proc, 42)

    assert len(recorded) == 1
    assert recorded[0][0] == 42
    assert recorded[0][1] == 11.0
    assert proc.poll() == 0
