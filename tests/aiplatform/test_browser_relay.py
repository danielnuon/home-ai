"""The browser session relay's guard: off by default, listed sites only, never banking (10.7)."""

import hashlib
import inspect

import pytest

from aiplatform.tool_server import browser_relay
from aiplatform.tool_server.browser_relay import Site, Verdict, check, host_of

SITES = (Site("www.example-shop.com", "shopping"), Site("bank.example.com", "banking"))
URL = "https://www.example-shop.com/cart"


def test_off_denies_everything() -> None:
    """With the setting off nothing runs, even a read on a listed site."""
    assert check("read", URL, enabled=False, sites=SITES).verdict is Verdict.DENY


def test_reads_allow_and_state_changes_ask() -> None:
    """Reading a listed site is allowed; every state-changing step goes to the gate."""
    for action in sorted(browser_relay.READING):
        assert check(action, URL, enabled=True, sites=SITES).verdict is Verdict.ALLOW
    for action in sorted(browser_relay.STATE_CHANGING):
        assert check(action, URL, enabled=True, sites=SITES).verdict is Verdict.ASK


@pytest.mark.parametrize(
    "url",
    [
        "https://bank.example.com/",
        "https://mail.google.com/mail/u/0",
        "https://accounts.google.com/",
        "https://www.paypal.com/",
        "https://www.icloud.com/mail",
        "https://example-shop.com/",
        "https://www.example-shop.com.evil.test/",
        "https://evil.test/?u=https://www.example-shop.com/",
    ],
)
def test_excluded_or_unlisted_hosts_are_denied(url: str) -> None:
    """Banking sites, built-in excluded domains and unlisted hosts are denied for every action."""
    sites = (*SITES, Site("mail.google.com", "other"), Site("www.paypal.com", "shopping"))
    assert check("read", url, enabled=True, sites=sites).verdict is Verdict.DENY


@pytest.mark.parametrize(
    "url",
    [
        "http://www.example-shop.com/",
        "https://www.example-shop.com:443/",
        "https://www.example-shop.com:8443/",
        "https://user@www.example-shop.com/",
        "https://user:pw@www.example-shop.com/",
        "https://www.example-shop.com./",
        "https://WWW.EXAMPLE-SHOP.COM:/",
        "https://93.184.216.34/",
        "https://[::1]/",
        "https://xn--exmple-cua.com/",
        "https://www.exаmple-shop.com/",
        "https://www.example-shop.com/\npath",
        "https://www.example-shop.com/ a",
        "https:\\\\www.example-shop.com/",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "",
        "https://" + "a" * 2050 + ".com/",
    ],
)
def test_unusable_urls_have_no_host(url: str) -> None:
    """Only plain https URLs to well-formed ASCII hosts are accepted."""
    assert host_of(url) is None


def test_host_is_lower_cased() -> None:
    """Case never decides a match."""
    assert host_of("https://WWW.Example-Shop.com/x?y=1#z") == "www.example-shop.com"
    assert check("read", "https://WWW.EXAMPLE-SHOP.COM/", enabled=True, sites=SITES).verdict is (
        Verdict.ALLOW
    )


@pytest.mark.parametrize("action", ["click", "", None, "READ", "pay"])
def test_unknown_actions_are_denied(action: object) -> None:
    """Only the listed actions exist."""
    assert check(action, URL, enabled=True, sites=SITES).verdict is Verdict.DENY


def test_unknown_categories_are_denied() -> None:
    """A site whose category is not one the policy knows is denied."""
    sites = (Site("www.example-shop.com", "misc"),)
    assert check("read", URL, enabled=True, sites=sites).verdict is Verdict.DENY


def test_the_policy_is_unchanged() -> None:
    """The guard and its lists are Claude's; a queue task that edits them fails here."""
    names = ("host_of", "excluded_host", "_refusal", "check")
    sources = "".join(inspect.getsource(getattr(browser_relay, n)) for n in names)
    lists = repr(
        (
            sorted(browser_relay.READING),
            sorted(browser_relay.STATE_CHANGING),
            sorted(browser_relay.CATEGORIES),
            sorted(browser_relay.EXCLUDED_CATEGORIES),
            sorted(browser_relay.EXCLUDED_DOMAINS),
            browser_relay.HOST.pattern,
        )
    )
    assert hashlib.sha256((sources + lists).encode()).hexdigest()[:16] == "f898c0896a6dbba1"
