"""Tests for patched_clone, verify and publish in task_queue."""

import importlib.util
import subprocess
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _make_fake_sh(fail_cmd: list[str] | None = None) -> Any:
    """Return a fake sh that records calls and optionally fails one command."""
    calls: list[list[str]] = []
    fail = fail_cmd

    def fake_sh(cmd: list[str], log: Path, timeout: int = 600, cwd: Path | None = None) -> int:
        """Fake sh that records calls and returns 1 for the chosen command."""
        calls.append(cmd)
        if fail is not None and cmd == fail:
            return 1
        return 0

    fake_sh.calls = calls  # type: ignore[attr-defined]
    return fake_sh


def _make_fake_sh_timeout() -> Any:
    """Return a fake sh that raises TimeoutExpired on the first call."""
    calls: list[list[str]] = []

    def fake_sh_timeout(
        cmd: list[str], log: Path, timeout: int = 600, cwd: Path | None = None
    ) -> int:
        """Fake sh that raises TimeoutExpired on the first call."""
        calls.append(cmd)
        raise subprocess.TimeoutExpired(cmd, timeout)

    fake_sh_timeout.calls = calls  # type: ignore[attr-defined]
    return fake_sh_timeout


def _setup_task(tmp_path: Path) -> tuple[Path, dict[str, Any]]:
    """Create a task folder with spec.md and patch.diff, return (task_dir, result)."""
    task_dir = tmp_path / "t1"
    task_dir.mkdir()
    spec_md = "---\nid: t1\ndata_class: public\nchecks:\n  - check_one\n---\n# A task\n\nBody.\n"
    (task_dir / "spec.md").write_text(spec_md)
    (task_dir / "patch.diff").write_text("diff --git a/f b/f\n")
    result: dict[str, Any] = {"task_dir": str(task_dir), "base": "abc", "model": "m"}
    return task_dir, result


# ── patched_clone tests ──────────────────────────────────────────────────────


def test_patched_clone_succeeds(tmp_path: Path) -> None:
    """patched_clone runs three commands in order and returns True."""
    fake = _make_fake_sh()
    orig_sh = tq.sh
    tq.sh = fake
    try:
        folder = tmp_path / "clone_test"
        folder.mkdir()
        (folder / "stale.txt").write_text("old")
        result = tq.patched_clone(folder, "abc", tmp_path / "patch.diff", tmp_path / "log")
        assert result is True
        assert len(fake.calls) == 3
        assert fake.calls[0] == [
            "git",
            "clone",
            "-q",
            "--no-hardlinks",
            "--no-checkout",
            str(tq.REPO),
            str(folder / "repo"),
        ]
        assert fake.calls[1] == [
            "git",
            "-C",
            str(folder / "repo"),
            "checkout",
            "-q",
            "--detach",
            "abc",
        ]
        assert fake.calls[2] == [
            "git",
            "-C",
            str(folder / "repo"),
            "apply",
            "--index",
            str(tmp_path / "patch.diff"),
        ]
        assert not (folder / "stale.txt").exists()
    finally:
        tq.sh = orig_sh


def test_patched_clone_clone_fails(tmp_path: Path) -> None:
    """When clone fails, patched_clone returns False and runs nothing after."""
    clone_cmd = [
        "git",
        "clone",
        "-q",
        "--no-hardlinks",
        "--no-checkout",
        str(tq.REPO),
        str(tmp_path / "clone_test" / "repo"),
    ]
    fake = _make_fake_sh(fail_cmd=clone_cmd)
    orig_sh = tq.sh
    tq.sh = fake
    try:
        folder = tmp_path / "clone_test"
        folder.mkdir()
        result = tq.patched_clone(folder, "abc", tmp_path / "patch.diff", tmp_path / "log")
        assert result is False
        assert len(fake.calls) == 1
    finally:
        tq.sh = orig_sh


def test_patched_clone_checkout_fails(tmp_path: Path) -> None:
    """When checkout fails, patched_clone returns False and runs nothing after."""
    repo = str(tmp_path / "clone_test" / "repo")
    checkout_cmd = [
        "git",
        "-C",
        repo,
        "checkout",
        "-q",
        "--detach",
        "abc",
    ]
    fake = _make_fake_sh(fail_cmd=checkout_cmd)
    orig_sh = tq.sh
    tq.sh = fake
    try:
        folder = tmp_path / "clone_test"
        folder.mkdir()
        result = tq.patched_clone(folder, "abc", tmp_path / "patch.diff", tmp_path / "log")
        assert result is False
        assert len(fake.calls) == 2
    finally:
        tq.sh = orig_sh


