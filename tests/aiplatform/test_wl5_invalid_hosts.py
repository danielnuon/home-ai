"""Tests for rejecting malformed result links without losing valid neighbors."""

from aiplatform.web_lookup.search import parse_results, safe_url


class TestSafeUrlMalformed:
    """safe_url returns None for malformed URLs."""

    def test_unclosed_ipv6_bracket(self):
        """An unclosed IPv6 bracket is rejected."""
        assert safe_url("https://[example.org/path") is None

    def test_nonnumeric_port(self):
        """A port with nonnumeric characters is rejected."""
        assert safe_url("https://example.org:abc/path") is None

    def test_port_65536(self):
        """Port 65536 is rejected."""
        assert safe_url("https://example.org:65536/path") is None

    def test_empty_port(self):
        """An empty port is rejected."""
        assert safe_url("https://example.org:/path") is None

    def test_port_with_many_digits(self):
        """A port with many digits is rejected."""
        assert safe_url("https://example.org:12345678901234567890/path") is None


class TestSafeUrlValid:
    """safe_url returns the URL for valid inputs."""

    def test_valid_url(self):
        """A valid https URL is accepted."""
        result = safe_url("https://example.org/a:2?x=4")
        assert result == "https://example.org/a:2?x=4"


class TestParseResultsMalformedMixed:
    """parse_results filters malformed URLs but keeps valid pages."""

    def test_malformed_url_before_valid_page(self):
        """A malformed URL preceding a valid page does not remove the valid page."""
        malformed_url = "https://example.org:65536/path"
        valid_url = "https://example.org/a:2?x=4"
        data = {
            "results": [
                {
                    "title": "Bad Title",
                    "content": "Bad content",
                    "url": malformed_url,
                },
                {
                    "title": "Good Title",
                    "content": "Good content",
                    "url": valid_url,
                },
            ]
        }
        pages = parse_results(data)
        assert len(pages) == 1
        assert pages[0].url == valid_url
        assert pages[0].title == "Good Title"
        assert pages[0].text == "Good content"

    def test_malformed_urls_mixed_with_valid_page(self):
        """Multiple malformed URLs mixed with one valid page keeps only the valid page."""
        malformed_urls = [
            "https://[example.org/path",
            "https://example.org:abc/path",
            "https://example.org:65536/path",
            "https://example.org:/path",
            "https://example.org:12345678901234567890/path",
        ]
        valid_url = "https://example.org/a:2?x=4"
        results = []
        for mal_url in malformed_urls:
            results.append(
                {
                    "title": "Bad",
                    "content": "Bad",
                    "url": mal_url,
                }
            )
        results.append(
            {
                "title": "Good Title",
                "content": "Good content",
                "url": valid_url,
            }
        )
        data = {"results": results}
        pages = parse_results(data)
        assert len(pages) == 1
        assert pages[0].url == valid_url
        assert pages[0].title == "Good Title"
        assert pages[0].text == "Good content"

    def test_valid_page_precedes_malformed_urls(self):
        """A valid page preceding malformed URLs is preserved exactly."""
        valid_url = "https://example.org/a:2?x=4"
        malformed_url = "https://example.org:65536/path"
        data = {
            "results": [
                {
                    "title": "Good Title",
                    "content": "Good content",
                    "url": valid_url,
                },
                {
                    "title": "Bad Title",
                    "content": "Bad content",
                    "url": malformed_url,
                },
            ]
        }
        pages = parse_results(data)
        assert len(pages) == 1
        assert pages[0].url == valid_url
        assert pages[0].title == "Good Title"
        assert pages[0].text == "Good content"
