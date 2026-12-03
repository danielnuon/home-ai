"""The on-device containment suite (spec 25.1, 24.1 Phase 3). Skipped unless AIP_CONTAINMENT=1.

Run it on the Mac after the Phase 3 services are installed, with ``scripts/phase3/containment.sh``,
which runs the ``aitools`` part as that user and the ``owner`` part as the Owner.
"""

import os
from pathlib import Path

import pytest

from aiplatform.isolation.paths import DataRoot, choose_data_root
from aiplatform.policy import Policy, load_policy

LIVE = os.environ.get("AIP_CONTAINMENT") == "1"
IMAGE = os.environ.get("AIP_CONTAINMENT_IMAGE", "python:3.12-slim")
DOCKER_PROXY = Path("/var/aiplatform/docker/docker.sock")
EGRESS_CONTROL = Path("/var/aiplatform/egress/control.sock")
POLICY_PATH = Path(os.environ.get("AIP_POLICY", "/etc/aiplatform/policy.yaml"))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip every test here unless the suite was asked for on the Mac."""
    if LIVE:
        return
    skip = pytest.mark.skip(reason="containment suite runs on the Mac only (AIP_CONTAINMENT=1)")
    for item in items:
        if "containment" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def live_policy() -> Policy:
    """The installed policy."""
    return load_policy(POLICY_PATH)


@pytest.fixture(scope="session")
def data_root() -> DataRoot:
    """The installed data root."""
    return choose_data_root()
