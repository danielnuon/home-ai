"""The outgoing-prompt scrubber (spec v2 §4.3, decision 251): a planted corpus and properties."""

from __future__ import annotations

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.inference.scrubber import MAX_CHARS, scan

# Fake values only: none of these is a live credential or a real person's data.
BLOCKED: list[tuple[str, str]] = [
    ("private_key", "-----BEGIN RSA PRIVATE KEY-----\nMIIEow..."),
    ("private_key", "key = '''-----BEGIN OPENSSH PRIVATE KEY-----'''"),
    ("private_key", "-----BEGIN EC PRIVATE KEY-----"),
    ("aws_key", "aws_access_key_id=AKIAIOSFODNN7EXAMPLQ"),
    ("aws_key", "creds: ASIAY34FZKBOKMUTVV7A"),
    ("github_token", "token ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"),
    ("github_token", "GH=github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyzABCDEFGH"),
    ("slack_token", "xoxb-123456789012-abcdefABCDEF"),
    ("api_key", "ANTHROPIC=sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWx"),
    ("api_key", "openai sk-proj-abcdefghijklmnopqrstuvwxyz012345"),
    ("google_key", "AIzaSyA1234567890abcdefghijklmnopqrstuv"),
    (
        "jwt",
        "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N",
    ),
    ("connection_string", "DATABASE_URL=postgres://admin:hunter2pass@db.internal:5432/app"),
    ("connection_string", "redis://default:Sup3rS3cret@cache:6379"),
    ("assigned_secret", 'password = "Tr0ub4dor&3xyz"'),
    ("assigned_secret", "DB_PASSWORD=correcthorsebattery"),
    ("assigned_secret", "client_secret: 9f8e7d6c5b4a39281706"),
    ("assigned_secret", '{"api_key": "q8Zr2LmP0wXv7Nt"}'),
    ("assigned_secret", "export GITHUB_TOKEN=abcd1234efgh5678"),
    ("email", "Write to dana.smith@gmail.com about the lease"),
    ("email", "cc: bob+tax@icloud.com"),
    ("phone", "Call me at (415) 555-0132 tomorrow"),
    ("phone", "mobile 650.555.0199"),
    ("phone", "+14155550132"),
    ("phone", "London office +44 20 7946 0958"),
    ("phone", "+442079460958"),
    ("assigned_secret", "API_TOKEN = 'q8Zr2LmP0wXv'"),
    ("email", "jane@anthropic.com"),
    ("ssn", "SSN 123-45-6789 on file"),
    ("card_number", "card 4111 1111 1111 1111 exp 12/29"),
    ("card_number", "5500-0000-0000-0004"),
    ("card_number", "amex 378282246310005"),
    ("routing_number", "routing number: 021000021"),
    ("routing_number", "ABA 011000015 for the wire"),
    ("account_number", "account number 000123456789"),
    ("account_number", "Acct #: 4455667788"),
    ("account_number", "IBAN: GB82WEST12345698765432"),
    ("home_path", "open /Users/dsmith/Documents/taxes.pdf"),
    ("home_path", "C:\\Users\\Dana\\Desktop\\notes.txt"),
    ("home_path", "/home/alice/.bashrc"),
    ("postal_address", "Ship to 1600 Amphitheatre Parkway, Mountain View"),
    ("postal_address", "tenant at 42 N Elm Street, unit 3"),
    ("postal_address", "1234 Maple Ave."),
]

ALLOWED: list[str] = [
    "def add(a: int, b: int) -> int:\n    return a + b\n",
    "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
    "user@example.com is a placeholder",
    "token = ${GITHUB_TOKEN}",
    "password: <your password here>",
    "api_key = None",
    "secret = ***",
    "Run it from /Users/owner/home-ai/queue",
    "CI runs in /home/runner/work/home-ai",
    "Version 2026.12.62 released on 2026-12-17",
    "sha256 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    "port 8406 and timeout 120000 ms",
    "UUID 123e4567-e89b-12d3-a456-426614174000",
    "The function returns 4111 items",
    "Prices: 1234 5678",
    "See PR 166 and decision 251.",
    "logger.info('token refreshed')",
    "for token in tokens: count += 1",
    "token_count = count_tokens(prompt)",
    "api_key = os.environ['OPENAI_KEY']",
    "API_TOKEN = settings.api_token",
    "secret_store = SecretStore(path)",
    "password_hash = hasher.hash(pw)",
    "TOKEN=$GITHUB_TOKEN ./run.sh",
    'access_key: "<redacted>"',
]


@pytest.mark.parametrize(("kind", "text"), BLOCKED)
def test_planted_values_are_blocked(kind: str, text: str) -> None:
    """Every planted secret or personal value blocks the call, with the right kind."""
    result = scan(text)
    assert not result.clear
    assert kind in result.kinds


@pytest.mark.parametrize("text", ALLOWED)
def test_ordinary_text_is_clear(text: str) -> None:
    """Code, placeholders and service paths do not block (false positives cost a local run)."""
    assert scan(text).kinds == ()


def test_corpus_size() -> None:
    """Spec v2 §4.3 asks for at least 50 cases."""
    assert len(BLOCKED) + len(ALLOWED) >= 50


def test_findings_never_carry_the_text() -> None:
    """A result can be logged: it holds kinds and positions only."""
    secret = "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"
    result = scan(f"x {secret} y")
    assert secret not in repr(result)
    [f] = result.findings
    assert (f.start, f.end) == (2, 2 + len(secret))


