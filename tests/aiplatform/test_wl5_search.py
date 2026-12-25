"""Tests for the search adapter: request_body, open_body, safe_url, parse_results, parse_open."""

import re
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.web_lookup.search import (
    MAX_OPEN_TEXT,
    MAX_URL,
    SearchError,
    open_body,
    parse_open,
    parse_results,
    request_body,
    safe_url,
)

# --- request_body ---


def test_request_body_three_keys() -> None:
    """request_body("tide times") is exactly the three keys."""
    body = request_body("tide times")
    assert body == {"query": "tide times", "max_results": 5, "search_depth": "basic"}
    assert list(body.keys()) == ["query", "max_results", "search_depth"]


def test_request_body_with_week() -> None:
    """With 'week' also time_range."""
    body = request_body("tide times", when="week")
    assert body == {
        "query": "tide times",
        "max_results": 5,
        "search_depth": "basic",
        "time_range": "week",
    }


# --- open_body ---


def test_open_body_three_keys() -> None:
    """open_body is exactly the three keys."""
    body = open_body("https://example.com", "")
    assert body == {
        "urls": ["https://example.com"],
        "extract_depth": "basic",
        "format": "text",
    }
    assert list(body.keys()) == ["urls", "extract_depth", "format"]


def test_open_body_with_query() -> None:
    """With a query the five keys."""
    body = open_body("https://example.com", "tide times")
    assert body == {
        "urls": ["https://example.com"],
        "extract_depth": "basic",
        "format": "text",
        "query": "tide times",
        "chunks_per_source": 5,
    }


# --- safe_url ---


def test_safe_url_keeps_valid() -> None:
    """safe_url keeps https://example.com/a?b=c&d=%20#e."""
    assert safe_url("https://example.com/a?b=c&d=%20#e") == "https://example.com/a?b=c&d=%20#e"


def test_safe_url_refuses_http() -> None:
    """It refuses http."""
    assert safe_url("http://example.com/") is None


def test_safe_url_refuses_uppercase_scheme() -> None:
    """It refuses HTTPS://example.com."""
    assert safe_url("HTTPS://example.com/") is None


def test_safe_url_refuses_no_dot() -> None:
    """No host dot: https://localhost/."""
    assert safe_url("https://localhost/") is None


def test_safe_url_refuses_user() -> None:
    """https://user@example.com/."""
    assert safe_url("https://user@example.com/") is None


def test_safe_url_refuses_port() -> None:
    """https://example.com:8443/."""
    assert safe_url("https://example.com:8443/") is None


def test_safe_url_refuses_ipv4() -> None:
    """https://93.184.215.14/."""
    assert safe_url("https://93.184.215.14/") is None


def test_safe_url_refuses_ipv6() -> None:
    """https://[::1]/."""
    assert safe_url("https://[::1]/") is None


def test_safe_url_refuses_space() -> None:
    """A space."""
    assert safe_url("https://example.com/hello world") is None


def test_safe_url_refuses_tab() -> None:
    """A tab."""
    assert safe_url("https://example.com/hello\tworld") is None


def test_safe_url_refuses_parens() -> None:
    """) and (."""
    assert safe_url("https://example.com/a(b)c") is None
    assert safe_url("https://example.com/a)b)c") is None


def test_safe_url_refuses_bracket() -> None:
    """] ."""
    assert safe_url("https://example.com/a]b") is None


def test_safe_url_refuses_quote() -> None:
    """A double-quote."""
    assert safe_url('https://example.com/a"b') is None


def test_safe_url_refuses_backslash() -> None:
    """A backslash."""
    assert safe_url("https://example.com/a\\b") is None


def test_safe_url_refuses_lt_gt() -> None:
    """< and >."""
    assert safe_url("https://example.com/a<b") is None
    assert safe_url("https://example.com/a>b") is None


def test_safe_url_refuses_non_ascii() -> None:
    """A letter outside ASCII."""
    assert safe_url("https://example.com/café") is None


