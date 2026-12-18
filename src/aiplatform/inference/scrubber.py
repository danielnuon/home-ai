"""The secrets and personal-data scrubber for outgoing model calls (spec v2 §4.3, decision 251).

Every prompt bound for an external model passes through :func:`scan` first. Any finding blocks
the call, and the job runs locally instead (fail closed). The result sets the router's
``pii_clear`` (9.3 rule 5). The scrubber never rewrites a prompt: redaction is only shown as a
logged preview elsewhere, never applied silently.

Findings carry a kind and a position, never the matched text, so a result can go into the audit
log without copying the secret it found.

The text is checked as written and again after NFKC normalization with zero-width and other
format characters removed, so a key split by invisible characters or written in full-width digits
is still found. Every pattern is linear (no nested quantifiers) so a hostile prompt cannot make a
scan slow. Detection is best effort by nature; the data class rules (9.3 rules 1 to 4) are the
guarantee, and this is the second line.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

# Text longer than this is refused unscanned (kind "too_large"): an external call never needs it.
MAX_CHARS = 2_000_000
MAX_CARD_DIGITS = 19
# Printed card numbers use groups of 3 to 7 digits (4-4-4-4, 4-6-5, 4-4-4-4-3); shorter groups
# are not tried, which keeps a long run of single digits linear.
MIN_CARD_GROUP = 3
MAX_CARD_GROUP = 7

# Home folders that are not personal: the Mac's service account and CI runners.
DEFAULT_ALLOWED_HOMES = frozenset({"owner", "runner", "user", "root", "shared"})
# Addresses that identify no one.
DEFAULT_ALLOWED_EMAIL_DOMAINS = frozenset({"example.com", "example.org", "example.net"})
DEFAULT_ALLOWED_EMAIL_LOCALS = frozenset({"noreply", "no-reply"})


@dataclass(frozen=True)
class Finding:
    """One hit: what kind it is and where, never the text itself."""

    kind: str
    start: int
    end: int


@dataclass(frozen=True)
class ScrubResult:
    """``clear`` is True only when there are no findings."""

    findings: tuple[Finding, ...]

    @property
    def clear(self) -> bool:
        """No finding: the call may go out, if 9.3 rules 1 to 4 also allow it."""
        return not self.findings

    @property
    def kinds(self) -> tuple[str, ...]:
        """The kinds found, sorted and without repeats, for logs and refusals."""
        return tuple(sorted({f.kind for f in self.findings}))


_FLAGS = re.IGNORECASE

# (kind, pattern). Case-sensitive patterns compile without IGNORECASE.
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY(?: BLOCK)?-----")),
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA|AIDA|AROA)[0-9A-Z]{16}\b")),
    (
        "github_token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{40,255})\b"),
    ),
    ("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,200}\b")),
    ("api_key", re.compile(r"\bsk-(?:ant-|proj-|or-)?[A-Za-z0-9_-]{20,200}\b")),
    ("google_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    (
        "connection_string",
        re.compile(
            r"\b[a-z][a-z0-9+.-]{1,20}://[^\s:/@]{1,100}:[^\s@/]{1,200}@[^\s/]{1,200}", _FLAGS
        ),
    ),
)

# A value assigned to a secret-sounding name. Which values count is decided in _assigned_secrets.
_ASSIGNED = re.compile(
    r"\b([A-Za-z0-9_]{0,40}(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)"
    r"[A-Za-z0-9_]{0,40})[\"']?\s{0,5}[:=]\s{0,5}([\"']?)([^\s\"'`,;]{8,300})",
    _FLAGS,
)
_PLACEHOLDER = re.compile(
    r"\$\{|\$[A-Z_]|<|\*{3}|x{3}|changeme|example|your[_-]|none$|null$|true$|false$", _FLAGS
)
_ENV_NAME = re.compile(r"[A-Z0-9_]+")

_EMAIL = re.compile(
    r"\b([A-Za-z0-9._%+-]{1,64})@([A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){0,8}\.[A-Za-z]{2,24})\b"
)
_PHONE = re.compile(
    r"(?<![\w.])(?:\+?1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]\d{3}[ .-]\d{4}(?![\w.])"
    r"|(?<![\w])\+[1-9](?:[ .-]?\d){6,14}(?!\w)"
)
_SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?!\d)")
_CARD = re.compile(r"(?<![\d-])\d(?:[ -]?\d){12,}(?![\d-])")
"""A whole run of 13 or more digits with single space or dash separators, never cut short."""
_ROUTING = re.compile(r"\b(?:routing|aba)\b[^\n\d]{0,20}(\d{9})(?!\d)", _FLAGS)
_ACCOUNT = re.compile(
    r"\b(?:acct|account|iban)\b(?:\s{0,3}(?:no|number|num|#))?\.?\s{0,3}[:#]?\s{0,3}"
    r"([A-Z]{2}\d{2}[A-Z0-9]{8,30}|\d[\d -]{5,20}\d)",
    _FLAGS,
)
_HOME = re.compile(r"(?:/Users/|/home/|C:\\Users\\)([A-Za-z0-9._-]{1,64})")
_ADDRESS = re.compile(
    r"\b\d{1,6}\s(?:[NSEW]\.?\s)?[A-Z][a-z]{1,30}(?:\s[A-Z][a-z]{1,30}){0,3}\s"
    r"(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Ct|Court|Way|Pl|Place|Ter|Terrace|Cir|Circle|Pkwy|Parkway|Hwy|Highway)\b\.?"
)

_INVISIBLE_CATEGORIES = frozenset({"Cf", "Cc"})
_KEEP_CONTROL = frozenset({"\n", "\r", "\t"})
_ASCII_HIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _visible(ch: str) -> bool:
    """Whether a character survives normalization (kept controls, or not format/control)."""
    return ch in _KEEP_CONTROL or unicodedata.category(ch) not in _INVISIBLE_CATEGORIES


def _normalized(text: str) -> str:
    """NFKC, then drop format and control characters (zero-width joiners, soft hyphens)."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text) if _visible(ch))


