"""Tests for ProxyFetch through the egress proxy (task wl6)."""

import base64
import json
from unittest.mock import MagicMock, patch

import pytest

from aiplatform.web_lookup.transport import FetchError, ProxyFetch


class FakeResponse:
    """A fake HTTP response for testing."""

    def __init__(
        self,
        status: int = 200,
        body: bytes = b'{"ok": true}',
        read_chunks: list[bytes] | None = None,
    ) -> None:
        """Initialize a fake response.

        Args:
            status: The HTTP status code.
            body: The response body bytes.
            read_chunks: Chunks to return on read() calls.
        """
        self.status = status
        self._body = body
        self._read_chunks = read_chunks if read_chunks is not None else [body]
        self._read_index = 0
        self._read_offset = 0
        self._closed = False

    def read(self, amt: int = -1) -> bytes:
        """Return the next chunk of the response body.

        Args:
            amt: Maximum bytes to return.

        Returns:
            The next chunk of data.
        """
        if self._read_index >= len(self._read_chunks):
            return b""
        chunk = self._read_chunks[self._read_index]
        if self._read_offset >= len(chunk):
            self._read_index += 1
            self._read_offset = 0
            if self._read_index >= len(self._read_chunks):
                return b""
            chunk = self._read_chunks[self._read_index]
        if amt > 0:
            available = len(chunk) - self._read_offset
            to_read = min(amt, available)
            result = chunk[self._read_offset : self._read_offset + to_read]
            self._read_offset += to_read
            return result
        result = chunk[self._read_offset :]
        self._read_index += 1
        self._read_offset = 0
        return result

    def read1(self, amt: int = -1) -> bytes:
        """Return the next chunk of the response body (read1 variant)."""
        return self.read(amt)

    def getheader(self, name: str, default: str | None = None) -> str | None:
        """Return a response header value."""
        return default

    def close(self) -> None:
        """Close the fake response."""
        self._closed = True


