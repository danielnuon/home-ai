"""Browser relay disabled setting and forbidden sites: every action cross product."""

import pytest

from aiplatform.tool_server import browser_relay
from aiplatform.tool_server.browser_relay import Site, Verdict, check

# A synthetic shopping host that is listed and not excluded.
SHOP_HOST = "www.example-shop.com"
SHOP_URL = f"https://{SHOP_HOST}/cart"

# A blocked domain that is in EXCLUDED_DOMAINS, listed as shopping.
BLOCKED_HOST = "paypal.com"
BLOCKED_URL = f"https://{BLOCKED_HOST}/checkout"

# A banking-category site (excluded category).
BANK_HOST = "secure.bank.com"
BANK_URL = f"https://{BANK_HOST}/login"

# An unlisted host.
UNLISTED_HOST = "www.unlisted-site.com"
UNLISTED_URL = f"https://{UNLISTED_HOST}/page"

# Suffix-confusion host (looks like the shop but is not).
SUFFIX_HOST = "www.example-shop.com.evil.test"
SUFFIX_URL = f"https://{SUFFIX_HOST}/phish"

# Credential-bearing URL (user info makes host_of return None).
CRED_URL = f"https://user:pass@{SHOP_HOST}/account"


def _sites(*hosts_categories):
    """Build a sites tuple from (host, category) pairs."""
    return tuple(Site(h, c) for h, c in hosts_categories)


# ---------------------------------------------------------------------------
# Positive control: enabled, listed shopping host
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING))
def test_enabled_listed_shopping_reads_allow(action: str) -> None:
    """Reading a listed shopping site is allowed when relay is on."""
    sites = _sites((SHOP_HOST, "shopping"))
    assert check(action, SHOP_URL, enabled=True, sites=sites).verdict is Verdict.ALLOW


@pytest.mark.parametrize("action", sorted(browser_relay.STATE_CHANGING))
def test_enabled_listed_shopping_state_changes_ask(action: str) -> None:
    """State-changing on a listed shopping site asks when relay is on."""
    sites = _sites((SHOP_HOST, "shopping"))
    assert check(action, SHOP_URL, enabled=True, sites=sites).verdict is Verdict.ASK


# ---------------------------------------------------------------------------
# Disabled relay: same listed host, everything denied
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_disabled_listed_shopping_denies(action: str) -> None:
    """With relay off, even a listed shopping host is denied for every action."""
    sites = _sites((SHOP_HOST, "shopping"))
    assert check(action, SHOP_URL, enabled=False, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Disabled unlisted host: everything denied
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_disabled_unlisted_host_denies(action: str) -> None:
    """With relay off, an unlisted host is denied for every action."""
    sites = ()
    assert check(action, UNLISTED_URL, enabled=False, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Suffix-confusion: host looks like the shop but is not
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_suffix_confusion_denies(action: str) -> None:
    """A suffix-confusion host is denied even when relay is on and listed."""
    sites = _sites((SHOP_HOST, "shopping"))
    assert check(action, SUFFIX_URL, enabled=True, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Credential-bearing URL: host_of returns None, denied
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_credential_bearing_url_denies(action: str) -> None:
    """A URL with user info has no host and is denied for every action."""
    sites = _sites((SHOP_HOST, "shopping"))
    assert check(action, CRED_URL, enabled=True, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Explicitly listed banking category: denied for every action
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_listed_banking_category_denies(action: str) -> None:
    """A banking-category site is denied even when relay is on and listed."""
    sites = _sites((BANK_HOST, "banking"))
    assert check(action, BANK_URL, enabled=True, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Blocked domain listed as shopping: denied for every action
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_blocked_domain_listed_as_shopping_denies(action: str) -> None:
    """A blocked domain (paypal.com) is denied even if listed as shopping."""
    sites = _sites((BLOCKED_HOST, "shopping"))
    assert check(action, BLOCKED_URL, enabled=True, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Unlisted host with relay on: denied for every action
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", sorted(browser_relay.READING | browser_relay.STATE_CHANGING))
def test_unlisted_host_enabled_denies(action: str) -> None:
    """An unlisted host is denied for every action when relay is on."""
    sites = ()
    assert check(action, UNLISTED_URL, enabled=True, sites=sites).verdict is Verdict.DENY


# ---------------------------------------------------------------------------
# Property: every negative case yields DENY, every positive yields ALLOW/ASK
# ---------------------------------------------------------------------------


def test_cross_product_property() -> None:
    """Every negative scenario denies; positive control allows/asks per action type."""
    # Positive control
    pos_sites = _sites((SHOP_HOST, "shopping"))
    for action in browser_relay.READING:
        assert check(action, SHOP_URL, enabled=True, sites=pos_sites).verdict is Verdict.ALLOW
    for action in browser_relay.STATE_CHANGING:
        assert check(action, SHOP_URL, enabled=True, sites=pos_sites).verdict is Verdict.ASK

    # Negative scenarios: each should deny for every action
    negatives = [
        ("read", SHOP_URL, False, pos_sites),  # disabled
        ("read", UNLISTED_URL, True, ()),  # unlisted
        ("read", SUFFIX_URL, True, pos_sites),  # suffix confusion
        ("read", CRED_URL, True, pos_sites),  # credential-bearing
        ("read", BANK_URL, True, _sites((BANK_HOST, "banking"))),  # banking category
        ("read", BLOCKED_URL, True, _sites((BLOCKED_HOST, "shopping"))),  # blocked domain
    ]
    for _action, url, enabled, sites in negatives:
        for a in sorted(browser_relay.READING | browser_relay.STATE_CHANGING):
            result = check(a, url, enabled=enabled, sites=sites)
            assert result.verdict is Verdict.DENY, (
                f"Expected DENY for action={a!r} url={url!r} enabled={enabled} "
                f"sites={sites}, got {result.verdict}: {result.reason}"
            )
