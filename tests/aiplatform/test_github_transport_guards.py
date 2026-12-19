"""Keep the integrator on one HTTPS origin and prevent credential or response leaks."""

import io
import json
import subprocess
import urllib.error
import urllib.request
from unittest.mock import Mock

import pytest

from tests.aiplatform.test_factory_github_pr import API_ROOT, GitHub, GitHubError, ghc

_URL = f"{API_ROOT}/repos/owner/repo/pulls"


@pytest.mark.parametrize(
    "url",
    [
        "http://api.github.com/repos/a/b",
        "https://api.github.com.other.test/repos/a/b",
        "https://api.github.com@other.test/repos/a/b",
        "https://api.github.com:443/repos/a/b",
        API_ROOT + "/other",
        _URL + "/../invalid",
        _URL + "#fragment",
        _URL + "\r\ntrailer",
        _URL + "\\sub",
        _URL + "\x00",
    ],
)
def test_only_api_requests_reach_opener(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A host-looking prefix, alternate scheme or control byte is not a valid request."""
    create = Mock(side_effect=AssertionError)
    monkeypatch.setattr(urllib.request, "build_opener", create)
    with pytest.raises(ValueError):
        ghc.urllib_transport("GET", url, None, {})
    create.assert_not_called()


def test_api_request_uses_json_and_redirect_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    """A redirect never forwards credentials and an ordinary call decodes bounded JSON."""
    create = Mock()
    monkeypatch.setattr(urllib.request, "build_opener", create)
    opener = create.return_value
    response = io.BytesIO(b'{"number":17}')
    response.status = 201
    opener.open.return_value = response
    auth = {"Authorization": "Bearer placeholder"}
    args = {"head": "local/test"}
    assert ghc.urllib_transport("POST", _URL, args, auth) == (201, {"number": 17})
    (handler,) = create.call_args.args
    assert isinstance(handler, urllib.request.HTTPRedirectHandler)
    (request,) = opener.open.call_args.args
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == "Bearer placeholder"
    assert request.get_header("Content-type") == "application/json"
    assert request.full_url == _URL
    assert json.loads(request.data) == args
    assert opener.open.call_args.kwargs == {"timeout": 30}
    assert handler.redirect_request(request, None, 302, "moved", {}, "https://other.test") is None
    assert response.closed


def test_transport_error_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    """Server failures give their status only, and network failures stay private."""
    create = Mock()
    monkeypatch.setattr(urllib.request, "build_opener", create)
    opener = create.return_value
    body = io.BytesIO(b"sentinel reply")
    opener.open.side_effect = urllib.error.HTTPError(_URL, 403, "sentinel", {}, body)
    assert ghc.urllib_transport("GET", _URL, None, {}) == (403, None)
    assert body.closed
    opener.open.side_effect = OSError("sentinel")
    with pytest.raises(OSError, match="GitHub request failed") as err:
        ghc.urllib_transport("GET", _URL, None, {})
    assert "sentinel" not in str(err.value)
    request = opener.open.call_args.args[0]
    assert request.data is None
    assert not request.has_header("Content-type")


def test_truncated_or_giant_responses_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid replies have no effect on the state of the integrator."""
    assert ghc._response(b"") is None
    assert ghc._MAX_BYTES == 8 * 1024 * 1024
    monkeypatch.setattr(ghc, "_MAX_BYTES", 2)
    assert ghc._response(b"{}") == {}
    with pytest.raises(OSError, match="oversized"):
        ghc._response(b"{} ")
    with pytest.raises(OSError, match="invalid GitHub JSON"):
        ghc._response(b"{")


def test_token_lookup_uses_one_keychain_item(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the service name only, never via a shell, and accept one printable token."""
    run = Mock(return_value=subprocess.CompletedProcess([], 0, b"key-value\r\n"))
    monkeypatch.setattr(subprocess, "run", run)
    assert ghc.token_from_keychain() == "key-value"
    run.assert_called_once_with(
        ["/usr/bin/security", "find-generic-password", "-s", ghc.KEYCHAIN_SERVICE, "-w"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=False,
    )


@pytest.mark.parametrize(
    "status,stdout", [(1, b"sentinel"), (0, b""), (0, b"bad key"), (0, b"x\ny"), (0, b"\xff")]
)
def test_keychain_failure_is_generic(
    status: int, stdout: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither a failed lookup nor bad output leaks into an error."""
    run = Mock(return_value=subprocess.CompletedProcess([], status, stdout))
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(OSError, match=r"^GitHub token unavailable$"):
        ghc.token_from_keychain()
    run.side_effect = subprocess.TimeoutExpired("sentinel", 10)
    with pytest.raises(OSError, match=r"^GitHub keychain lookup failed$"):
        ghc.token_from_keychain()


@pytest.mark.parametrize(
    "repo,token", [("a/b/c", "x"), ("a/..", "x"), ("a/b?", "x"), ("a/b", "x\ny"), ("a/b", "")]
)
def test_bad_client_arguments_never_open_a_socket(repo: str, token: str) -> None:
    """Neither repository traversal nor a second header may reach the transport."""
    with pytest.raises(ValueError):
        GitHub(repo, token, Mock(side_effect=AssertionError))


def test_echo_in_error_path_is_redacted() -> None:
    """An accidentally repeated credential is also filtered from an error path."""
    gh = GitHub("a/b", "sentinel", Mock(return_value=(500, {"private": "detail"})))
    with pytest.raises(GitHubError) as err:
        gh.open_pr("local/sentinel&base=test", "title", "body")
    assert (
        str(err.value)
        == "GET /repos/a/b/pulls?state=open&head=a:local/[redacted]%26base%3Dtest 500"
    )


def test_put_response_stops_at_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read at most one byte past the cap even when a response offers much more."""
    monkeypatch.setattr(ghc, "_MAX_BYTES", 3)
    opener = Mock()
    monkeypatch.setattr(urllib.request, "build_opener", Mock(return_value=opener))
    stream = io.BytesIO(b"{}" + b" " * 1000)
    stream.status = 200
    read = Mock(wraps=stream.read)
    stream.read = read
    opener.open.return_value = stream
    with pytest.raises(OSError, match="oversized"):
        ghc.urllib_transport("PUT", _URL + "/2/merge", {"sha": "f" * 40}, {})
    read.assert_called_once_with(4)
    assert stream.closed
