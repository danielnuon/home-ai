"""Tests for safe_url dropping numeric and encoded hosts at the web boundary."""

import pytest

from aiplatform.web_lookup.search import safe_url


class TestNumericAndEncodedHostsYieldNone:
    """Each synthetic authority form must yield None from safe_url."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://127.1/path",
            "https://127.0.0.1./path",
            "https://0x7f.0.0.1/path",
            "https://127.0.1/path",
            "https://%31%32%37.0.0.1/path",
            "https://..example/path",
            "https://.example/path",
            "https://user@site.example/path",
        ],
    )
    def test_numeric_and_encoded_hosts_return_none(self, url: str) -> None:
        """A numeric, encoded, malformed, or user-prefixed host yields None."""
        assert safe_url(url) is None


class TestValidHttpsUrlsRetained:
    """Valid HTTPS URLs must be retained unchanged by safe_url."""

    @pytest.mark.parametrize(
        "url",
        [
            "https://news2.example/a,b?x=%20&y=1#part",
            "https://host2.example/path",
            "https://sub.domain.example/path",
        ],
    )
    def test_valid_https_url_retained(self, url: str) -> None:
        """A normal domain with valid structure is returned unchanged."""
        assert safe_url(url) == url
