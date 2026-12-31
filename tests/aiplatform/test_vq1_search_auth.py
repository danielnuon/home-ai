"""aivault (spec v2 7.1): only Brain may search and queries stay out of audit."""

from pathlib import Path

import pytest

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir

BRAIN, TOOLS, OTHER = 466, 462, 0
JOBS_UID = 999
QUERY_MAX = 200


def _note(note_type: str, area: str, title: str, **extra: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}", *(f"{k}: {v}" for k, v in extra.items())]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


@pytest.fixture
def vault(tmp_path: Path) -> VaultService:
    """A vault with one public, one internal and one restricted project, indexed."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(tmp_path, cls) / sub).mkdir(parents=True)
    (tmp_path / "_system").mkdir()
    pub = class_dir(tmp_path, DataClass.PUBLIC) / "projects" / "site.md"
    pub.write_text(_note("project", "side-projects", "Site", status="active"))
    home = class_dir(tmp_path, DataClass.INTERNAL) / "projects" / "roof.md"
    home.write_text(_note("project", "home-yard", "Roof", status="active", due="2026-12-10"))
    tax = class_dir(tmp_path, DataClass.RESTRICTED) / "projects" / "taxes.md"
    tax.write_text(
        _note("project", "finances", "Secret tax plan", status="active", due="2026-12-01")
    )
    service = VaultService(tmp_path, BRAIN, TOOLS, jobs_uid=JOBS_UID)
    assert set(service.refresh()) == set(DataClass)
    return service


def test_tools_cannot_search(vault: VaultService) -> None:
    """The tool server is forbidden from brain.search."""
    assert vault.handle(TOOLS, {"op": "brain.search", "query": "zebrafish"})["error"] == "forbidden"


def test_other_cannot_search(vault: VaultService) -> None:
    """A stranger (uid 0) is forbidden from brain.search."""
    assert vault.handle(OTHER, {"op": "brain.search", "query": "zebrafish"})["error"] == "forbidden"


def test_stranger_cannot_search(vault: VaultService) -> None:
    """An unknown uid is forbidden from brain.search."""
    assert vault.handle(1234, {"op": "brain.search", "query": "zebrafish"})["error"] == "forbidden"


def test_jobs_uid_cannot_search(vault: VaultService) -> None:
    """The jobs_uid cannot use brain.search."""
    assert (
        vault.handle(JOBS_UID, {"op": "brain.search", "query": "zebrafish"})["error"] == "forbidden"
    )


def test_brain_missing_query_is_bad_request(vault: VaultService) -> None:
    """Brain without a query field gets bad_request."""
    result = vault.handle(BRAIN, {"op": "brain.search"})
    assert result["error"] == "bad_request"
    assert "query" in result["message"]


def test_brain_numeric_query_is_bad_request(vault: VaultService) -> None:
    """Brain with a numeric query gets bad_request."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": 42})
    assert result["error"] == "bad_request"


def test_brain_boolean_query_is_bad_request(vault: VaultService) -> None:
    """Brain with a boolean query gets bad_request."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": True})
    assert result["error"] == "bad_request"


def test_brain_too_long_query_is_bad_request(vault: VaultService) -> None:
    """Brain with 201 Unicode characters gets bad_request (too_large)."""
    long_query = "a" * 201
    result = vault.handle(BRAIN, {"op": "brain.search", "query": long_query})
    assert result["error"] == "too_large"


def test_brain_valid_200_char_query_returns_ok(vault: VaultService) -> None:
    """A valid 200 character query returns ok true with empty hits."""
    query = "a" * 200
    result = vault.handle(BRAIN, {"op": "brain.search", "query": query})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_empty_query_returns_ok(vault: VaultService) -> None:
    """An empty string query returns ok true with empty hits."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": ""})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_spaces_only_query_returns_ok(vault: VaultService) -> None:
    """A spaces-only query returns ok true with empty hits."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": "   "})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_punctuation_quote_query_returns_ok(vault: VaultService) -> None:
    """A query of just a quote returns ok true with empty hits."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": "'"})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_punctuation_asterisk_query_returns_ok(vault: VaultService) -> None:
    """A query of just an asterisk returns ok true with empty hits."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": "*"})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_punctuation_open_paren_query_returns_ok(vault: VaultService) -> None:
    """A query of just an opening parenthesis returns ok true with empty hits."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": "("})
    assert result["ok"] is True
    assert result["hits"] == []


def test_brain_search_no_audit(vault: VaultService) -> None:
    """Brain.search does not produce an audit line."""
    spy = []
    vault.audit = spy.append
    vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish"})
    assert len(spy) == 0


def test_brain_search_no_query_leak_in_error(vault: VaultService) -> None:
    """Error responses do not leak the query value."""
    result = vault.handle(BRAIN, {"op": "brain.search", "query": "sensitive_term"})
    assert "sensitive_term" not in result.get("message", "")
