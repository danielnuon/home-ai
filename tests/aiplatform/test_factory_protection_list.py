"""Tests that the real factory path list covers the security boundary.

Imports diffcheck via sys.path.insert and importlib.import_module, reads
config/factory/protected_paths.txt from the repository root, and verifies
that protected_hits covers every listed path while leaving negative-control
paths untouched.
"""

import importlib
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_LOCAL_CODER = _REPO_ROOT / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))

dc = importlib.import_module("diffcheck")
load_patterns = dc.load_patterns
protected_hits = dc.protected_hits

# Paths that must be covered by the protected patterns.
EXPECTED_PATHS = sorted(
    [
        ".github/actions/setup/action.yml",
        ".github/workflows/ci.yml",
        "Makefile",
        "Personas/Reviewer.md",
        "Personas/reviewer.md",
        "config/factory/infra_patterns.txt",
        "config/factory/protected_paths.txt",
        "config/policy.yaml",
        "docs/quality/seeded-defects/proof.diff",
        "personas/reviewer.md",
        "scripts/install/install.sh",
        "scripts/local-coder/integrator.py",
        "scripts/local-coder/validator.py",
        "src/aiplatform/__init__.py",
        "src/aiplatform/audit_logger/__init__.py",
        "src/aiplatform/approval_gate/__init__.py",
        "src/aiplatform/aivault/__init__.py",
        "src/aiplatform/docker_api_proxy/__init__.py",
        "src/aiplatform/egress_proxy/__init__.py",
        "src/aiplatform/inference/burst.py",
        "src/aiplatform/inference/router.py",
        "src/aiplatform/inference/scrubber.py",
        "src/aiplatform/ipc.py",
        "src/aiplatform/isolation/__init__.py",
        "src/aiplatform/mount_wrapper/__init__.py",
        "src/aiplatform/personas.py",
        "src/aiplatform/pipeline_engine/lead_web.py",
        "src/aiplatform/pipeline_engine/reply_links.py",
        "src/aiplatform/policy/__init__.py",
        "src/aiplatform/release/__init__.py",
        "src/aiplatform/release/applier.py",
        "src/aiplatform/secrets_broker/__init__.py",
        "src/aiplatform/tool_server/__init__.py",
        "src/aiplatform/tool_server/browser_relay.py",
        "src/aiplatform/vault/scan.py",
        "src/aiplatform/web_lookup/service.py",
        "src/control_center/routes/session.py",
        "src/control_center/security.py",
        "tests/aiplatform/test_factory_contracts.py",
        "tests/aiplatform/test_factory_protection_list.py",
        "tests/aiplatform/test_phase11_interfaces.py",
        "tests/aiplatform/test_pivot_contracts.py",
        "tests/aiplatform/test_vault_interfaces.py",
    ]
)

# Paths that must NOT be caught by the protected patterns.
SHOULD_NOT_MATCH = [
    "docs/public-guide.md",
    "tests/aiplatform/test_example_unit.py",
]


@pytest.fixture()
def patterns() -> list[str]:
    """Load patterns from config/factory/protected_paths.txt."""
    path = _REPO_ROOT / "config" / "factory" / "protected_paths.txt"
    text = path.read_text()
    return load_patterns(text)


def test_all_expected_paths_covered(patterns: list[str]) -> None:
    """Every expected path must appear in protected_hits."""
    hits = protected_hits(iter(EXPECTED_PATHS), iter(patterns))
    assert hits == EXPECTED_PATHS, (
        f"Missing: {set(EXPECTED_PATHS) - set(hits)}; Extra: {set(hits) - set(EXPECTED_PATHS)}"
    )


def test_negative_control_paths_not_caught(patterns: list[str]) -> None:
    """Negative control paths must not be caught."""
    hits = protected_hits(iter(SHOULD_NOT_MATCH), iter(patterns))
    assert hits == [], f"Unexpected hits: {hits}"
