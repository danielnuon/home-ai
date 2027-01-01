"""Tests for mini_macos module: fixed sensor commands with bounded output."""

import subprocess
from unittest.mock import MagicMock

# The mini_macos module does not exist yet; tests will fail until the
# reviewer-assembled implementation is added.


class TestMiniMacosUnapprovedCommands:
    """Unapproved command tuples must return b"" without spawning a child."""

    def test_empty_tuple_returns_empty_bytes(self, monkeypatch) -> None:
        """Empty command tuple returns b"" without invoking Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        result = mac._output(())
        assert result == b""
        mock_popen.assert_not_called()

    def test_altered_option_returns_empty_bytes(self, monkeypatch) -> None:
        """A command tuple with an altered option returns b"" without invoking Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        result = mac._output(("/usr/sbin/sysctl", "-n", "altered_option"))
        assert result == b""
        mock_popen.assert_not_called()

    def test_relative_binary_returns_empty_bytes(self, monkeypatch) -> None:
        """A relative binary path returns b"" without invoking Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        result = mac._output(("sysctl", "-n", "kern.memorystatus_vm_pressure_level"))
        assert result == b""
        mock_popen.assert_not_called()

    def test_extra_argument_appended_returns_empty_bytes(self, monkeypatch) -> None:
        """Appending an extra argument to an allowed command returns b""."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        result = mac._output((*mac._GPU, "extra_arg"))
        assert result == b""
        mock_popen.assert_not_called()


class TestMiniMacosApprovedCommands:
    """Approved command tuples must invoke Popen with exact parameters."""

    def test_gpu_command_argv(self, monkeypatch) -> None:
        """_GPU command is passed as exact argv to Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        mock_popen.return_value.poll.return_value = 0
        mock_popen.return_value.__enter__.return_value = mock_popen.return_value
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", lambda proc, limit, deadline: b"gpu_output")

        mac._output(mac._GPU)

        mock_popen.assert_called_once_with(
            mac._GPU,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            cwd="/",
            env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin:/bin:/sbin"},
        )

    def test_vm_command_argv(self, monkeypatch) -> None:
        """_VM command is passed as exact argv to Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        mock_popen.return_value.poll.return_value = 0
        mock_popen.return_value.__enter__.return_value = mock_popen.return_value
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", lambda proc, limit, deadline: b"vm_output")

        mac._output(mac._VM)

        mock_popen.assert_called_once_with(
            mac._VM,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            cwd="/",
            env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin:/bin:/sbin"},
        )

    def test_swap_command_argv(self, monkeypatch) -> None:
        """_SWAP command is passed as exact argv to Popen."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        mock_popen.return_value.poll.return_value = 0
        mock_popen.return_value.__enter__.return_value = mock_popen.return_value
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", lambda proc, limit, deadline: b"swap_output")

        mac._output(mac._SWAP)

        mock_popen.assert_called_once_with(
            mac._SWAP,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            cwd="/",
            env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin:/bin:/sbin"},
        )

    def test_no_shell_used(self, monkeypatch) -> None:
        """Approved commands must not use shell=True."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock()
        mock_popen.return_value.poll.return_value = 0
        mock_popen.return_value.__enter__.return_value = mock_popen.return_value
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", lambda proc, limit, deadline: b"output")

        mac._output(mac._GPU)

        call_kwargs = mock_popen.call_args[1]
        assert call_kwargs.get("shell") is False or "shell" not in call_kwargs


class TestMiniMacosBoundedOutput:
    """_bounded_output records limits and returns bounded bytes."""

    def test_gpu_limit_is_2097152(self) -> None:
        """GPU bounded output limit is 2097152 bytes."""
        import aiplatform.operations.mini_macos as mac

        assert mac.REGISTRY_LIMIT == 2097152

    def test_text_limit_is_16384(self) -> None:
        """Text bounded output limit is 16384 bytes."""
        import aiplatform.operations.mini_macos as mac

        assert mac.TEXT_LIMIT == 16384


class TestMiniMacosKillOnTimeout:
    """A still-running child must be killed on timeout or oversized result."""

    def test_kill_on_timeout(self, monkeypatch) -> None:
        """Still-running proc.poll() returns None; timeout kills the process."""
        import aiplatform.operations.mini_macos as mac

        mock_proc = MagicMock()
        mock_proc.__enter__.return_value = mock_proc
        mock_proc.poll.return_value = None  # still running
        mock_popen = MagicMock(return_value=mock_proc)

        def raise_timeout(proc, limit, deadline):
            raise TimeoutError("timed out")

        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", raise_timeout)

        result = mac._output(mac._GPU)
        assert result == b""
        mock_proc.kill.assert_called_once()

    def test_kill_on_oversized_result(self, monkeypatch) -> None:
        """Oversized result b"" kills the process."""
        import aiplatform.operations.mini_macos as mac

        mock_proc = MagicMock()
        mock_proc.__enter__.return_value = mock_proc
        mock_proc.poll.return_value = None  # still running
        mock_popen = MagicMock(return_value=mock_proc)

        def return_empty(proc, limit, deadline):
            return b""

        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", return_empty)

        result = mac._output(mac._GPU)
        assert result == b""
        mock_proc.kill.assert_called_once()


class TestMiniMacosNoKillOnComplete:
    """A completed child (poll returns 0) must not be killed."""

    def test_no_kill_on_completed_proc(self, monkeypatch) -> None:
        """Completed proc.poll() returns 0; no kill is called."""
        import aiplatform.operations.mini_macos as mac

        mock_proc = MagicMock()
        mock_proc.__enter__.return_value = mock_proc
        mock_proc.poll.return_value = 0  # completed
        mock_popen = MagicMock(return_value=mock_proc)
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)
        monkeypatch.setattr(mac, "_bounded_output", lambda proc, limit, deadline: b"output")

        result = mac._output(mac._GPU)
        assert result == b"output"
        mock_proc.kill.assert_not_called()


class TestMiniMacosOSErrorFromPopen:
    """OSError from subprocess.Popen must return b""."""

    def test_oserror_returns_empty_bytes(self, monkeypatch) -> None:
        """OSError from Popen returns b"" without kill."""
        import aiplatform.operations.mini_macos as mac

        mock_popen = MagicMock(side_effect=OSError("no such file"))
        monkeypatch.setattr(mac.subprocess, "Popen", mock_popen)

        result = mac._output(mac._GPU)
        assert result == b""


class TestMiniMacosConstants:
    """Verify the allowed command constants exist."""

    def test_gpu_constant_exists(self) -> None:
        """_GPU is a tuple of strings."""
        import aiplatform.operations.mini_macos as mac

        assert isinstance(mac._GPU, tuple)
        assert all(isinstance(s, str) for s in mac._GPU)

    def test_vm_constant_exists(self) -> None:
        """_VM is a tuple of strings."""
        import aiplatform.operations.mini_macos as mac

        assert isinstance(mac._VM, tuple)
        assert all(isinstance(s, str) for s in mac._VM)

    def test_swap_constant_exists(self) -> None:
        """_SWAP is a tuple of strings."""
        import aiplatform.operations.mini_macos as mac

        assert isinstance(mac._SWAP, tuple)
        assert all(isinstance(s, str) for s in mac._SWAP)
