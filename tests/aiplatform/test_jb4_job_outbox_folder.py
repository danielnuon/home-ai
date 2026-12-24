"""Tests for the job outbox folder addition in install.sh (task jb4)."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INSTALL_SCRIPT = REPO_ROOT / "scripts" / "install" / "install.sh"
LOCAL_CODER_JOB_REQUESTS = REPO_ROOT / "scripts" / "local-coder" / "job_requests.py"
BACKENDS_JOB_OUTBOX = REPO_ROOT / "src" / "control_center" / "backends" / "job_outbox.py"


def _read_script() -> str:
    return INSTALL_SCRIPT.read_text()


def _read_job_outbox(path: Path) -> str:
    return path.read_text()


def test_job_outbox_ensure_dir_line_exists():
    """Exactly one uncommented line makes /var/aiplatform/job-requests.

    With owner $OWNER, group aiportal, mode 770.
    """
    text = _read_script()
    pattern = re.compile(
        r'^\s*ensure_dir\s+/var/aiplatform/job-requests\s+"\$OWNER"\s+aiportal\s+770\s*$',
        re.MULTILINE,
    )
    matches = pattern.findall(text)
    assert len(matches) == 1, f"Expected exactly 1 matching line, found {len(matches)}"


def test_job_outbox_after_requests_and_same_function():
    """The job outbox line comes after the requests line and inside the same shell function."""
    text = _read_script()
    lines = text.splitlines()

    requests_idx = None
    job_outbox_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if "ensure_dir /var/aiplatform/requests" in stripped:
            requests_idx = i
        if "ensure_dir /var/aiplatform/job-requests" in stripped and not stripped.startswith("#"):
            job_outbox_idx = i

    assert requests_idx is not None, "requests line not found"
    assert job_outbox_idx is not None, "job-requests line not found"
    assert job_outbox_idx > requests_idx, "job-requests must come after requests"

    # Check no closing-brace-only line between them (same function)
    for j in range(requests_idx + 1, job_outbox_idx):
        assert lines[j].strip() != "}", f"Closing brace at line {j} breaks the function scope"


def test_job_outbox_constant_in_local_coder():
    """JOB_OUTBOX in scripts/local-coder/job_requests.py names /var/aiplatform/job-requests."""
    text = _read_job_outbox(LOCAL_CODER_JOB_REQUESTS)
    match = re.search(
        r'^JOB_OUTBOX\s*=\s*["\'](/var/aiplatform/job-requests)["\']', text, re.MULTILINE
    )
    assert match is not None, "JOB_OUTBOX constant not found in local-coder/job_requests.py"


def test_job_outbox_constant_in_backends():
    """JOB_OUTBOX in control_center.backends.job_outbox names /var/aiplatform/job-requests."""
    text = _read_job_outbox(BACKENDS_JOB_OUTBOX)
    match = re.search(
        r'JOB_OUTBOX\s*=\s*Path\(["\'](/var/aiplatform/job-requests)["\']\)',
        text,
        re.MULTILINE,
    )
    assert match is not None, "JOB_OUTBOX constant not found in backends/job_outbox.py"