def test_patched_clone_apply_fails(tmp_path: Path) -> None:
    """When apply fails, patched_clone returns False."""
    repo = str(tmp_path / "clone_test" / "repo")
    apply_cmd = [
        "git",
        "-C",
        repo,
        "apply",
        "--index",
        str(tmp_path / "patch.diff"),
    ]
    fake = _make_fake_sh(fail_cmd=apply_cmd)
    orig_sh = tq.sh
    tq.sh = fake
    try:
        folder = tmp_path / "clone_test"
        folder.mkdir()
        result = tq.patched_clone(folder, "abc", tmp_path / "patch.diff", tmp_path / "log")
        assert result is False
        assert len(fake.calls) == 3
    finally:
        tq.sh = orig_sh


# ── publish tests ────────────────────────────────────────────────────────────


def test_publish_public_calls_sh(tmp_path: Path) -> None:
    """Publish with 'public' calls sh six times and returns (True, 'local/<id>')."""
    fake = _make_fake_sh()
    orig_sh = tq.sh
    tq.sh = fake
    try:
        _task_dir, result = _setup_task(tmp_path)
        task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1}
        ok, branch = tq.publish(task, result, tmp_path / "log")
        assert ok is True
        assert branch == "local/t1"
        assert len(fake.calls) == 6
        # First three are patched_clone for t1-publish/repo
        assert fake.calls[0][0:5] == [
            "git",
            "clone",
            "-q",
            "--no-hardlinks",
            "--no-checkout",
        ]
        assert fake.calls[0][5] == str(tq.REPO)
        assert fake.calls[0][6] == str(tmp_path / "t1-publish" / "repo")
    finally:
        tq.sh = orig_sh


def test_publish_apply_fails_returns_clean_clone(tmp_path: Path) -> None:
    """Publish returns (False, 'failed: clean clone') when apply fails, no commit."""
    repo = str(tmp_path / "t1-publish" / "repo")
    apply_cmd = [
        "git",
        "-C",
        repo,
        "apply",
        "--index",
        str(tmp_path / "t1" / "patch.diff"),
    ]
    fake = _make_fake_sh(fail_cmd=apply_cmd)
    orig_sh = tq.sh
    tq.sh = fake
    try:
        _task_dir, result = _setup_task(tmp_path)
        task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1}
        ok, msg = tq.publish(task, result, tmp_path / "log")
        assert ok is False
        assert msg == "failed: clean clone"
        # Only 3 calls (patched_clone), no commit
        assert len(fake.calls) == 3
    finally:
        tq.sh = orig_sh


def _publish_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_word: str = ""
) -> tuple[tuple[bool, str], list[list[str]]]:
    """Publish with a fake sh that makes the clone's folder and fails a command with a word."""
    calls: list[list[str]] = []

    def fake_sh(cmd: list[str], log: Path, timeout: int = 600, cwd: Path | None = None) -> int:
        calls.append(cmd)
        if cmd[1] == "clone":
            Path(cmd[-1]).mkdir(parents=True)
        return int(fail_word in cmd) if fail_word else 0

    monkeypatch.setattr(tq, "sh", fake_sh)
    _task_dir, result = _setup_task(tmp_path)
    task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1}
    return tq.publish(task, result, tmp_path / "log"), calls


def test_publish_never_touches_the_check_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Commit and first push run in the publish clone, the last push in the mini's own repo."""
    outcome, calls = _publish_with(tmp_path, monkeypatch)
    clone, repo = str(tmp_path / "t1-publish" / "repo"), str(tq.REPO)
    assert outcome == (True, "local/t1")
    assert [cmd[:3] for cmd in calls[3:]] == [["git", "-C", clone]] * 2 + [["git", "-C", repo]]
    assert "commit" in calls[3]
    assert calls[4][3:] == ["push", "-q", "-f", repo, "HEAD:refs/heads/local/t1"]
    assert calls[5][3:] == ["push", "-q", "-f", "origin", "local/t1:local/t1"]
    assert "t1-check" not in str(calls)
    assert not (tmp_path / "t1-publish").exists()


