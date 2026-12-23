"""Tests for the outbox folder addition in install.sh (task ob6)."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INSTALL_SCRIPT = REPO_ROOT / "scripts" / "install" / "install.sh"
LOCAL_CODER_OUTBOX = REPO_ROOT / "scripts" / "local-coder" / "outbox.py"
BACKENDS_OUTBOX = REPO_ROOT / "src" / "control_center" / "backends" / "outbox.py"


def _read_script() -> str:
    return INSTALL_SCRIPT.read_text()


def _read_outbox(path: Path) -> str:
    return path.read_text()


def test_outbox_ensure_dir_line_exists():
    """Exactly one uncommented line makes /var/aiplatform/requests.

    With owner $OWNER, group aiportal, mode 770.
    """
    text = _read_script()
    pattern = re.compile(
        r'^\s*ensure_dir\s+/var/aiplatform/requests\s+"\$OWNER"\s+aiportal\s+770\s*$',
        re.MULTILINE,
    )
    matches = pattern.findall(text)
    assert len(matches) == 1, f"Expected exactly 1 matching line, found {len(matches)}"


def test_outbox_after_localqueue_and_same_function():
    """The outbox line comes after the localqueue line and inside the same shell function."""
    text = _read_script()
    lines = text.splitlines()

    localqueue_idx = None
    outbox_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if "ensure_dir /var/aiplatform/localqueue" in stripped:
            localqueue_idx = i
        if "ensure_dir /var/aiplatform/requests" in stripped and not stripped.startswith("#"):
            outbox_idx = i

    assert localqueue_idx is not None, "localqueue line not found"
    assert outbox_idx is not None, "outbox line not found"
    assert outbox_idx > localqueue_idx, "outbox must come after localqueue"

    # Check no closing-brace-only line between them (same function)
    for j in range(localqueue_idx + 1, outbox_idx):
        assert lines[j].strip() != "}", f"Closing brace at line {j} breaks the function scope"


def test_outbox_constant_in_local_coder():
    """OUTBOX in scripts/local-coder/outbox.py names /var/aiplatform/requests."""
    text = _read_outbox(LOCAL_CODER_OUTBOX)
    match = re.search(r'^OUTBOX\s*=\s*["\'](/var/aiplatform/requests)["\']', text, re.MULTILINE)
    assert match is not None, "OUTBOX constant not found in local-coder/outbox.py"


def test_outbox_constant_in_backends():
    """OUTBOX in control_center.backends.outbox names /var/aiplatform/requests."""
    text = _read_outbox(BACKENDS_OUTBOX)
    match = re.search(
        r'OUTBOX\s*=\s*Path\(["\'](/var/aiplatform/requests)["\']\)',
        text,
        re.MULTILINE,
    )
    assert match is not None, "OUTBOX constant not found in backends/outbox.py"
