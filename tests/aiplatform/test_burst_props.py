"""Property tests for the burst decision (Spec v2 §4.4)."""

from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.inference.burst import Endpoint, Request, decide


@given(
    enabled=st.booleans(),
    retention=st.one_of(st.just("zdr"), st.just("unknown"), st.text(min_size=1)),
    terms_age=st.integers(min_value=0, max_value=400),
    data_class=st.one_of(
        st.just("public"), st.just("internal"), st.just("restricted"), st.just("secret")
    ),
    workspace_allows=st.booleans(),
)
def test_decide_allowed_conditions(
    enabled, retention, terms_age, data_class, workspace_allows
) -> None:
    """Check decide allowed conditions."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention=retention,
        terms_checked=date(2026, 12, 17) - timedelta(days=terms_age),
        enabled=enabled,
    )
    req = Request(
        endpoint=ep,
        data_class=data_class,
        workspace_allows=workspace_allows,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    if not enabled or data_class in {"restricted", "secret"}:
        assert result.allowed is False
    elif data_class == "public":
        assert result.allowed is True
    elif data_class == "internal":
        if not workspace_allows:
            assert result.allowed is False
        elif retention == "zdr" and terms_age <= 90:
            assert result.allowed is True
        else:
            assert result.allowed is False


def test_restricted_never_allowed() -> None:
    """Restricted is never allowed, for any other inputs."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 12, 17),
        enabled=True,
    )
    req = Request(
        endpoint=ep,
        data_class="restricted",
        workspace_allows=True,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    assert result.allowed is False


def test_disabled_gives_reason_disabled() -> None:
    """A disabled endpoint gives reason disabled."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 12, 17),
        enabled=False,
    )
    req = Request(
        endpoint=ep,
        data_class="public",
        workspace_allows=False,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    assert result.allowed is False
    assert result.reason == "disabled"


def test_unknown_class_gives_unknown_class() -> None:
    """An unknown class gives unknown_class."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 12, 17),
        enabled=True,
    )
    req = Request(
        endpoint=ep,
        data_class="secret",
        workspace_allows=True,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    assert result.allowed is False
    assert result.reason == "unknown_class"


def test_internal_terms_91_not_zdr_90_allowed() -> None:
    """Internal with terms 91 days old gives endpoint_not_zdr."""
    ep_old = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 9, 17),
        enabled=True,
    )
    req_old = Request(
        endpoint=ep_old,
        data_class="internal",
        workspace_allows=True,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result_old = decide(req_old)
    assert result_old.allowed is False
    assert result_old.reason == "endpoint_not_zdr"
    ep_ok = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 9, 18),
        enabled=True,
    )
    req_ok = Request(
        endpoint=ep_ok,
        data_class="internal",
        workspace_allows=True,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result_ok = decide(req_ok)
    assert result_ok.allowed is True


def test_scrubber_detects_key() -> None:
    """A prompt with AKIAIOSFODNN7EXAMPLE gives scrubber reason."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 12, 17),
        enabled=True,
    )
    req = Request(
        endpoint=ep,
        data_class="public",
        workspace_allows=True,
        prompt="AKIAIOSFODNN7EXAMPLE",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    assert result.allowed is False
    assert result.reason.startswith("scrubber:")


def test_disabled_wins_over_restricted() -> None:
    """Disabled endpoint wins over restricted class."""
    ep = Endpoint(
        name="t",
        url="https://x.example/v1",
        model="m",
        retention="zdr",
        terms_checked=date(2026, 12, 17),
        enabled=False,
    )
    req = Request(
        endpoint=ep,
        data_class="restricted",
        workspace_allows=True,
        prompt="hello",
        today=date(2026, 12, 17),
    )
    result = decide(req)
    assert result.allowed is False
    assert result.reason == "disabled"
