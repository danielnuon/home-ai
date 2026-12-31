"""Tests for tools_running retry logic: ask up to three times."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from aiplatform.vault import migration_run


class TestToolsRunningRetry:
    """Tests for the tools_running retry behaviour."""

    def test_three_false_returns_false(self) -> None:
        """False, False, False: the answer is False, after three calls and the sleeps [0.5, 0.5]."""
        path = Path("/some/path.sock")
        sleep_calls: list[float] = []
        mock_sleep = MagicMock(side_effect=lambda x: sleep_calls.append(x))
        with (
            patch.object(
                migration_run, "_tools_answer", side_effect=[False, False, False]
            ) as mock_answer,
            patch.object(migration_run.time, "sleep", mock_sleep),
        ):
            result = migration_run.tools_running(path)
        assert result is False
        assert mock_answer.call_count == 3
        assert mock_sleep.call_count == 2
        assert sleep_calls == [0.5, 0.5]

    def test_false_true_returns_true(self) -> None:
        """False, True: True after two calls."""
        path = Path("/some/path.sock")
        sleep_calls: list[float] = []
        mock_sleep = MagicMock(side_effect=lambda x: sleep_calls.append(x))
        with (
            patch.object(migration_run, "_tools_answer", side_effect=[False, True]) as mock_answer,
            patch.object(migration_run.time, "sleep", mock_sleep),
        ):
            result = migration_run.tools_running(path)
        assert result is True
        assert mock_answer.call_count == 2
        assert mock_sleep.call_count == 1

    def test_true_returns_true(self) -> None:
        """True: True after one call and no sleep."""
        path = Path("/some/path.sock")
        sleep_calls: list[float] = []
        mock_sleep = MagicMock(side_effect=lambda x: sleep_calls.append(x))
        with (
            patch.object(migration_run, "_tools_answer", side_effect=[True]) as mock_answer,
            patch.object(migration_run.time, "sleep", mock_sleep),
        ):
            result = migration_run.tools_running(path)
        assert result is True
        assert mock_answer.call_count == 1
        assert mock_sleep.call_count == 0

    def test_path_reaches_every_call(self) -> None:
        """The path given reaches every call."""
        path = Path("/some/path.sock")
        sleep_calls: list[float] = []
        mock_sleep = MagicMock(side_effect=lambda x: sleep_calls.append(x))
        with (
            patch.object(
                migration_run, "_tools_answer", side_effect=[False, False, False]
            ) as mock_answer,
            patch.object(migration_run.time, "sleep", mock_sleep),
        ):
            migration_run.tools_running(path)
        for call in mock_answer.call_args_list:
            assert call.args[0] is path
