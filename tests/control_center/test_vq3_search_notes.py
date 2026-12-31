"""Search shows the matching notes after the past chats."""

import dataclasses
from typing import Any

import pytest
from fastapi.testclient import TestClient

from control_center.backends import vault_client
from control_center.backends.errors import BackendError, ConflictError, RefusedError
from control_center.contract.vault import NoteHit, NoteHits

DOWN = "Notes can't be searched right now"


class FakeVault:
    """Answers a search with the given hits, or raises the given error."""

    def __init__(self, answer: list[NoteHit] | BackendError) -> None:
        """Keep the answer."""
        self.answer = answer
        self.asked: list[str] = []

    def search(self, query: str) -> NoteHits:
        """The answer, whatever the query."""
        self.asked.append(query)
        if isinstance(self.answer, BackendError):
            raise self.answer
        return NoteHits(hits=self.answer)


def use(client: TestClient, answer: list[NoteHit] | BackendError) -> FakeVault:
    """Put a fake vault behind the running app."""
    vault = FakeVault(answer)
    state: Any = client.app.state  # type: ignore[attr-defined]
    state.backends = dataclasses.replace(state.backends, vault=vault)
    return vault


def sections(client: TestClient, query: str) -> list[dict[str, Any]]:
    """The sections a search answers with."""
    answer = client.get("/api/v1/search", params={"q": query})
    assert answer.status_code == 200
    return list(answer.json()["sections"])


def hit(**changes: str) -> NoteHit:
    """One made-up hit."""
    fields = {"rel": "projects/shed.md", "cls": "internal", "title": "Shed", "snippet": "new roof"}
    return NoteHit.model_validate(fields | changes)


def test_a_note_is_found_and_its_link_opens(client: TestClient) -> None:
    """The href names the note that the note route shows."""
    notes = next(s for s in sections(client, "roof repair") if s["name"] == "Notes")
    found = notes["results"][0]
    assert found["id"] == "internal/projects/roof-repair.md"
    assert found["title"] == "Roof repair"
    assert client.get(f"/api/v1{found['href']}").status_code == 200


def test_the_other_sections_come_first_and_stay_as_they_were(client: TestClient) -> None:
    """Notes are added at the end, and nothing piles up from one search to the next."""
    use(client, [])
    before = sections(client, "a")
    assert before
    use(client, [hit()])
    for _ in range(2):
        after = sections(client, "a")
        assert after[:-1] == before
        assert after[-1]["name"] == "Notes"


def test_a_path_is_quoted_and_its_slashes_are_not(client: TestClient) -> None:
    """A space, # or ? in a file name must not cut the link short."""
    use(client, [hit(rel="notes/a b#c?.md", cls="public")])
    found = sections(client, "a")[-1]["results"][0]
    assert found["href"] == "/notes/public/notes/a%20b%23c%3F.md"
    assert found["id"] == "public/notes/a b#c?.md"


def test_a_snippet_stays_plain_text(client: TestClient) -> None:
    """Brain passes the words on as they are; the page shows them as text."""
    use(client, [hit(snippet="<b>new</b> roof")])
    assert sections(client, "a")[-1]["results"][0]["meta"] == "<b>new</b> roof"


def test_no_matching_note_adds_nothing(client: TestClient) -> None:
    """An empty section would only be noise."""
    use(client, [])
    assert all("Notes" not in s["name"] for s in sections(client, "a"))


@pytest.mark.parametrize("query", ["", " "])
def test_an_empty_search_never_asks_the_vault(client: TestClient, query: str) -> None:
    """The page opens with an empty search."""
    vault = use(client, ConflictError("marker"))
    assert all("Notes" not in s["name"] for s in sections(client, query))
    assert vault.asked == []


@pytest.mark.parametrize("error", [ConflictError("marker"), RefusedError("marker")])
def test_an_outage_is_said_and_the_rest_still_shows(
    client: TestClient, error: BackendError
) -> None:
    """The reason stays out of the answer."""
    use(client, [])
    before = sections(client, "a")
    use(client, error)
    after = sections(client, "a")
    assert after == [*before, {"name": DOWN, "results": []}]
    assert "marker" not in repr(after)


def test_an_answer_that_cannot_be_read_is_an_outage_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The past chats must still show, and the error must not quote the answer."""
    answer = {"ok": True, "hits": [{"title": "marker"}]}
    monkeypatch.setattr(vault_client, "call", lambda *_a, **_kw: answer)
    with pytest.raises(ConflictError) as error:
        vault_client.AivaultVault().search("a")
    assert "marker" not in repr(error.value)
    assert error.value.__cause__ is None