class FakeHTTPSConnection:
    """A fake HTTPSConnection that records calls."""

    def __init__(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        context: object | None = None,
    ) -> None:
        """Initialize a fake connection.

        Args:
            host: The proxy host.
            port: The proxy port.
            timeout: The connection timeout.
            context: The SSL context.
        """
        self.host = host
        self.port = port
        self.timeout = timeout
        self.context = context
        self.tunnel_host: str | None = None
        self.tunnel_port: int | None = None
        self.tunnel_headers: dict[str, str] | None = None
        self.request_method: str | None = None
        self.request_path: str | None = None
        self.request_body: bytes | None = None
        self.request_headers: dict[str, str] | None = None
        self._response: FakeResponse | None = None

    def set_tunnel(
        self,
        host: str,
        port: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Set the tunnel target and headers.

        Args:
            host: The tunnel host.
            port: The tunnel port.
            headers: Extra tunnel headers.
        """
        self.tunnel_host = host
        self.tunnel_port = port
        self.tunnel_headers = headers

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Record an HTTP request.

        Args:
            method: The HTTP method.
            path: The request path.
            body: The request body.
            headers: The request headers.
        """
        self.request_method = method
        self.request_path = path
        self.request_body = body
        self.request_headers = dict(headers) if headers else None

    def getresponse(self) -> FakeResponse:
        """Return the fake response."""
        assert self._response is not None
        return self._response

    def close(self) -> None:
        """Close the fake connection."""
        if self._response is not None:
            self._response.close()


def _make_fetch(**kwargs: object) -> ProxyFetch:
    """Create a ProxyFetch with defaults overridden.

    Args:
        **kwargs: Override ProxyFetch fields.

    Returns:
        A ProxyFetch instance.
    """
    return ProxyFetch(**kwargs)  # type: ignore[arg-type]


def _make_token_resp(ok: bool = True, token: str = "tok123") -> dict:
    """Create a token response dict.

    Args:
        ok: Whether the token was issued.
        token: The token value.

    Returns:
        A token response dict.
    """
    return {"ok": ok, "token": token} if ok else {"ok": False}


class TestGetRequest:
    """A GET request through the proxy."""

    def test_get_sends_correct_request(self) -> None:
        """Verify a GET request uses the proxy and sends correct headers."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"result": 42}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            result = fetch("example.com", "/api/data")

        assert result == {"result": 42}

        # Token was issued with correct params
        mock_call.assert_any_call(
            fetch.control,
            {
                "op": "issue",
                "profile": "lookup",
                "task": "web-lookup",
                "ttl_seconds": 60,
            },
        )

        # Connection made to proxy, not host
        assert conn.host == "127.0.0.1"
        assert conn.port == 8405

        # set_tunnel called with host, 443, and Proxy-Authorization
        assert conn.tunnel_host == "example.com"
        assert conn.tunnel_port == 443
        auth_header = conn.tunnel_headers["Proxy-Authorization"]
        assert auth_header.startswith("Basic ")
        encoded = auth_header[6:]
        decoded = base64.b64decode(encoded).decode()
        assert decoded == "tok123:x"

        # GET request, no body, no Content-Type
        assert conn.request_method == "GET"
        assert conn.request_path == "/api/data"
        assert conn.request_body is None
        assert "Content-Type" not in conn.request_headers

        # Headers sent
        assert conn.request_headers["Accept"] == "application/json"
        assert conn.request_headers["Accept-Encoding"] == "identity"
        assert conn.request_headers["User-Agent"] == "home-ai"

        # Token revoked
        mock_call.assert_any_call(fetch.control, {"op": "revoke", "token": "tok123"})


class TestPostRequest:
    """A POST request through the proxy."""

    def test_post_sends_body_and_content_type(self) -> None:
        """Verify a POST request sends the body and Content-Type header."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"result": "ok"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            result = fetch("example.com", "/api/submit", body={"key": "val"})

        assert result == {"result": "ok"}

        # POST with body and Content-Type
        assert conn.request_method == "POST"
        assert conn.request_body == json.dumps({"key": "val"}).encode()
        assert conn.request_headers["Content-Type"] == "application/json"

        # Token revoked
        mock_call.assert_any_call(fetch.control, {"op": "revoke", "token": "tok123"})


class TestExtraHeaders:
    """Extra headers are passed through."""

    def test_extra_headers_added(self) -> None:
        """Verify extra headers are merged with default headers."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api", headers={"X-Custom": "value"})

        assert conn.request_headers["X-Custom"] == "value"
        assert conn.request_headers["Accept"] == "application/json"
        assert conn.request_headers["Accept-Encoding"] == "identity"
        assert conn.request_headers["User-Agent"] == "home-ai"


class TestErrorStatuses:
    """Non-200 status codes raise FetchError."""

    @pytest.mark.parametrize("status", [301, 429, 500])
    def test_error_status_raises(self, status: int) -> None:
        """Verify non-200 status codes raise FetchError with correct status."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=status, body=b'{"error": "fail"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.status == status
            assert exc_info.value.args[0] == "the site answered with an error"
            assert exc_info.value.__cause__ is None

            # Token revoked
            mock_call.assert_any_call(fetch.control, {"op": "revoke", "token": "tok123"})

    def test_301_has_location_but_not_followed(self) -> None:
        """Verify a 301 redirect is not followed."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=301, body=b'{"Location": "http://new"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/old")

            assert exc_info.value.status == 301


class TestMaxBytes:
    """MAX_BYTES boundary."""

    def test_max_bytes_passes(self) -> None:
        """Verify a response at exactly MAX_BYTES passes."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        # Exactly MAX_BYTES: prefix(10) + x(2097140) + suffix(2) = 2097152
        body = b'{"data": "' + b"x" * 2097140 + b'"}'
        assert len(body) == 2 * 1024 * 1024
        conn._response = FakeResponse(body=body)

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            result = fetch("example.com", "/api")
            assert result is not None

    def test_one_byte_over_max_raises(self) -> None:
        """Verify a response one byte over MAX_BYTES raises FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        # MAX_BYTES + 1: prefix(10) + x(2097141) + suffix(2) = 2097153
        body = b'{"data": "' + b"x" * 2097141 + b'"}'
        assert len(body) == 2 * 1024 * 1024 + 1
        conn._response = FakeResponse(body=body)

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the answer was too long"
            assert exc_info.value.__cause__ is None


class TestDeadline:
    """DEADLINE_S timeout."""

    def test_too_long_raises(self) -> None:
        """Verify exceeding DEADLINE_S raises FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        current_time = [0.0]

        def fake_monotonic() -> float:
            """Return increasing time to simulate deadline expiry."""
            current_time[0] += 10.0
            return current_time[0]

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
            patch("aiplatform.web_lookup.transport.time.monotonic", fake_monotonic),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site took too long"
            assert exc_info.value.__cause__ is None


class TestRefusedToken:
    """Refused token raises FetchError, no connection made."""

    def test_refused_token_no_connection(self) -> None:
        """Verify a refused token prevents any connection."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
            ) as mock_conn,
        ):
            mock_call.return_value = _make_token_resp(ok=False)
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the web proxy refused"
            assert exc_info.value.__cause__ is None
            mock_conn.assert_not_called()


class TestOSErrorPaths:
    """OSError from various sources raises 'the site can't be reached'."""

    def test_oserror_from_token_call(self) -> None:
        """Verify OSError from ipc.call raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
            ) as mock_conn,
        ):
            mock_call.side_effect = OSError("connection refused")
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"
            assert exc_info.value.__cause__ is None
            mock_conn.assert_not_called()

    def test_oserror_from_connection(self) -> None:
        """Verify OSError from HTTPSConnection raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
            ) as mock_conn,
        ):
            mock_call.return_value = _make_token_resp()
            mock_conn.side_effect = OSError("connection refused")
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"
            assert exc_info.value.__cause__ is None

    def test_incomplete_read_raises(self) -> None:
        """Verify http.client.IncompleteRead raises FetchError."""
        import http.client

        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            # Make read raise IncompleteRead
            conn._response.read = MagicMock(
                side_effect=http.client.IncompleteRead(b'{"ok": true}', 10)
            )

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"
            assert exc_info.value.__cause__ is None