def test_known_names_whole_words_any_spacing() -> None:
    """Contacts' names block as whole words, any case or spacing; short names are ignored."""
    names = ["Dana Smith", "Al"]
    assert scan("ask dana   SMITH about it", known_names=names).kinds == ("known_name",)
    assert scan("Danasmithson", known_names=names).clear
    assert scan("Al said hi; algebra", known_names=names).clear


def test_invisible_characters_do_not_hide_a_key() -> None:
    """Zero-width characters and full-width letters are normalized before a second scan."""
    hidden = "ghp_aBcDeFgHiJ\u200bkLmNoPqRsTuVwXyZ0123456789"
    assert "github_token" in scan(hidden).kinds
    fullwidth = "ＡＫＩＡＩＯＳＦＯＤＮＮ７ＥＸＡＭＰＬＱ"
    assert "aws_key" in scan(fullwidth).kinds


def test_card_needs_luhn_and_routing_needs_checksum() -> None:
    """Digit runs that fail their checksum are not cards or routing numbers."""
    assert "card_number" not in scan("4111 1111 1111 1112").kinds
    assert "card_number" not in scan("0000 0000 0000 0000").kinds
    assert "routing_number" not in scan("routing 123456789").kinds


def test_too_large_is_refused_unscanned() -> None:
    """Oversized prompts are refused, not scanned."""
    assert scan("a" * (MAX_CHARS + 1)).kinds == ("too_large",)


def test_hostile_input_scans_fast() -> None:
    """No pattern backtracks badly: worst-case shapes finish well under a second each."""
    shapes = [
        "password" * 20_000,
        "a" * 200_000 + "@",
        "1 " * 100_000,
        "password=" + "x" * 100_000,
        "/Users/" * 30_000,
        "-" * 200_000,
        "eyJ" + "a." * 50_000,
    ]
    for text in shapes:
        start = time.perf_counter()
        scan(text)
        assert time.perf_counter() - start < 1.0, text[:20]


_SECRETS = st.sampled_from(
    [
        "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",
        "AKIAIOSFODNN7EXAMPLQ",
        "sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWx",
        "4111 1111 1111 1111",
        "123-45-6789",
        "-----BEGIN PRIVATE KEY-----",
    ]
)
_FILLER = st.text(alphabet=st.characters(categories=["L", "N", "Zs", "P"]), max_size=200)


@settings(max_examples=300, deadline=None)
@given(before=_FILLER, secret=_SECRETS, after=_FILLER)
def test_a_planted_secret_is_never_clear(before: str, secret: str, after: str) -> None:
    """A secret surrounded by any text (with a separator) is always found."""
    assert not scan(f"{before} {secret} {after}").clear


@settings(max_examples=300, deadline=None)
@given(text=st.text(max_size=500))
def test_scan_never_crashes_and_positions_are_in_range(text: str) -> None:
    """Any text gives a result whose positions fall inside the scanned text."""
    result = scan(text)
    for f in result.findings:
        assert 0 <= f.start <= f.end


def test_card_after_a_long_digit_run_is_caught() -> None:
    """A card beside a long digit run is caught; the run is never cut short (Hypothesis find)."""
    assert scan("0" * 26 + " 4111 1111 1111 1111 ").kinds == ("card_number",)


def test_single_digit_groups_are_not_card_groups() -> None:
    """Groups of 1-2 digits are only checked as a whole run, which keeps long runs linear."""
    assert scan(" ".join("4111111111111111")).kinds == ("card_number",)
    assert scan("1 2 " + " ".join("4111111111111111")).clear
    assert scan(" ".join(["1"] * 200_000)).clear


def test_positions_after_normalization_point_into_the_original() -> None:
    """A key found only after normalization is located in the text as given."""
    text = "before ghp_aBcDeFgHiJ\u200bkLmNoPqRsTuVwXyZ0123456789 after"
    hit = next(f for f in scan(text).findings if f.kind == "github_token")
    assert text[hit.start : hit.end] == "ghp_aBcDeFgHiJ\u200bkLmNoPqRsTuVwXyZ0123456789"
    fullwidth = "key ＡＫＩＡＩＯＳＦＯＤＮＮ７ＥＸＡＭＰＬＱ."
    hit = next(f for f in scan(fullwidth).findings if f.kind == "aws_key")
    assert fullwidth[hit.start : hit.end] == "ＡＫＩＡＩＯＳＦＯＤＮＮ７ＥＸＡＭＰＬＱ"


@settings(max_examples=200, deadline=None)
@given(
    prefix=st.text(alphabet="abc .,\n", max_size=30),
    suffix=st.text(alphabet="abc .,\n", max_size=30),
    cut=st.integers(min_value=5, max_value=38),
    invisible=st.sampled_from(["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"]),
)
def test_redacting_by_position_removes_a_split_key(
    prefix: str, suffix: str, cut: int, invisible: str
) -> None:
    """Cutting every finding's span out of the original leaves no part of a planted key."""
    key = "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"
    text = f"{prefix} {key[:cut]}{invisible}{key[cut:]} {suffix}"
    spans = [(f.start, f.end) for f in scan(text).findings]
    assert spans
    kept = "".join(ch for i, ch in enumerate(text) if not any(s <= i < e for s, e in spans))
    assert "ghp_" not in kept
    assert not any(key[i : i + 6] in kept for i in range(len(key) - 5))
