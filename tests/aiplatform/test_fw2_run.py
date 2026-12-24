"""Tests for the factory_pass.run function and _main entry point."""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


def _load(name: str) -> ModuleType:
    """Load ``scripts/local-coder/<name>.py`` by path (the folder is not a package)."""
    spec = importlib.util.spec_from_file_location(f"factory_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def factory_pass() -> ModuleType:
    """Load the factory_pass module."""
    return _load("factory_pass")


@pytest.fixture()
def run_func(factory_pass) -> callable:
    """Return the run function from the loaded module."""
    return factory_pass.run


class TestNoSwitch:
    """No switch file: factory is off."""

    def test_no_switch_returns_off(self, run_func, tmp_path: Path) -> None:
        """No regular file queue/SWITCH returns ['factory: off'] and calls nothing."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        git = MagicMock()
        main_green = MagicMock()
        integrate = MagicMock()
        validate = MagicMock()

        result = run_func(queue, checkout, "", git, main_green, integrate, validate)

        assert result == ["factory: off"]
        git.assert_not_called()
        main_green.assert_not_called()
        integrate.assert_not_called()
        validate.assert_not_called()

    def test_symlink_switch_counts_as_off(self, run_func, tmp_path: Path) -> None:
        """A symbolic link named factory.enabled counts as off."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        # Create a symlink instead of a regular file
        target = tmp_path / "target"
        target.touch()
        (queue / "factory.enabled").symlink_to(target)

        git = MagicMock()
        main_green = MagicMock()
        integrate = MagicMock()
        validate = MagicMock()

        result = run_func(queue, checkout, "", git, main_green, integrate, validate)

        assert result == ["factory: off"]
        main_green.assert_not_called()
        integrate.assert_not_called()
        validate.assert_not_called()

    def test_folder_switch_counts_as_off(self, run_func, tmp_path: Path) -> None:
        """A folder named factory.enabled counts as off."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").mkdir()

        git = MagicMock()
        main_green = MagicMock()
        integrate = MagicMock()
        validate = MagicMock()

        result = run_func(queue, checkout, "", git, main_green, integrate, validate)

        assert result == ["factory: off"]
        main_green.assert_not_called()
        integrate.assert_not_called()
        validate.assert_not_called()


class TestOnAndGreen:
    """Switch on and main is green: integrate is called."""

    def test_integrate_called_with_correct_args(self, run_func, tmp_path: Path) -> None:
        """On and green: integrate gets exactly the documented arguments."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        # Create the switch file as a regular file
        (queue / "factory.enabled").touch()

        git = MagicMock()
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "a" * 40, git, main_green, integrate, validate)

        assert "integrate: ok" in result
        expected_args = [
            "--repo",
            "danielnuon/home-ai",
            "--status",
            str(queue / "status.json"),
            "--ledger",
            str(queue / "ledger.json"),
            "--patterns",
            str(checkout / "config/factory/protected_paths.txt"),
        ]
        integrate.assert_called_once_with(expected_args)
        # --allow-r1 must never be passed
        for call_args in integrate.call_args_list:
            assert "--allow-r1" not in call_args[0][0]

    def test_integrate_not_called_when_not_green(self, run_func, tmp_path: Path) -> None:
        """Not green: integrate is not called."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        git = MagicMock()
        main_green = MagicMock(return_value=False)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "abc123", git, main_green, integrate, validate)

        assert "integrate: skipped, main is not green" in result
        integrate.assert_not_called()


class TestNotGreenAndRaising:
    """Not green or main_green raising: integrate isn't called, validation still runs."""

    def test_main_green_raises(self, run_func, tmp_path: Path) -> None:
        """main_green raising: integrate isn't called, validation still runs when due."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        git = MagicMock()
        main_green = MagicMock(side_effect=RuntimeError("ci down"))
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "abc123", git, main_green, integrate, validate)

        assert "integrate: skipped, main is not green" in result
        integrate.assert_not_called()
        # validate should still be called (due_validation returns None for non-40-char hex)
        # installed is "abc123" which is not 40 hex chars, so not due
        validate.assert_not_called()

    def test_not_green_validation_runs_when_due(self, run_func, tmp_path: Path) -> None:
        """Not green: validation still runs when due."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        # Create a 40-char hex installed commit
        installed_sha = "a" * 40
        # Create validation.json with a different installed to make it due
        import json

        with open(queue / "validation.json", "w") as f:
            json.dump({"installed": "b" * 40}, f)

        git = MagicMock()
        git.return_value = "c" * 40  # rev-parse returns this
        main_green = MagicMock(return_value=False)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, installed_sha, git, main_green, integrate, validate)

        assert "integrate: skipped, main is not green" in result
        integrate.assert_not_called()
        # validate should be called because it's due
        validate.assert_called_once()
        call_args = validate.call_args[0][0]
        assert "--queue" in call_args
        assert "--main-sha" in call_args


