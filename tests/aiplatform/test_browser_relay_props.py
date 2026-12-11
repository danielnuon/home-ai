"""Property tests for the browser relay guard (host_of and check)."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.tool_server.browser_relay import Site, Verdict, check, host_of


@given(st.text() | st.binary() | st.integers() | st.none())
@settings(max_examples=300)
def test_host_of_never_raises_and_returns_str_or_none(value) -> None:
    """host_of never raises and returns None or a str for any input."""
    result = host_of(value)
    assert result is None or isinstance(result, str)


@given(st.text(min_size=8, max_size=2048))
@settings(max_examples=300)
def test_host_of_valid_url_properties(url) -> None:
    """When host_of returns a string, it is lower, ascii, and contains no special chars."""
    if not url.startswith("https://"):
        return
    h = host_of(url)
    if h is None:
        return
    assert h == h.lower()
    assert h.isascii()
    assert ":" not in h
    assert "@" not in h
    assert "/" not in h
    assert "[" not in h
    assert " " not in h


@given(st.text(min_size=1, max_size=50), st.text(min_size=1, max_size=2048))
@settings(max_examples=300)
def test_enabled_false_always_denies(action, url) -> None:
    """With enabled=False the verdict is always DENY regardless of action and URL."""
    result = check(action, url, enabled=False, sites=())
    assert result.verdict is Verdict.DENY


@given(st.text(min_size=1, max_size=50), st.text(min_size=1, max_size=2048))
@settings(max_examples=300)
def test_empty_sites_always_denies(action, url) -> None:
    """With enabled=True and sites=() the verdict is always DENY."""
    result = check(action, url, enabled=True, sites=())
    assert result.verdict is Verdict.DENY


@given(
    st.from_regex(r"[a-z]{1,10}", fullmatch=True),
    st.sampled_from(["paypal.com", "gmail.com", "icloud.com"]),
    st.sampled_from(["accounts.", "mail."]),
)
@settings(max_examples=300)
def test_excluded_domains_denied_even_when_listed(label, domain, prefix) -> None:
    """Excluded domains are DENY even when listed as shopping."""
    host = prefix + label + "." + domain
    sites = (Site(host, "shopping"),)
    url = f"https://{host}/"
    for action in ["open", "read", "scroll", "screenshot", "submit", "purchase"]:
        result = check(action, url, enabled=True, sites=sites)
        assert result.verdict is Verdict.DENY


@given(st.from_regex(r"/[a-z0-9/]{0,20}", fullmatch=True))
@settings(max_examples=300)
def test_shopping_site_read_allow_submit_ask(path) -> None:
    """A listed shopping site allows read and asks for submit on any path."""
    host = "www.example-shop.com"
    sites = (Site(host, "shopping"),)
    url = f"https://{host}{path}"
    read_result = check("read", url, enabled=True, sites=sites)
    assert read_result.verdict is Verdict.ALLOW
    submit_result = check("submit", url, enabled=True, sites=sites)
    assert submit_result.verdict is Verdict.ASK


@given(
    st.sampled_from(["banking", "brokerage", "payments", "primary_email"]),
    st.text(min_size=1, max_size=50),
)
@settings(max_examples=300)
def test_excluded_categories_always_deny(category, action) -> None:
    """A listed site with an excluded category is DENY for every action."""
    host = f"example-{category}.com"
    sites = (Site(host, category),)
    url = f"https://{host}/"
    result = check(action, url, enabled=True, sites=sites)
    assert result.verdict is Verdict.DENY


@given(st.text(min_size=1, max_size=50))
@settings(max_examples=300)
def test_unknown_action_denied_on_shopping_site(action) -> None:
    """Any action not in the valid set is DENY on a listed shopping site."""
    valid_actions = {
        "open",
        "read",
        "scroll",
        "screenshot",
        "submit",
        "purchase",
        "send",
        "settings_change",
        "upload",
        "sign_in",
    }
    if action in valid_actions:
        return
    host = "www.example-shop.com"
    sites = (Site(host, "shopping"),)
    url = f"https://{host}/"
    result = check(action, url, enabled=True, sites=sites)
    assert result.verdict is Verdict.DENY
