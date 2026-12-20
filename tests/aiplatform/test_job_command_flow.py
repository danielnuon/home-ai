"""End-to-end flow for a non-code job through main, draft runner and AivaultDraftWriter."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from aiplatform.jobs.__main__ import MODEL_KEY_ENV, main
from aiplatform.tool_server.identity import DataClass

PERSONA_TEXT = """---
id: home-admin
name: Home admin assistant
profile: P16
class_max: internal
grants: [notes.read, notes.draft]
model_family: WRITE
context_cap: 32768
burst: false
---
You help with household admin.
"""


def _make_persona(tmp_path: Path) -> Path:
    """Write a persona file and return its path."""
    persona_dir = tmp_path / "personas"
    persona_dir.mkdir()
    persona_file = persona_dir / "home-admin.md"
    persona_file.write_text(PERSONA_TEXT, encoding="utf-8")
    return persona_file


def _make_spec(tmp_path: Path, kind: str, data_class: str, inputs: list[tuple[str, str]]) -> Path:
    """Write a job spec file and return its path."""
    spec_lines = [
        "---",
        "id: j-flow-1",
        f"job: {kind}",
        "persona: home-admin",
        f"data_class: {data_class}",
        "title: Test draft",
        "---",
        "",
        "## Instructions",
        "",
        "Draft something useful.",
        "",
    ]
    if inputs:
        spec_lines.extend(["", "## Inputs", ""])
        for cls, rel in inputs:
            spec_lines.append(f"- {cls}:{rel}")
    spec_file = tmp_path / "spec.md"
    spec_file.write_text("\n".join(spec_lines) + "\n", encoding="utf-8")
    return spec_file


class FakeModel:
    """Records calls and returns a fixed answer."""

    def __init__(self, answer: str = "Here is the draft.") -> None:
        """Start with a fixed answer."""
        self.answer = answer
        self.calls: list[tuple[list[dict[str, str]], int]] = []

    def complete(self, messages: list[dict[str, str]], *, max_tokens: int) -> str:
        """Record the call and return the answer."""
        self.calls.append((list(messages), max_tokens))
        return self.answer


class FakeAivaultClient:
    """Records read and draft calls."""

    def __init__(self) -> None:
        """Start empty."""
        self.read_calls: list[tuple[DataClass, str]] = []
        self.draft_calls: list[tuple[DataClass, str, str]] = []

    def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """Record and return a fake note."""
        self.read_calls.append((cls, rel))
        return {"text": f"Content of {rel}"}

    def draft(self, cls: DataClass, name: str, text: str) -> dict[str, Any]:
        """Record and return a fake draft result."""
        self.draft_calls.append((cls, name, text))
        return {"rel": f"drafts/{name}"}


@pytest.fixture
def persona_path(tmp_path: Path) -> Path:
    """A temporary persona file."""
    return _make_persona(tmp_path)


@pytest.fixture
def model_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the model key environment variable."""
    monkeypatch.setenv(MODEL_KEY_ENV, "test-key")


@pytest.fixture
def fake_client() -> FakeAivaultClient:
    """A fake aivault client."""
    return FakeAivaultClient()


@pytest.fixture
def fake_model() -> FakeModel:
    """A fake model with a fixed answer."""
    return FakeModel(answer="Here is the draft.")


@pytest.mark.parametrize(
    ("kind", "data_class"),
    [
        ("draft", "internal"),
        ("triage", "internal"),
        ("summarize", "internal"),
    ],
)
def test_job_flow(  # noqa: PLR0913,PLR0917
    kind: str,
    data_class: str,
    persona_path: Path,
    model_key: None,
    fake_client: FakeAivaultClient,
    fake_model: FakeModel,
    tmp_path: Path,
) -> None:
    """One job through main: two inputs, one model call, one draft, success JSON."""
    spec_file = _make_spec(
        tmp_path,
        kind,
        data_class,
        [("internal", "projects/roof.md"), ("public", "notes/bill.md")],
    )

    with (
        patch("aiplatform.jobs.__main__.AivaultClient", return_value=fake_client),
        patch("aiplatform.jobs.__main__.ShimModel") as mock_model_cls,
        patch("aiplatform.jobs.__main__.date") as mock_date,
    ):
        mock_model_cls.return_value = fake_model
        mock_date.today.return_value = date(2026, 1, 15)

        result = main(
            [
                "--spec",
                str(spec_file),
                "--personas",
                str(persona_path.parent),
                "--model-url",
                "http://127.0.0.1:1",
                "--socket",
                str(tmp_path / "vault.sock"),
            ],
        )

    assert result == 0

    # Two inputs read in order
    assert len(fake_client.read_calls) == 2
    assert fake_client.read_calls[0] == (DataClass.INTERNAL, "projects/roof.md")
    assert fake_client.read_calls[1] == (DataClass.PUBLIC, "notes/bill.md")

    # One model call
    assert len(fake_model.calls) == 1
    messages, _max_tokens = fake_model.calls[0]
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"

    # One draft written with correct class and answer
    assert len(fake_client.draft_calls) == 1
    cls_arg, name_arg, text_arg = fake_client.draft_calls[0]
    assert cls_arg is DataClass.INTERNAL
    assert name_arg == f"2026-01-15-{kind}-test-draft-j-flow-1.md"
    assert "Here is the draft." in text_arg

    # Exactly the success JSON on stdout
    # (captured via capfd or similar - we check exit code and that no error)
    assert result == 0


def test_job_flow_no_input_text_in_stdout(  # noqa: PLR0913,PLR0917
    persona_path: Path,
    model_key: None,
    fake_client: FakeAivaultClient,
    fake_model: FakeModel,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """The success JSON contains no input content or prompt text."""
    spec_file = _make_spec(
        tmp_path,
        "draft",
        "internal",
        [("internal", "projects/roof.md"), ("public", "notes/bill.md")],
    )

    with (
        patch("aiplatform.jobs.__main__.AivaultClient", return_value=fake_client),
        patch("aiplatform.jobs.__main__.ShimModel") as mock_model_cls,
        patch("aiplatform.jobs.__main__.date") as mock_date,
    ):
        mock_model_cls.return_value = fake_model
        mock_date.today.return_value = date(2026, 1, 15)

        result = main(
            [
                "--spec",
                str(spec_file),
                "--personas",
                str(persona_path.parent),
                "--model-url",
                "http://127.0.0.1:1",
                "--socket",
                str(tmp_path / "vault.sock"),
            ],
        )

    assert result == 0
    captured = capfd.readouterr()
    stdout = captured.out.strip()
    parsed = json.loads(stdout)
    assert parsed["ok"] is True
    assert "drafts/" in parsed["draft"]
    assert parsed["cls"] == "internal"
    # No input content or prompt text in stdout
    assert "projects/roof" not in stdout
    assert "notes/bill" not in stdout
    assert "You help with household admin" not in stdout
    assert "Draft something useful." not in stdout
    assert "Here is the draft." not in stdout
    assert set(parsed) == {"ok", "draft", "cls"}