class TestIntegrateFailed:
    """integrate returning 1 or raising gives 'integrate: failed'."""

    def test_integrate_returns_nonzero(self, run_func, tmp_path: Path) -> None:
        """Integrate returning 1 gives 'integrate: failed'."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        git = MagicMock()
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=1)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "a" * 40, git, main_green, integrate, validate)

        assert "integrate: failed" in result
        # validation still runs
        validate.assert_called_once()

    def test_integrate_raises(self, run_func, tmp_path: Path) -> None:
        """Integrate raising gives 'integrate: failed'; exception text not in any line."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        git = MagicMock()
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(side_effect=RuntimeError("secret token leaked"))
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "a" * 40, git, main_green, integrate, validate)

        assert "integrate: failed" in result
        # The exception text must not appear in any line
        for line in result:
            assert "secret token leaked" not in line
        # validation still runs
        validate.assert_called_once()


class TestValidateFailed:
    """validate gets --queue and --main-sha; failures give 'validate: failed'."""

    def test_validate_called_with_args(self, run_func, tmp_path: Path) -> None:
        """Validate gets --queue and --main-sha."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        installed_sha = "a" * 40
        import json

        with open(queue / "validation.json", "w") as f:
            json.dump({"installed": "b" * 40}, f)

        git = MagicMock()
        git.return_value = "c" * 40
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        run_func(queue, checkout, installed_sha, git, main_green, integrate, validate)

        validate.assert_called_once()
        call_args = validate.call_args[0][0]
        assert "--queue" in call_args
        assert str(queue) in call_args
        assert "--main-sha" in call_args

    def test_validate_returns_nonzero(self, run_func, tmp_path: Path) -> None:
        """Validate returning non-zero gives 'validate: failed'."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        installed_sha = "a" * 40
        import json

        with open(queue / "validation.json", "w") as f:
            json.dump({"installed": "b" * 40}, f)

        git = MagicMock()
        git.return_value = "c" * 40
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=1)

        result = run_func(queue, checkout, installed_sha, git, main_green, integrate, validate)

        assert "validate: failed" in result

    def test_validate_raises(self, run_func, tmp_path: Path) -> None:
        """Validate raising gives 'validate: failed'; exception text not in any line."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        installed_sha = "a" * 40
        import json

        with open(queue / "validation.json", "w") as f:
            json.dump({"installed": "b" * 40}, f)

        git = MagicMock()
        git.return_value = "c" * 40
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(side_effect=RuntimeError("db connection lost"))

        result = run_func(queue, checkout, installed_sha, git, main_green, integrate, validate)

        assert "validate: failed" in result
        for line in result:
            assert "db connection lost" not in line

    def test_not_due_no_validate_line(self, run_func, tmp_path: Path) -> None:
        """Not due adds no line."""
        queue = tmp_path / "queue"
        queue.mkdir()
        checkout = tmp_path / "checkout"
        checkout.mkdir()

        (queue / "factory.enabled").touch()

        # installed is not a 40-char hex, so not due
        git = MagicMock()
        main_green = MagicMock(return_value=True)
        integrate = MagicMock(return_value=0)
        validate = MagicMock(return_value=0)

        result = run_func(queue, checkout, "not-a-commit", git, main_green, integrate, validate)

        assert "validate: ok" not in result
        assert "validate: failed" not in result
        validate.assert_not_called()


class TestMainAsProgram:
    """Running the file as a program on an empty queue folder."""

    def test_empty_queue_folder_prints_off_exits_zero(self, tmp_path: Path) -> None:
        """Running the file as a program on an empty queue folder.

        Prints "factory: off" and exits 0.
        """
        queue = tmp_path / "queue"
        queue.mkdir()

        result = subprocess.run(
            [sys.executable, str(LOCAL_CODER / "factory_pass.py"), str(queue)],
            capture_output=True,
            text=True,
            timeout=30,
        )

        assert result.returncode == 0
        assert "factory: off" in result.stdout
