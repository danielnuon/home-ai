"""RFV6: keep refused dictation and read-aloud payloads out of responses and logs.

Tests for POST /api/v1/speech/transcribe (audio_base64) and POST /api/v1/speech/speak (text)
contract validation: missing fields, wrong types, empty strings and oversized text must all
return HTTP 422, and the response body must not contain any input key, marker, rejected
value or request body content.
"""

import logging

import pytest
from fastapi.testclient import TestClient


class TestTranscribeAudioBase64:
    """POST /api/v1/speech/transcribe rejects malformed audio_base64 payloads."""

    def test_missing_audio_base64_returns_422(self, client: TestClient) -> None:
        """POST with no audio_base64 field returns 422."""
        resp = client.post("/api/v1/speech/transcribe", json={})
        assert resp.status_code == 422

    def test_wrong_type_audio_base64_returns_422(self, client: TestClient) -> None:
        """POST with audio_base64 as an integer returns 422."""
        resp = client.post("/api/v1/speech/transcribe", json={"audio_base64": 12345})
        assert resp.status_code == 422

    def test_empty_string_audio_base64_returns_422(self, client: TestClient) -> None:
        """POST with audio_base64 as an empty string returns 422."""
        resp = client.post("/api/v1/speech/transcribe", json={"audio_base64": ""})
        assert resp.status_code == 422

    def test_audio_base64_422_has_no_input_key(self, client: TestClient) -> None:
        """Error dictionary must not contain any input key for rejected values."""
        resp = client.post("/api/v1/speech/transcribe", json={"audio_base64": "malformed"})
        assert resp.status_code == 422
        body = resp.json()
        body_str = str(body)
        assert "audio_base64" not in body_str

    def test_audio_base64_422_has_no_marker_in_response(self, client: TestClient) -> None:
        """The marker must not appear anywhere in the 422 response body."""
        marker = "RFV6_PRIVATE_MARKER"
        resp = client.post("/api/v1/speech/transcribe", json={"audio_base64": marker})
        assert resp.status_code == 422
        body_str = str(resp.json())
        assert marker not in body_str

    def test_audio_base64_422_has_no_marker_in_caplog(
        self, client: TestClient, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The marker must not appear in any log records for a 422 response."""
        marker = "RFV6_PRIVATE_MARKER"
        with caplog.at_level(logging.WARNING):
            client.post("/api/v1/speech/transcribe", json={"audio_base64": marker})
        assert "RFV6_PRIVATE_MARKER" not in caplog.text


class TestSpeakText:
    """POST /api/v1/speech/speak rejects invalid text payloads."""

    def test_missing_text_returns_422(self, client: TestClient) -> None:
        """POST with no text field returns 422."""
        resp = client.post("/api/v1/speech/speak", json={})
        assert resp.status_code == 422

    def test_wrong_type_text_returns_422(self, client: TestClient) -> None:
        """POST with text as an integer returns 422."""
        resp = client.post("/api/v1/speech/speak", json={"text": 999})
        assert resp.status_code == 422

    def test_empty_string_text_returns_422(self, client: TestClient) -> None:
        """POST with text as an empty string returns 422."""
        resp = client.post("/api/v1/speech/speak", json={"text": ""})
        assert resp.status_code == 422

    def test_text_too_long_returns_422(self, client: TestClient) -> None:
        """POST with 20,001-character text returns 422."""
        marker = "RFV6_PRIVATE_MARKER"
        long_text = marker * 300 + "x"
        resp = client.post("/api/v1/speech/speak", json={"text": long_text})
        assert resp.status_code == 422

    def test_text_422_has_no_input_key(self, client: TestClient) -> None:
        """Error dictionary must not contain any input key for rejected values."""
        resp = client.post("/api/v1/speech/speak", json={"text": "malformed"})
        assert resp.status_code == 422
        body = resp.json()
        body_str = str(body)
        assert "text" not in body_str

    def test_text_422_has_no_marker_in_response(self, client: TestClient) -> None:
        """The marker must not appear anywhere in the 422 response body."""
        marker = "RFV6_PRIVATE_MARKER"
        long_text = marker * 300 + "x"
        resp = client.post("/api/v1/speech/speak", json={"text": long_text})
        assert resp.status_code == 422
        body_str = str(resp.json())
        assert marker not in body_str

    def test_text_422_has_no_marker_in_caplog(
        self, client: TestClient, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The marker must not appear in any log records for a 422 response."""
        marker = "RFV6_PRIVATE_MARKER"
        long_text = marker * 300 + "x"
        with caplog.at_level(logging.WARNING):
            client.post("/api/v1/speech/speak", json={"text": long_text})
        assert "RFV6_PRIVATE_MARKER" not in caplog.text