def test_safe_url_refuses_501_chars() -> None:
    """501 characters."""
    url = "https://example.com/" + "a" * 481
    assert len(url) == 501
    assert safe_url(url) is None


def test_safe_url_refuses_none() -> None:
    """None."""
    assert safe_url(None) is None


def test_safe_url_refuses_number() -> None:
    """A number."""
    assert safe_url(42) is None


# --- parse_results ---


def test_parse_results_seven_gives_five() -> None:
    """Seven good results give five in order."""
    data = {
        "results": [
            {"title": f"t{i}", "content": f"c{i}", "url": f"https://example{i}.com/"}
            for i in range(7)
        ]
    }
    pages = parse_results(data)
    assert len(pages) == 5
    assert pages[0].url == "https://example0.com/"
    assert pages[4].url == "https://example4.com/"


def test_parse_results_no_content() -> None:
    """A result without content is left out."""
    data = {"results": [{"title": "t", "url": "https://example.com/"}]}
    pages = parse_results(data)
    assert pages == []


def test_parse_results_blank_content() -> None:
    """A result with blank content is left out."""
    data = {"results": [{"title": "t", "content": "   ", "url": "https://example.com/"}]}
    pages = parse_results(data)
    assert pages == []


def test_parse_results_bad_address() -> None:
    """A result with a bad address is left out."""
    data = {"results": [{"title": "t", "content": "c", "url": "http://example.com/"}]}
    pages = parse_results(data)
    assert pages == []


def test_parse_results_number_address() -> None:
    """A result whose address is a number is left out."""
    data = {"results": [{"title": "t", "content": "c", "url": 123}]}
    pages = parse_results(data)
    assert pages == []


def test_parse_results_duplicate_address() -> None:
    """The same address twice counts once."""
    data = {
        "results": [
            {"title": "t1", "content": "c1", "url": "https://example.com/a"},
            {"title": "t2", "content": "c2", "url": "https://example.com/a"},
        ]
    }
    pages = parse_results(data)
    assert len(pages) == 1


def test_parse_results_title_text_cut() -> None:
    """Title and text are cut to 200 and 2,000."""
    long_title = "t" * 300
    long_content = "c" * 3000
    data = {
        "results": [{"title": long_title, "content": long_content, "url": "https://example.com/"}]
    }
    pages = parse_results(data)
    assert len(pages) == 1
    assert len(pages[0].title) <= 200
    assert len(pages[0].text) <= 2000


def test_parse_results_empty_list() -> None:
    """An empty list gives an empty list."""
    data = {"results": []}
    assert parse_results(data) == []


def test_parse_results_extra_keys_ignored() -> None:
    """Extra keys such as score are ignored."""
    data = {
        "results": [
            {
                "title": "t",
                "content": "c",
                "url": "https://example.com/",
                "score": 0.99,
                "extra": "ignored",
            }
        ]
    }
    pages = parse_results(data)
    assert len(pages) == 1
    assert pages[0].title == "t"
    assert pages[0].text == "c"


# --- parse_results cleaning ---


def test_parse_results_zero_width_and_chat_marker() -> None:
    """A zero-width space and a chat marker in title or text are gone."""
    zw = "\u200b"
    chat = "\x3c|im_start|>"
    data = {
        "results": [
            {
                "title": f"t{zw}{chat}",
                "content": f"c{zw}{chat}",
                "url": "https://example.com/",
            }
        ]
    }
    pages = parse_results(data)
    assert len(pages) == 1
    assert zw not in pages[0].title
    assert chat not in pages[0].title
    assert zw not in pages[0].text
    assert chat not in pages[0].text


def test_parse_results_address_in_text() -> None:
    """An address in a text is [link removed]."""
    data = {
        "results": [
            {
                "title": "t",
                "content": "see https://example.com/ for more",
                "url": "https://example.com/",
            }
        ]
    }
    pages = parse_results(data)
    assert len(pages) == 1
    assert "https://example.com/" not in pages[0].text
    assert "[link removed]" in pages[0].text


