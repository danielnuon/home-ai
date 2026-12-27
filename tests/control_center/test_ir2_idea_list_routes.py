"""Tests for the idea chat list and revision routes (ir2).

Verifies GET /idea-chats, POST /idea-chats, frame, confirm, revise, and edge cases
such as unknown ids, wrong-state conflicts, and text-length validation.
"""

from fastapi.testclient import TestClient


def test_empty_list(client: TestClient) -> None:
    """A new client returns an empty idea list."""
    resp = client.get("/api/v1/idea-chats")
    assert resp.status_code == 200
    assert resp.json() == {"ideas": []}


def test_two_posts_list_newest_first(client: TestClient) -> None:
    """Two POSTs produce a newest-first list with distinct ids and only id, title, state."""
    r1 = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r1.status_code == 200
    id1 = r1.json()["id"]

    r2 = client.post("/api/v1/idea-chats", json={"text": "Write a novel"})
    assert r2.status_code == 200
    id2 = r2.json()["id"]

    assert id1 != id2

    resp = client.get("/api/v1/idea-chats")
    assert resp.status_code == 200
    ideas = resp.json()["ideas"]
    assert len(ideas) == 2
    # newest first means id2 should appear before id1
    assert ideas[0]["id"] == id2
    assert ideas[1]["id"] == id1
    # Only id, title, state fields present
    for idea in ideas:
        assert set(idea.keys()) == {"id", "title", "state"}


def test_state_transitions_in_list(client: TestClient) -> None:
    """After frame and confirm the list reflects asking, framed, confirmed."""
    r1 = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r1.status_code == 200
    id1 = r1.json()["id"]

    r2 = client.post("/api/v1/idea-chats", json={"text": "Write a novel"})
    assert r2.status_code == 200
    _id2 = r2.json()["id"]

    # id1 is asking
    resp = client.get("/api/v1/idea-chats")
    assert resp.json()["ideas"][1]["state"] == "asking"

    # Frame id1
    resp = client.post(f"/api/v1/idea-chats/{id1}/frame")
    assert resp.status_code == 200

    # List should show id1 as framed
    resp = client.get("/api/v1/idea-chats")
    assert resp.json()["ideas"][1]["state"] == "framed"

    # Confirm id1
    resp = client.post(f"/api/v1/idea-chats/{id1}/confirm")
    assert resp.status_code == 200

    # List should show id1 as confirmed
    resp = client.get("/api/v1/idea-chats")
    assert resp.json()["ideas"][1]["state"] == "confirmed"
    # id2 should still be asking
    assert resp.json()["ideas"][0]["state"] == "asking"


def test_revise_framed_then_confirm(client: TestClient) -> None:
    """Revise a framed idea returns 200, stays framed, change is last owner turn, then confirm."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    # Frame it
    resp = client.post(f"/api/v1/idea-chats/{idea_id}/frame")
    assert resp.status_code == 200
    assert resp.json()["state"] == "framed"

    # Revise
    resp = client.post(
        f"/api/v1/idea-chats/{idea_id}/revise",
        json={"text": "Drop the second assumption"},
    )
    assert resp.status_code == 200
    assert resp.json()["state"] == "framed"

    # The last turn should be the owner's exact change
    turns = resp.json()["turns"]
    assert turns[-1]["text"] == "Drop the second assumption"

    # The last owner turn should be the revise text
    owner_turns = [t for t in turns if t["role"] == "owner"]
    assert owner_turns[-1]["text"] == "Drop the second assumption"

    # Confirm should succeed
    resp = client.post(f"/api/v1/idea-chats/{idea_id}/confirm")
    assert resp.status_code == 200
    assert resp.json()["state"] == "confirmed"


def test_revise_unknown_idea_404(client: TestClient) -> None:
    """Revise with an unknown idea id returns 404."""
    resp = client.post(
        "/api/v1/idea-chats/nonexistent-id/revise",
        json={"text": "Drop the second assumption"},
    )
    assert resp.status_code == 404


def test_revise_confirmed_409(client: TestClient) -> None:
    """Revise on an already confirmed idea returns 409."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    # Frame then confirm so it's no longer framed
    client.post(f"/api/v1/idea-chats/{idea_id}/frame")
    client.post(f"/api/v1/idea-chats/{idea_id}/confirm")

    resp = client.post(
        f"/api/v1/idea-chats/{idea_id}/revise",
        json={"text": "Drop the second assumption"},
    )
    assert resp.status_code == 409


def test_revise_empty_text_422(client: TestClient) -> None:
    """Revise on a framed idea with empty text returns 422."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    client.post(f"/api/v1/idea-chats/{idea_id}/frame")

    resp = client.post(
        f"/api/v1/idea-chats/{idea_id}/revise",
        json={"text": ""},
    )
    assert resp.status_code == 422


def test_revise_too_long_text_422(client: TestClient) -> None:
    """Revise on a framed idea with 4001 characters returns 422."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    client.post(f"/api/v1/idea-chats/{idea_id}/frame")

    long_text = "x" * 4001
    resp = client.post(
        f"/api/v1/idea-chats/{idea_id}/revise",
        json={"text": long_text},
    )
    assert resp.status_code == 422


def test_unknown_idea_404(client: TestClient) -> None:
    """An unknown idea id returns 404."""
    resp = client.get("/api/v1/idea-chats/nonexistent-id")
    assert resp.status_code == 404


def test_answer_on_non_asking_409(client: TestClient) -> None:
    """Answering a non-asking idea returns 409."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    # Frame it so it's no longer asking
    client.post(f"/api/v1/idea-chats/{idea_id}/frame")

    resp = client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "Hello"})
    assert resp.status_code == 409


def test_confirm_non_framed_409(client: TestClient) -> None:
    """Confirming a non-framed idea returns 409."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    # Idea is in asking state, not framed
    resp = client.post(f"/api/v1/idea-chats/{idea_id}/confirm")
    assert resp.status_code == 409


def test_revise_non_framed_409(client: TestClient) -> None:
    """Revise on a non-framed idea returns 409."""
    r = client.post("/api/v1/idea-chats", json={"text": "Read a book"})
    assert r.status_code == 200
    idea_id = r.json()["id"]

    resp = client.post(
        f"/api/v1/idea-chats/{idea_id}/revise",
        json={"text": "Drop the second assumption"},
    )
    assert resp.status_code == 409


def test_empty_text_422(client: TestClient) -> None:
    """Empty text body returns 422."""
    resp = client.post("/api/v1/idea-chats", json={"text": ""})
    assert resp.status_code == 422


def test_too_long_text_422(client: TestClient) -> None:
    """Text of 4001 characters returns 422."""
    long_text = "x" * 4001
    resp = client.post("/api/v1/idea-chats", json={"text": long_text})
    assert resp.status_code == 422