def _mapped(text: str) -> tuple[str, list[int]]:
    """Each character NFKC-normalized on its own with invisibles dropped, plus origins.

    The list gives each output character's index in ``text``, so findings point back at it.
    """
    if text.isascii() and not _ASCII_HIDDEN.search(text):
        return text, list(range(len(text)))  # nothing to fold or drop
    out: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        for piece in unicodedata.normalize("NFKC", ch):
            if _visible(piece):
                out.append(piece)
                origin.append(i)
    return "".join(out), origin


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = ord(ch) - 48
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _is_card(digits: str) -> bool:
    return 13 <= len(digits) <= MAX_CARD_DIGITS and len(set(digits)) > 1 and _luhn(digits)


def _has_card(run: str) -> bool:
    """The whole digit run is a card, or a run of its separated groups is (a card beside digits)."""
    groups = [g for g in re.split(r"[ -]", run) if g]
    if _is_card("".join(groups)):
        return True
    for i in range(len(groups)):
        digits = ""
        for group in groups[i : i + MAX_CARD_DIGITS]:
            if not MIN_CARD_GROUP <= len(group) <= MAX_CARD_GROUP:
                break
            digits += group
            if len(digits) > MAX_CARD_DIGITS:
                break
            if _is_card(digits):
                return True
    return False


def _aba(digits: str) -> bool:
    d = [ord(c) - 48 for c in digits]
    return (3 * (d[0] + d[3] + d[6]) + 7 * (d[1] + d[4] + d[7]) + (d[2] + d[5] + d[8])) % 10 == 0


def _name_pattern(names: Iterable[str]) -> re.Pattern[str] | None:
    """One alternation of the known names (3+ letters), longest first, matched as whole words."""
    cleaned = sorted(
        {" ".join(n.split()) for n in names if len("".join(n.split())) >= 3}, key=len, reverse=True
    )
    if not cleaned:
        return None
    alternation = "|".join(re.escape(n).replace(r"\ ", r"\s+") for n in cleaned)
    return re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE)


def _assigned_secrets(text: str) -> list[Finding]:
    """Values given to secret-sounding names, told apart from ordinary code.

    A quoted value always counts. An unquoted one counts unless it is an expression (a call,
    attribute or index, so ``token_count = count_tokens(x)`` stays clear), when the name is
    environment-style (``DB_PASSWORD=...``) or the value mixes letters and digits.
    Placeholders (``${VAR}``, ``<...>``, ``***``, ``changeme``) never count.
    """
    found: list[Finding] = []
    for m in _ASSIGNED.finditer(text):
        name, quote, value = m.group(1), m.group(2), m.group(3)
        value = value.rstrip(")]}")
        if len(value) < 8 or _PLACEHOLDER.search(value):
            continue
        is_expression = any(c in value for c in "(.[")
        has_both = any(c.isdigit() for c in value) and any(c.isalpha() for c in value)
        secret = bool(quote) or (
            not is_expression and (bool(_ENV_NAME.fullmatch(name)) or has_both)
        )
        if secret:
            found.append(Finding("assigned_secret", m.start(), m.end()))
    return found


