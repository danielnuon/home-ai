"""On live data Atlas and Brain's pages read the same report, and never the samples (ad3c)."""

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from aiplatform.pipeline_engine.build_view import BuildReport
from control_center import wiring
from control_center.app import create_app
from tests.control_center.conftest import empty_vault_service, make_config


def test_live_data_shows_one_report_and_never_the_samples(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The report is where the config says, for Atlas and for the pages."""
    item = {"id": "idea-real", "state": "wait_owner", "requirements": "# Real"}
    (tmp_path / "work.json").write_text(json.dumps({"version": 1, "items": [item]}))
    (tmp_path / "queue.json").write_text("not a report")
    seen: list[Any] = []
    real = wiring.build_standin
    monkeypatch.setattr(
        wiring, "build_standin", lambda options: seen.append(options) or real(options)
    )
    with empty_vault_service(tmp_path / "vault") as vault_socket:
        config = dataclasses.replace(
            make_config(dev_identity=False, owner_login="owner@example.com"),
            data="live",
            engine="standin",
            vault_socket=vault_socket,
            queue_export=tmp_path / "queue.json",
        )
        backends = create_app(config).state.backends
    report: BuildReport = seen[0].build()
    assert [row.id for row in report.requests] == ["idea-real"]
    assert [row.id for row in backends.requests.overview().requests] == ["idea-real"]
    jobs = backends.local_queue.overview()
    assert report.problem == jobs.problem
    assert report.problem == "The queue's report is not in a shape Brain understands."
    assert not report.tasks