class TestInvalidResponse:
    """Non-JSON or non-UTF-8 responses raise 'the answer could not be read'."""

    def test_non_utf8_raises(self) -> None:
        """Verify non-UTF-8 bytes raise FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b"\xff\xfe")

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the answer could not be read"
            assert exc_info.value.__cause__ is None

    def test_invalid_json_raises(self) -> None:
        """Verify invalid JSON raises FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b"not json")

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the answer could not be read"
            assert exc_info.value.__cause__ is None


class TestRevokeAndClose:
    """Token is revoked and connection closed on every path."""

    def test_revoke_on_success(self) -> None:
        """Verify token is revoked on successful request."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api")

            # Check revoke was called
            revoke_calls = [c for c in mock_call.call_args_list if c[0][1].get("op") == "revoke"]
            assert len(revoke_calls) == 1
            assert revoke_calls[0][0][1] == {"op": "revoke", "token": "tok123"}

    def test_revoke_on_error(self) -> None:
        """Verify token is revoked on error path."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=500, body=b'{"error": "fail"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError):
                fetch("example.com", "/api")

            revoke_calls = [c for c in mock_call.call_args_list if c[0][1].get("op") == "revoke"]
            assert len(revoke_calls) == 1

    def test_oserror_from_revoke_ignored(self) -> None:
        """Verify OSError from revoke is silently ignored."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.side_effect = [
                _make_token_resp(),  # issue
                OSError("revoke failed"),  # revoke
            ]
            fetch = _make_fetch()
            result = fetch("example.com", "/api")
            assert result == {"ok": True}


class TestErrorMessages:
    """Error messages must not contain path, host, or body."""

    def test_error_no_sensitive_data_post(self) -> None:
        """Verify POST error messages do not leak sensitive data."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=500, body=b'{"error": "fail"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api/data", body={"key": "val"})

            msg = exc_info.value.args[0]
            assert "example.com" not in msg
            assert "/api/data" not in msg
            assert "key" not in msg
            assert "val" not in msg

    def test_error_no_sensitive_data_get(self) -> None:
        """Verify GET error messages do not leak sensitive data."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=500, body=b'{"error": "fail"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api/data")

            msg = exc_info.value.args[0]
            assert "example.com" not in msg
            assert "/api/data" not in msg


class TestDeadlineBeforeGetresponse:
    """Deadline is checked before getresponse returns."""

    def test_deadline_expires_before_getresponse(self) -> None:
        """Verify deadline check happens after set_tunnel but before getresponse."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        current_time = [100.0]

        def fake_monotonic() -> float:
            """Return increasing time to simulate deadline expiry."""
            current_time[0] += 25.0
            return current_time[0]

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
            patch("aiplatform.web_lookup.transport.time.monotonic", fake_monotonic),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site took too long"


