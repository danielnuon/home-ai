"""The guide ask route hands the page's facts to the engine."""

from dataclasses import replace
from typing import Any

from fastapi.testclient import TestClient

from control_center.contract.shell import GuideAnswer, GuidePage, GuideQuestion

API = "/api/v1"


def _make_mock_engine() -> tuple[Any, list[tuple[GuideQuestion, GuidePage | None]]]:
    """Return a callable object that records its arguments and returns a valid answer."""
    recorded: list[tuple[GuideQuestion, GuidePage | None]] = []

    class MockEngine:
        def guide_ask(self, question: GuideQuestion, facts: GuidePage | None = None) -> GuideAnswer:
            recorded.append((question, facts))
            return GuideAnswer(
                id="GA-000000",
                question=question.question,
                page=question.page,
                answer="mock answer",
                sources=[],
            )

    return MockEngine(), recorded


def test_guide_ask_passes_facts(client: TestClient) -> None:
    """Spec 14.8: the guide ask route passes page facts to the engine."""
    mock_engine, recorded = _make_mock_engine()

    backends = client.app.state.backends
    client.app.state.backends = replace(backends, engine=mock_engine)

    try:
        answer = client.post(
            f"{API}/guide/ask",
            json={"question": "What is here?", "page": "/approvals"},
        ).json()

        assert answer["answer"] == "mock answer"
        assert len(recorded) == 1
        facts = recorded[0][1]
        assert facts is not None
        assert facts.name == "Approvals"
    finally:
        client.app.state.backends = backends


def test_extra_facts_in_body_does_not_reach_engine(client: TestClient) -> None:
    """A request body with an extra `facts` key never reaches the recorded facts."""
    mock_engine, recorded = _make_mock_engine()

    backends = client.app.state.backends
    client.app.state.backends = replace(backends, engine=mock_engine)

    try:
        answer = client.post(
            f"{API}/guide/ask",
            json={
                "question": "What is here?",
                "page": "/approvals",
                "facts": {"name": "fake"},
            },
        )

        # The server computes its own facts; the client's `facts` key is ignored.
        # Accept both 200 (facts ignored) and 422 (extra key rejected).
        if answer.status_code == 200:
            assert len(recorded) == 1
            facts = recorded[0][1]
            assert facts is not None
            assert facts.name == "Approvals"
        else:
            assert answer.status_code == 422
    finally:
        client.app.state.backends = backends


def test_facts_match_get_page(client: TestClient) -> None:
    """The same page gives equal facts from GET /guide/page and in the recorded call."""
    mock_engine, recorded = _make_mock_engine()

    backends = client.app.state.backends
    client.app.state.backends = replace(backends, engine=mock_engine)

    try:
        facts_get = client.get(f"{API}/guide/page?path=/approvals").json()

        answer = client.post(
            f"{API}/guide/ask",
            json={"question": "What is here?", "page": "/approvals"},
        )
        assert answer.status_code == 200

        assert len(recorded) == 1
        facts_asked = recorded[0][1]
        assert facts_asked is not None

        assert facts_asked.model_dump() == facts_get
    finally:
        client.app.state.backends = backends


def test_without_replacement_mock_answers_200(client: TestClient) -> None:
    """Without the replacement, the mock still answers with 200."""
    answer = client.post(
        f"{API}/guide/ask",
        json={"question": "What is this?", "page": "/approvals"},
    )

    assert answer.status_code == 200
    assert answer.json()["answer"]
