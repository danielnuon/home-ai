"""Tests for the idea chat routes (ir1-idea-routes).

Drives the idea routes in src/control_center/routes/ideas.py through the app
with the mock backends, using the ``client`` fixture from conftest.
"""

from fastapi.testclient import TestClient


class TestStartIdea:
    """POST /api/v1/idea-chats creates a new idea conversation."""

    def test_post_idea_returns_200_with_asking_state(self, client: TestClient) -> None:
        """POST /api/v1/idea-chats with valid text returns 200, state 'asking', one planner turn."""
        post_data = {"text": "Track my reading"}
        resp = client.post("/api/v1/idea-chats", json=post_data)
        assert resp.status_code == 200
        body = resp.json()
        assert body["state"] == "asking"
        assert body["idea"] == "Track my reading"
        assert len(body["turns"]) == 1
        assert body["turns"][0]["role"] == "planner"

    def test_post_idea_empty_text_returns_422(self, client: TestClient) -> None:
        """POST /api/v1/idea-chats with empty text returns 422."""
        resp = client.post("/api/v1/idea-chats", json={"text": ""})
        assert resp.status_code == 422

    def test_post_idea_too_long_text_returns_422(self, client: TestClient) -> None:
        """POST /api/v1/idea-chats with 4001-character text returns 422."""
        resp = client.post("/api/v1/idea-chats", json={"text": "x" * 4001})
        assert resp.status_code == 422


class TestGetIdea:
    """GET /api/v1/idea-chats/<id> returns the idea or 404."""

    def test_get_idea_returns_same_body_as_post(self, client: TestClient) -> None:
        """GET /api/v1/idea-chats/<id> returns the same body as the POST."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        post_body = post_resp.json()
        idea_id = post_body["id"]
        get_resp = client.get(f"/api/v1/idea-chats/{idea_id}")
        assert get_resp.status_code == 200
        assert get_resp.json() == post_body

    def test_get_idea_not_found_returns_404(self, client: TestClient) -> None:
        """GET /api/v1/idea-chats/idea-mock-99 returns 404."""
        resp = client.get("/api/v1/idea-chats/idea-mock-99")
        assert resp.status_code == 404


class TestAnswerIdea:
    """POST /api/v1/idea-chats/<id>/answer answers the planner."""

    def test_answer_frame_it_returns_framed(self, client: TestClient) -> None:
        """POST .../answer with 'frame it' returns state 'framed'."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        idea_id = post_resp.json()["id"]
        answer_resp = client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "frame it"})
        assert answer_resp.status_code == 200
        assert answer_resp.json()["state"] == "framed"

    def test_answer_on_framed_returns_409(self, client: TestClient) -> None:
        """POST .../answer on a framed idea returns 409."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        idea_id = post_resp.json()["id"]
        client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "frame it"})
        answer_resp = client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "frame it"})
        assert answer_resp.status_code == 409


class TestFrameIdea:
    """POST /api/v1/idea-chats/<id>/frame frames the idea."""

    def test_frame_on_asking_returns_framed(self, client: TestClient) -> None:
        """POST .../frame on an asking idea returns 'framed'."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        idea_id = post_resp.json()["id"]
        frame_resp = client.post(f"/api/v1/idea-chats/{idea_id}/frame")
        assert frame_resp.status_code == 200
        assert frame_resp.json()["state"] == "framed"


class TestConfirmIdea:
    """POST /api/v1/idea-chats/<id>/confirm confirms a framed idea."""

    def test_confirm_returns_confirmed_with_request_rel(self, client: TestClient) -> None:
        """POST .../confirm returns 'confirmed' and a non-empty request_rel."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        idea_id = post_resp.json()["id"]
        client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "frame it"})
        confirm_resp = client.post(f"/api/v1/idea-chats/{idea_id}/confirm")
        assert confirm_resp.status_code == 200
        assert confirm_resp.json()["state"] == "confirmed"
        assert confirm_resp.json()["request_rel"] != ""

    def test_second_confirm_returns_409(self, client: TestClient) -> None:
        """A second confirm on the same idea returns 409."""
        post_data = {"text": "Track my reading"}
        post_resp = client.post("/api/v1/idea-chats", json=post_data)
        assert post_resp.status_code == 200
        idea_id = post_resp.json()["id"]
        client.post(f"/api/v1/idea-chats/{idea_id}/answer", json={"text": "frame it"})
        client.post(f"/api/v1/idea-chats/{idea_id}/confirm")
        confirm_resp = client.post(f"/api/v1/idea-chats/{idea_id}/confirm")
        assert confirm_resp.status_code == 409
