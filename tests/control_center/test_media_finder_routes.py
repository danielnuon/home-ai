"""The Media and Better models routes on the mocks, and that the installed Brain holds both."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aiplatform.inference.image_jobs import MAX_PROMPT, MAX_QUEUED, SIDES
from control_center import build
from control_center.backends.mock.media import MAX_WAITING
from control_center.contract.media import PROMPT_MAX, SHAPES
from control_center.wiring import build_mock_backends

API = "/api/v1"


def test_the_page_limits_match_the_image_queue() -> None:
    """What the page allows is what the queue takes, so nothing accepted here is refused there."""
    assert MAX_PROMPT == PROMPT_MAX
    assert MAX_QUEUED == MAX_WAITING
    assert {side for size in SHAPES.values() for side in size} <= SIDES


def test_a_new_picture_goes_last_in_the_queue(client: TestClient) -> None:
    """Asking adds a waiting picture in the chosen shape, after the ones already waiting."""
    before = client.get(f"{API}/media").json()["queue"]
    answer = client.post(
        f"{API}/media/pictures", json={"prompt": "  A made-up hill ", "shape": "tall"}
    )
    assert answer.status_code == 200
    queue = answer.json()["queue"]
    assert [p["id"] for p in queue[:-1]] == [p["id"] for p in before]
    assert (queue[-1]["prompt"], queue[-1]["width"], queue[-1]["height"]) == (
        "A made-up hill",
        768,
        1024,
    )


def test_a_full_queue_refuses_the_next(client: TestClient) -> None:
    """The twenty-first waiting picture gets 409."""
    body = {"prompt": "x", "shape": "square"}
    waiting = len(client.get(f"{API}/media").json()["queue"])
    for _ in range(MAX_WAITING - waiting):
        assert client.post(f"{API}/media/pictures", json=body).status_code == 200
    assert client.post(f"{API}/media/pictures", json=body).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"prompt": "", "shape": "wide"},
        {"prompt": "x" * (PROMPT_MAX + 1), "shape": "wide"},
        {"prompt": "x", "shape": "round"},
    ],
)
def test_a_bad_request_is_refused(client: TestClient, body: dict[str, str]) -> None:
    """Empty and over-long descriptions and unknown shapes get 422."""
    assert client.post(f"{API}/media/pictures", json=body).status_code == 422


def test_cancel_only_a_waiting_picture(client: TestClient) -> None:
    """A waiting picture leaves the queue once; a finished one can't be cancelled."""
    page = client.get(f"{API}/media").json()
    waiting, done = page["queue"][0]["id"], page["pictures"][0]["id"]
    after = client.post(f"{API}/media/pictures/{waiting}/cancel")
    assert waiting not in [p["id"] for p in after.json()["queue"]]
    assert client.post(f"{API}/media/pictures/{waiting}/cancel").status_code == 409
    assert client.post(f"{API}/media/pictures/{done}/cancel").status_code == 409


def test_delete_hides_the_file_and_restore_brings_it_back(client: TestClient) -> None:
    """A deleted picture moves to its own list, its file answers 404, and it can come back."""
    first = client.get(f"{API}/media").json()["pictures"][0]["id"]
    url = f"{API}/media/pictures/{first}"
    shown = client.get(f"{url}/file")
    assert shown.headers["content-type"] == "image/png"
    assert shown.headers["cache-control"] == "private, no-store"
    assert shown.content.startswith(b"\x89PNG")
    gone = client.post(f"{url}/delete").json()
    assert [p["id"] for p in gone["deleted"]] == [first]
    assert first not in [p["id"] for p in gone["pictures"]]
    assert client.get(f"{url}/file").status_code == 404
    assert client.post(f"{url}/delete").status_code == 409
    back = client.post(f"{url}/restore").json()
    assert back["pictures"][0]["id"] == first and back["deleted"] == []
    assert client.post(f"{url}/restore").status_code == 409


def test_an_unknown_picture_is_404(client: TestClient) -> None:
    """Every action on an id that isn't there answers 404."""
    for verb in ("cancel", "delete", "restore"):
        assert client.post(f"{API}/media/pictures/nope/{verb}").status_code == 404
    assert client.get(f"{API}/media/pictures/nope/file").status_code == 404


def test_the_finder_marks_only_a_higher_scoring_other_model(client: TestClient) -> None:
    """`better` follows its rule on every sample row, and a model to keep is not marked."""
    found = client.get(f"{API}/model-finder").json()
    assert found["available"] is True
    assert [r["better"] for r in found["rows"]] == [True, True, False]
    assert all(r["reasons"] for r in found["refused"])


def test_the_installed_brain_holds_both() -> None:
    """While both are served by mocks, no route of either answers on live data."""
    nowhere = Path("/nonexistent")
    backends, _ = build_mock_backends(
        nowhere / "gate.sock", "standin", live=True, ops_socket=nowhere / "ops.sock"
    )
    states = build.derive(backends)
    for method, path in (
        ("GET", "/media"),
        ("POST", "/media/pictures"),
        ("GET", "/media/pictures/a/file"),
        ("GET", "/model-finder"),
    ):
        assert states.refusal(method, path) is not None, path
