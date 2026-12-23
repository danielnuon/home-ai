"""CI's status check takes a STATUS.md change, a new factory note, or a stated reason."""

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_status_doc.sh"


def git(repo: Path, *args: str) -> str:
    """Run git in ``repo`` as a made-up author."""
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    done = subprocess.run(
        ["git", "-C", str(repo), *who, *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@pytest.mark.parametrize(
    ("files", "message", "code"),
    [
        (["README.md"], "x", 0),
        (["src/a.py"], "x", 1),
        (["src/a.py", "docs/STATUS.md"], "x", 0),
        (["src/a.py", "docs/changes/idea-1.md"], "x", 0),
        (["src/a.py", "docs/changes/old.md"], "x", 1),
        (["src/a.py", "docs/changes/a/b.md"], "x", 1),
        (["src/a.py"], "x\n\nStatus-Unchanged: a refactor", 0),
    ],
)
def test_status_check(tmp_path: Path, files: list[str], message: str, code: int) -> None:
    """A code change needs one of the three; editing an old note is not enough."""
    git(tmp_path, "init", "-q")
    old = tmp_path / "docs" / "changes" / "old.md"
    old.parent.mkdir(parents=True)
    old.write_text("old\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("new\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", message)
    done = subprocess.run(
        ["bash", str(SCRIPT), base, "HEAD"], cwd=tmp_path, capture_output=True, check=False
    )
    assert done.returncode == code
