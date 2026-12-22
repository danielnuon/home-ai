"""Demonstrate lost vault changes on a failed refresh with one offline fixture."""

from unittest.mock import Mock

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import _note

pytest_plugins = ["tests.aiplatform.test_aivault_service"]


@pytest.mark.parametrize(
    "target",
    [
        "aiplatform.aivault.service.scan_class",
        "aiplatform.aivault.service.os.replace",
    ],
)
def test_failed_refresh_loses_changes(vault, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """A failed scan or replace during refresh should not lose the change on retry."""
    path = class_dir(vault.root, DataClass.PUBLIC) / "notes" / "new.md"
    path.write_text(_note("note", "engineering", "New"))

    with monkeypatch.context() as m:
        m.setattr(target, Mock(side_effect=OSError("offline")))
        with pytest.raises(OSError, match="offline"):
            vault.refresh()

    # After the patch context, the change should have been retried successfully.
    assert vault.refresh() == [DataClass.PUBLIC]
    rollup = (vault.root / "_system" / "rollup-public.json").read_text()
    assert "engineering" in rollup

    # A second refresh with no changes should return [].
    assert vault.refresh() == []
