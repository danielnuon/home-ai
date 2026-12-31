"""Search notes through the vault client (spec v2 7.2)."""

import pytest

from control_center.backends.errors import ConflictError
from control_center.backends.mock.vault import MockVault
from control_center.backends.vault_client import AivaultVault
from control_center.contract.vault import NoteHits
from tests.aiplatform.test_aivault_service import vault  # noqa: F401 - fixture
from tests.control_center.test_vault_client import client  # noqa: F401 - fixture


def test_search_roof(client: AivaultVault) -> None:  # noqa: F811
    """client.search("roof") returns the Roof note."""
    result = client.search("roof")
    assert isinstance(result, NoteHits)
    assert len(result.hits) == 1
    hit = result.hits[0]
    assert hit.title == "Roof"
    assert hit.cls == "internal"
    assert hit.rel == "projects/roof.md"
    assert client.note(hit.cls, hit.rel).title == "Roof"


def test_search_restricted(client: AivaultVault) -> None:  # noqa: F811
    """client.search("Secret") has no hits, though the restricted note exists."""
    result = client.search("Secret")
    assert isinstance(result, NoteHits)
    assert len(result.hits) == 0


def test_search_too_long(client: AivaultVault) -> None:  # noqa: F811
    """A query of 201 characters raises an error, and the words are not in the message."""
    long_query = "a" * 201
    with pytest.raises(ConflictError) as exc_info:
        client.search(long_query)
    assert long_query not in str(exc_info.value)


def test_mock_search_word_in_title() -> None:
    """A word from a sample note's title finds it."""
    mock = MockVault()
    result = mock.search("roof")
    assert isinstance(result, NoteHits)
    assert len(result.hits) == 1
    assert result.hits[0].title == "Roof repair"


def test_mock_search_no_match() -> None:
    """A word in no note finds nothing."""
    mock = MockVault()
    result = mock.search("xyzzy")
    assert isinstance(result, NoteHits)
    assert len(result.hits) == 0


def test_mock_search_whitespace_only() -> None:
    """Whitespace-only query finds nothing."""
    mock = MockVault()
    result = mock.search("  ")
    assert isinstance(result, NoteHits)
    assert len(result.hits) == 0