class TestTokenRevokedOnHTTPSConnectionFailure:
    """Token is revoked when HTTPSConnection constructor fails."""

    def test_oserror_from_https_connection_revokes_token(self) -> None:
        """Verify token is revoked when HTTPSConnection raises OSError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                side_effect=OSError("connection refused"),
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"
            # Token should still be revoked
            mock_call.assert_any_call(fetch.control, {"op": "revoke", "token": "tok123"})

    def test_valueerror_from_set_tunnel_revokes_token(self) -> None:
        """Verify token is revoked when set_tunnel raises ValueError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')
        conn.set_tunnel = MagicMock(side_effect=ValueError("bad tunnel"))

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"
            # Token should still be revoked
            mock_call.assert_any_call(fetch.control, {"op": "revoke", "token": "tok123"})


class TestTokenRespKeyError:
    """KeyError from token_resp without 'token' raises FetchError."""

    def test_token_resp_no_token_key_raises(self) -> None:
        """Verify missing 'token' key in ok response raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=FakeHTTPSConnection("127.0.0.1", 8405),
            ),
        ):
            mock_call.return_value = {"ok": True}
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the web proxy refused"


class TestTokenRespNullValue:
    """Null, non-string, and empty token values raise FetchError."""

    def test_null_token_raises(self) -> None:
        """Verify null token in ok response raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=FakeHTTPSConnection("127.0.0.1", 8405),
            ),
        ):
            mock_call.return_value = {"ok": True, "token": None}
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the web proxy refused"

    def test_int_token_raises(self) -> None:
        """Verify integer token in ok response raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=FakeHTTPSConnection("127.0.0.1", 8405),
            ),
        ):
            mock_call.return_value = {"ok": True, "token": 5}
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the web proxy refused"

    def test_empty_token_raises(self) -> None:
        """Verify empty string token in ok response raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=FakeHTTPSConnection("127.0.0.1", 8405),
            ),
        ):
            mock_call.return_value = {"ok": True, "token": ""}
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the web proxy refused"


class TestTokenRespValueError:
    """ValueError from ipc.call raises FetchError."""

    def test_value_error_from_ipc_call_raises(self) -> None:
        """Verify ValueError from ipc.call raises FetchError."""
        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=FakeHTTPSConnection("127.0.0.1", 8405),
            ),
        ):
            mock_call.side_effect = ValueError("parse error")
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site can't be reached"


class TestReadDeadlineBetweenPieces:
    """Deadline check between read1 pieces."""

    def test_deadline_between_read1_pieces(self) -> None:
        """Verify deadline expiry between read1 chunks raises FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(read_chunks=[b"first", b"second"])

        current_time = [0.0]

        def fake_monotonic() -> float:
            """Return increasing time to simulate deadline expiry."""
            current_time[0] += 15.0
            return current_time[0]

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
            patch("aiplatform.web_lookup.transport.time.monotonic", fake_monotonic),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the site took too long"


class TestRecursionErrorFromJson:
    """RecursionError from json.loads raises FetchError."""

    def test_long_nested_json_raises(self) -> None:
        """Verify extremely long nested JSON raises FetchError."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b"[" * 200000)

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError) as exc_info:
                fetch("example.com", "/api")

            assert exc_info.value.args[0] == "the answer could not be read"