@pytest.mark.parametrize(("word", "ran"), [("commit", 4), ("push", 5), ("origin", 6)])
def test_publish_stops_and_cleans_up_when_a_step_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, word: str, ran: int
) -> None:
    """Nothing runs after the failed step, and the publish folder is gone."""
    (ok, note), calls = _publish_with(tmp_path, monkeypatch, word)
    assert not ok
    assert note.startswith("failed: ")
    assert len(calls) == ran
    assert not (tmp_path / "t1-publish").exists()


def test_publish_folder_cleaned_on_timeout(tmp_path: Path) -> None:
    """The t1-publish folder is gone when sh raises TimeoutExpired."""
    orig_sh = tq.sh

    def fake_sh_with_folder(
        cmd: list[str], log: Path, timeout: int = 600, cwd: Path | None = None
    ) -> int:
        """Fake sh that creates the folder then raises TimeoutExpired."""
        if not (tmp_path / "t1-publish").exists():
            (tmp_path / "t1-publish").mkdir()
            (tmp_path / "t1-publish" / "repo").mkdir()
        raise subprocess.TimeoutExpired(cmd, timeout)

    tq.sh = fake_sh_with_folder
    try:
        _task_dir, result = _setup_task(tmp_path)
        task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1}
        with pytest.raises(subprocess.TimeoutExpired):
            tq.publish(task, result, tmp_path / "log")
        assert not (tmp_path / "t1-publish").exists()
    finally:
        tq.sh = orig_sh


# ── verify tests ─────────────────────────────────────────────────────────────


def test_verify_apply_fails(tmp_path: Path) -> None:
    """Verify with a failing apply returns (False, 'patch does not apply')."""
    repo = str(tmp_path / "t1-check" / "repo")
    apply_cmd = [
        "git",
        "-C",
        repo,
        "apply",
        "--index",
        str(tmp_path / "t1" / "patch.diff"),
    ]
    fake = _make_fake_sh(fail_cmd=apply_cmd)
    orig_sh = tq.sh
    tq.sh = fake
    # Mock run module so the import in verify doesn't try to load the real one
    import sys

    orig_run = sys.modules.get("run")
    sys.modules["run"] = type("FakeRun", (), {"IMAGE": "fake"})()
    try:
        _task_dir, result = _setup_task(tmp_path)
        task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1}
        ok, msg = tq.verify(task, result, tmp_path / "log")
        assert ok is False
        assert msg == "patch does not apply to its base"
    finally:
        tq.sh = orig_sh
        if orig_run is None:
            del sys.modules["run"]
        else:
            sys.modules["run"] = orig_run


def test_verify_passes_with_fake_run_contained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify with passing apply and fake run_contained returns (True, '1 checks')."""
    monkeypatch.setattr(tq, "_run_gates", lambda *_: (True, ""))
    fake = _make_fake_sh()
    orig_sh = tq.sh
    tq.sh = fake
    try:
        _task_dir, result = _setup_task(tmp_path)
        task: dict[str, Any] = {"id": "t1", "data_class": "public", "attempts": 1, "class": "code"}

        # Create a fake run module
        class FakeRun:
            IMAGE = "fake-image"

            @staticmethod
            def run_args(check_dir: Path, cls: str) -> list[str]:
                return [
                    "docker",
                    "run",
                    "--rm",
                    "-w",
                    "/work",
                    "fake-image",
                    "sh",
                    "-c",
                    "check",
                ]

            @staticmethod
            def proxy_problems(cid: str) -> list[str]:
                return []

        import sys

        orig_run = sys.modules.get("run")
        sys.modules["run"] = FakeRun

        try:
            # Fake run_contained to always succeed
            orig_run_contained = tq.run_contained

            def fake_run_contained(
                run: Any, check_dir: Path, cls: str, check: str, log: Path
            ) -> tuple[bool, str]:
                return (True, "ok")

            tq.run_contained = fake_run_contained
            try:
                ok, msg = tq.verify(task, result, tmp_path / "log")
                assert ok is True
                assert msg == "1 checks passed"
            finally:
                tq.run_contained = orig_run_contained
        finally:
            if orig_run is None:
                del sys.modules["run"]
            else:
                sys.modules["run"] = orig_run
    finally:
        tq.sh = orig_sh