def _financial(text: str) -> list[Finding]:
    """Card, routing and account numbers (checksums where the format has one)."""
    found: list[Finding] = []
    for m in _CARD.finditer(text):
        if _has_card(m.group(0)):
            found.append(Finding("card_number", m.start(), m.end()))
    for m in _ROUTING.finditer(text):
        if _aba(m.group(1)):
            found.append(Finding("routing_number", m.start(1), m.end(1)))
    found.extend(Finding("account_number", m.start(1), m.end(1)) for m in _ACCOUNT.finditer(text))
    return found


def _scan_one(
    text: str,
    names: re.Pattern[str] | None,
    allowed_homes: frozenset[str],
    allowed_email_domains: frozenset[str],
) -> list[Finding]:
    found: list[Finding] = []
    for kind, pattern in _SECRET_PATTERNS:
        found.extend(Finding(kind, m.start(), m.end()) for m in pattern.finditer(text))
    found.extend(_assigned_secrets(text))
    for m in _EMAIL.finditer(text):
        local, domain = m.group(1).lower(), m.group(2).lower()
        if (
            domain in allowed_email_domains
            or local in DEFAULT_ALLOWED_EMAIL_LOCALS
            or "noreply" in domain
        ):
            continue
        found.append(Finding("email", m.start(), m.end()))
    found.extend(Finding("phone", m.start(), m.end()) for m in _PHONE.finditer(text))
    found.extend(Finding("ssn", m.start(), m.end()) for m in _SSN.finditer(text))
    found.extend(_financial(text))
    for m in _HOME.finditer(text):
        if m.group(1).lower() not in allowed_homes:
            found.append(Finding("home_path", m.start(), m.end()))
    found.extend(Finding("postal_address", m.start(), m.end()) for m in _ADDRESS.finditer(text))
    if names is not None:
        found.extend(Finding("known_name", m.start(), m.end()) for m in names.finditer(text))
    return found


def scan(
    text: str,
    *,
    known_names: Iterable[str] = (),
    allowed_homes: Iterable[str] = DEFAULT_ALLOWED_HOMES,
    allowed_email_domains: Iterable[str] = DEFAULT_ALLOWED_EMAIL_DOMAINS,
) -> ScrubResult:
    """Scan an outgoing prompt; any finding means the call stays local.

    Args:
        text: The whole prompt as it would be sent.
        known_names: People's names from the Owner's contacts and principals; each is matched as
            whole words, case-insensitively, with any spacing between its parts.
        allowed_homes: Home-folder names that identify no one (``/Users/owner`` is the service
            account, not a person).
        allowed_email_domains: Email domains that identify no one.

    Returns:
        The findings. Positions always refer to ``text`` as given: a hit found only after
        normalization covers every original character it came from, including invisible ones
        inside it, so redacting ``text[start:end]`` removes all of it.
    """
    if len(text) > MAX_CHARS:
        return ScrubResult((Finding("too_large", 0, len(text)),))
    names = _name_pattern(known_names)
    homes = frozenset(h.lower() for h in allowed_homes)
    domains = frozenset(d.lower() for d in allowed_email_domains)
    found = _scan_one(text, names, homes, domains)
    mapped, origin = _mapped(text)
    if mapped != text:
        # Every hit counts, not only new kinds: a key split by an invisible character can
        # match as written in part and after normalization in full.
        spans = set(found)
        for f in _scan_one(mapped, names, homes, domains):
            hit = Finding(f.kind, origin[f.start], origin[f.end - 1] + 1)
            if hit not in spans:
                spans.add(hit)
                found.append(hit)
    seen = {f.kind for f in found}
    normalized = _normalized(text)
    if normalized not in (text, mapped):
        # Whole-text NFKC can compose across characters; a hit only it sees has no exact
        # position in ``text``, so it covers the whole text (fail closed for redaction too).
        for f in _scan_one(normalized, names, homes, domains):
            if f.kind not in seen:
                seen.add(f.kind)
                found.append(Finding(f.kind, 0, len(text)))
    found.sort(key=lambda f: (f.start, f.kind))
    return ScrubResult(tuple(found))