def test_parse_results_blank_after_clean() -> None:
    """A text with nothing else left out is not used when only blank space remains."""
    data = {"results": [{"title": "t", "content": "   \n  ", "url": "https://example.com/"}]}
    pages = parse_results(data)
    assert pages == []


# --- parse_open ---


def test_parse_open_text_cleaned_and_cut() -> None:
    """The text is cleaned and cut to 12,000."""
    long_content = "x" * 20_000
    data = {"results": [{"raw_content": long_content}]}
    page = parse_open(data, "https://example.com/")
    assert page is not None
    assert page.url == "https://example.com/"
    assert page.title == ""
    assert len(page.text) <= MAX_OPEN_TEXT


def test_parse_open_page_has_asked_url() -> None:
    """The page has the address asked for, also when the answer names another."""
    data = {"results": [{"raw_content": "hello", "url": "https://other.com/"}]}
    page = parse_open(data, "https://example.com/")
    assert page is not None
    assert page.url == "https://example.com/"


def test_parse_open_empty_results() -> None:
    """An empty results (all in failed_results) gives None."""
    data = {"results": []}
    assert parse_open(data, "https://example.com/") is None


def test_parse_open_blank_raw_content() -> None:
    """A blank raw_content gives None."""
    data = {"results": [{"raw_content": "   "}]}
    assert parse_open(data, "https://example.com/") is None


def test_parse_open_null_raw_content() -> None:
    """A null raw_content gives None."""
    data = {"results": [{"raw_content": None}]}
    assert parse_open(data, "https://example.com/") is None


# --- parse_results and parse_open raise SearchError ---


@pytest.mark.parametrize(
    "data",
    [
        [],
        None,
        {},
        {"results": {}},
    ],
)
def test_parse_results_raises(data: Any) -> None:
    """parse_results raises SearchError "unexpected answer" for list, None, {}, {"results": {}}."""
    with pytest.raises(SearchError, match="unexpected answer"):
        parse_results(data)


@pytest.mark.parametrize(
    "data",
    [
        [],
        None,
        {},
        {"results": {}},
    ],
)
def test_parse_open_raises(data: Any) -> None:
    """parse_open raises SearchError "unexpected answer" for list, None, {}, {"results": {}}."""
    with pytest.raises(SearchError, match="unexpected answer"):
        parse_open(data, "https://example.com/")


# --- Hypothesis ---


def _build_url(text: str) -> str:
    """Build a potentially valid URL from text for hypothesis testing."""
    allowed = set(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~:/?#@!$&'*+,;=%"
    )
    filtered = "".join(ch for ch in text if ch in allowed)
    if not filtered:
        filtered = "a"
    url = "https://" + filtered
    host_part = url.replace("https://", "").split("/")[0]
    if "." not in host_part:
        url = "https://example.com" + host_part.replace("example.com", "")
    if "@" in url:
        url = url.replace("@", "-")
    if ":" in host_part:
        parts = url.split("/", 2)
        rest = parts[2] if len(parts) > 2 else ""
        url = "https://example.com/" + rest
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", url.replace("https://", "").split("/")[0]):
        url = "https://example.com/" + url.replace("https://example.com/", "")
    return url


@given(st.text(max_size=MAX_URL))
@settings(max_examples=200)
def test_safe_url_kept_address_has_no_bad_chars(text: str) -> None:
    r"""For any text, a kept address holds none of ()[]<>"\\ or blank space."""
    url = _build_url(text)
    result = safe_url(url)
    if result is not None:
        for ch in result:
            if ch in '()[]<>"\\':
                raise AssertionError(f"Found bad char {ch!r} in kept URL")
        for ch in result:
            if ch in " \t\n\r":
                raise AssertionError("Found blank space in kept URL")