class TestHttpsConnectionArgs:
    """HTTPSConnection is called with correct arguments."""

    def test_https_connection_args_get(self) -> None:
        """Verify HTTPSConnection receives correct host, port, timeout, context."""
        recorded_args: dict[str, object] = {}

        def capture_https_connection(
            host: str,
            port: int,
            timeout: float | None = None,
            context: object | None = None,
        ) -> FakeHTTPSConnection:
            """Capture HTTPSConnection arguments."""
            recorded_args["host"] = host
            recorded_args["port"] = port
            recorded_args["timeout"] = timeout
            recorded_args["context"] = context
            conn = FakeHTTPSConnection(host, port, timeout, context)
            conn._response = FakeResponse(body=b'{"ok": true}')
            return conn

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                side_effect=capture_https_connection,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch(proxy_host="10.0.0.1", proxy_port=9000)
            fetch("example.com", "/api")

            assert recorded_args["host"] == "10.0.0.1"
            assert recorded_args["port"] == 9000
            assert recorded_args["timeout"] == 10.0
            assert recorded_args["context"] is not None

    def test_https_connection_args_with_proxy(self) -> None:
        """Verify HTTPSConnection receives correct args when HTTPS_PROXY is set."""
        import os

        recorded_args: dict[str, object] = {}

        def capture_https_connection(
            host: str,
            port: int,
            timeout: float | None = None,
            context: object | None = None,
        ) -> FakeHTTPSConnection:
            """Capture HTTPSConnection arguments."""
            recorded_args["host"] = host
            recorded_args["port"] = port
            recorded_args["timeout"] = timeout
            recorded_args["context"] = context
            conn = FakeHTTPSConnection(host, port, timeout, context)
            conn._response = FakeResponse(body=b'{"ok": true}')
            return conn

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy:8080"}),
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                side_effect=capture_https_connection,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api")

            assert recorded_args["host"] == "127.0.0.1"
            assert recorded_args["port"] == 8405
            assert recorded_args["timeout"] == 10.0


class TestCloseCalledOnEveryPath:
    """close() is called on the response on every path."""

    def test_close_on_success(self) -> None:
        """Verify response close is called on success."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api")

            assert conn._response._closed is True

    def test_close_on_error(self) -> None:
        """Verify response close is called on error."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(status=500, body=b'{"error": "fail"}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError):
                fetch("example.com", "/api")

            assert conn._response._closed is True

    def test_close_on_non_json(self) -> None:
        """Verify response close is called on non-JSON response."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b"not json")

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()

            with pytest.raises(FetchError):
                fetch("example.com", "/api")

            assert conn._response._closed is True


class TestRequestHeadersExact:
    """Verify exact header names sent for GET and POST."""

    def test_get_headers_exact(self) -> None:
        """Verify exact header set for GET request."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api")

            assert set(conn.request_headers.keys()) == {
                "Accept",
                "Accept-Encoding",
                "User-Agent",
            }

    def test_post_headers_exact(self) -> None:
        """Verify exact header set for POST request."""
        conn = FakeHTTPSConnection("127.0.0.1", 8405)
        conn._response = FakeResponse(body=b'{"ok": true}')

        with (
            patch("aiplatform.web_lookup.transport.ipc.call") as mock_call,
            patch(
                "aiplatform.web_lookup.transport.http.client.HTTPSConnection",
                return_value=conn,
            ),
        ):
            mock_call.return_value = _make_token_resp()
            fetch = _make_fetch()
            fetch("example.com", "/api", body={"key": "val"})

            assert set(conn.request_headers.keys()) == {
                "Accept",
                "Accept-Encoding",
                "User-Agent",
                "Content-Type",
            }
