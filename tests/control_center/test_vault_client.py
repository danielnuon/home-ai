"""The Brain vault client against the real aivault service on a real socket (spec v2 7.1)."""

import os
import threading
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.ipc import ConnectionLimits, JsonLineServer
from control_center.backends.errors import (
    ConflictError,
    NotFoundError,
    RefusedError,
    StepUpRequiredError,
)
from control_center.backends.vault_client import AivaultVault
from control_center.contract.vault import CaptureRequest
from tests.aiplatform.test_aivault_service import vault  # noqa: F401 - fixture

ME = os.getuid()


@pytest.fixture
def client(vault: VaultService, tmp_path: Path) -> Iterator[AivaultVault]:  # noqa: F811
    """The fixture vault served to this test's own uid as Brain."""
    vault.brain_uid = ME
    vault.tools_uid = -1
    path = tmp_path / "s.sock"
    server = JsonLineServer(path, vault.handle, mode=0o600, limits=ConnectionLimits(5, 4))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AivaultVault(path)
    server.shutdown()
    server.server_close()


def test_reads_validate_as_the_contract_models(client: AivaultVault) -> None:
    """Areas, one area, a note and today come back as contract models, restricted areas locked."""
    overview = client.areas()
    locked = {a.slug: a for a in overview.areas if a.locked}
    assert set(locked) == {"finances", "rental", "health"}
    assert {a.slug for a in overview.areas} - set(locked) == {"home-yard", "side-projects"}
    for card in locked.values():
        counts = (card.open_projects, card.overdue, card.due_soon, card.waiting, card.obligations)
        assert (card.cls, counts, card.last_activity) == ("restricted", (0,) * 5, None)
    roof = client.area("home-yard")
    assert [i.title for i in roof.overdue] == ["Roof"]
    assert roof.overdue[0].cls == "internal"
    note = client.note("internal", roof.overdue[0].rel)
    assert note.title == "Roof" and "Body of Roof." in note.body
    assert "Secret" not in client.today().model_dump_json()


def test_refusals_map_to_brain_errors(client: AivaultVault) -> None:
    """not_found, step_up_required and refused become the errors Brain's routes answer with."""
    with pytest.raises(NotFoundError):
        client.area("vehicles")
    with pytest.raises(StepUpRequiredError):
        client.area("finances")
    with pytest.raises(StepUpRequiredError):
        client.note("restricted", "projects/taxes.md")
    with pytest.raises(RefusedError):
        client.capture(CaptureRequest(area="side-projects", cls="internal", text="x"))


def test_capture_and_fingerprint(client: AivaultVault, vault: VaultService) -> None:  # noqa: F811
    """A capture lands under internal/captures, and the fingerprint moves after a re-index."""
    before = client.fingerprint()
    result = client.capture(CaptureRequest(area="home-yard", text="Check the gutters"))
    assert result.cls == "internal" and result.rel.startswith("captures/")
    vault.refresh()
    assert client.fingerprint() != before


def test_a_dead_socket_is_a_conflict_and_fingerprint_says_unavailable(tmp_path: Path) -> None:
    """No service: reads raise ConflictError with plain words; the poller gets a fixed value."""
    down = AivaultVault(tmp_path / "none.sock")
    with pytest.raises(ConflictError, match="vault service"):
        down.areas()
    assert down.fingerprint() == "unavailable"


@pytest.mark.parametrize(
    "error_cls",
    [ConflictError, RefusedError, StepUpRequiredError, NotFoundError],
)
def test_fingerprint_returns_unavailable_on_backend_errors(
    client: AivaultVault, error_cls: type[Exception]
) -> None:
    """Any BackendError subclass from _ask makes fingerprint return 'unavailable'."""
    with patch.object(client, "_ask", side_effect=error_cls("test refusal")):
        assert client.fingerprint() == "unavailable"
