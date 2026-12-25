"""A model's own links can't be tapped; code adds the sources (wl8, spec v2 section 17.3)."""

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.pipeline_engine.reply_links import footer, links_in, without_links

A = "https://example.com/a"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"see [x]({A}).", {A}),
        (f"<{A}>\t\"{A}'\n**{A}_** {A}]!?;:,", {A}),
        ("HTTPS://b.example and http://c.example", {"HTTPS://b.example", "http://c.example"}),
        ("mailto:a@example.com", {"mailto:a@example.com"}),
        (f"{A}?u={A}", {f"{A}?u={A}"}),
        (f"{A}\x0b?d=1", {f"{A}\x0b?d=1"}),
        ("example.com, http and https", set()),
        ("", set()),
    ],
)
def test_links_in(text: str, expected: set[str]) -> None:
    """From the scheme to blank space, without the marks that end a sentence."""
    assert links_in(text) == expected


@pytest.mark.parametrize(
    "text", [f"[x]({A})", f"{A}.", f"**{A}**", f"({A}), then\n{A}", "no address: 9:30"]
)
def test_an_allowed_address_stays(text: str) -> None:
    """The text doesn't change at all."""
    assert without_links(text, {A}) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"{A}?d=1", "(link) example.com/a?d=1"),
        (f"{A})?d=1", "(link) example.com/a)?d=1"),
        (f"{A}](https://evil.example)", "(link) example.com/a]((link) evil.example)"),
        (f"{A}\x1f?d=1", "(link) example.com/a\x1f?d=1"),
        (f"{A}\u00a0b", "(link) example.com/a\u00a0b"),
        ("HtTpS:\\\\evil.example", "(link) evil.example"),
        ("https:evil.example", "(link) evil.example"),
        ("https:///\\/evil.example", "(link) evil.example"),
        ("http://evil.example", "(link) evil.example"),
        ("mailto:a@evil.example?body=1", "(link) a@evil.example?body=1"),
        ("hthttps:tps://evil.example", "ht(link) tps://evil.example"),
        (f"https://evil.example/{A}", f"(link) evil.example/{A}"),
        (f"https://exam {A}", f"(link) exam {A}"),
        ("https:", "(link) "),
    ],
)
def test_every_other_address_is_broken(text: str, expected: str) -> None:
    """Its words stay readable, and an allowed one beside it is kept."""
    assert without_links(text, {A}) == expected


B = "https://example.com/b(1)"
C = "https://example.com/((c"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"[x]({A}?!_!)", f"[x]({A} ?!_!)"),
        (f"[x]({A}*)", f"[x]({A} *)"),
        (f"{A}]", f"{A} ]"),
        (f"[see {A}]", f"[see {A} ]"),
        (f"[x]({A}))", f"[x]({A}))"),
        (f"[x]({B[:-1]})?)", f"[x]({B[:-1]} )?)"),
        (f"{C})).", f"{C}))."),
        (f"{B}?)", f"{B}?)"),
        (f"{C})!)", f"{C} )!)"),
        (f"[x]({C})))", f"[x]({C})))"),
        (f"[x]({B})", f"[x]({B})"),
        (f"see {B}.", f"see {B}."),
        (f"{B[:-1]}?!)", f"{B[:-1]} ?!)"),
        (f"{B[:-1]}?!", f"{B[:-1]}?!"),
        (f"{A}?!)", f"{A}?!)"),
        (f"[x]({A}) {A}.", f"[x]({A}) {A} ."),
        (f"[x]({A})\n{A}.", f"[x]({A})\n{A}."),
        (f"[x](y) or\n\n**{A}**", f"[x](y) or\n\n**{A}**"),
        (f"[x](https://b.example) {A}!", f"[x]((link) b.example) {A} !"),
        (f"]\n({A}!", f"]\n({A}!"),
    ],
)
def test_nothing_can_be_added_to_an_allowed_address(text: str, expected: str) -> None:
    """A hostile page may be a source, and marks after its address would tell it something."""
    assert without_links(text, {A, B[:-1], C}) == expected
    assert without_links(expected, {A, B[:-1], C}) == expected


def test_nothing_allowed() -> None:
    """Then no address stays."""
    assert without_links(f"see {A}", []) == "see (link) example.com/a"


@pytest.mark.parametrize("piece", ["https:", A, "https:/", "a)"])
def test_a_long_text_takes_no_time(piece: str) -> None:
    """The time grows with the length and not with its square."""
    text = piece * (100_000 // len(piece))
    began = time.perf_counter()
    without_links(text, {A, text[-50_000:]})
    links_in(text)
    assert time.perf_counter() - began < 2


PIECES = [
    "](",
    "?",
    "ht",
    "tps:",
    "https:",
    "HTTP:",
    "mailto:",
    "//",
    "\\",
    A,
    ")",
    "]",
    "(",
    " ",
    "\n",
    "b",
]


@settings(max_examples=200)
@given(st.lists(st.sampled_from(PIECES), max_size=12).map("".join))
def test_no_removal_makes_a_new_address(text: str) -> None:
    """Only the allowed address is left, and a second pass changes nothing."""
    safe = without_links(text, [A])
    assert links_in(safe) <= {A}
    assert without_links(safe, [A]) == safe


def test_the_whole_footer() -> None:
    """Searches, numbered sources and what was left out."""
    assert footer(["tide times", "high tide today"], [A, "https://www.example.org/b"], 1) == (
        "\n\nLooked up: “tide times”, then “high tide today”"
        "\n\nSources: [1 example.com](https://example.com/a)"
        " · [2 example.org](https://www.example.org/b)"
        "\n\nLeft out 1 page that tried to give Atlas orders."
    )


def test_a_footer_names_only_what_there_is() -> None:
    """One search, no sources, nothing left out."""
    assert footer(["tide times"], []) == "\n\nLooked up: “tide times”"
    assert footer(["x"], [], 2).endswith("\n\nLeft out 2 pages that tried to give Atlas orders.")


def test_a_footer_has_eight_sources_at_most() -> None:
    """The ninth is dropped."""
    text = footer(["x"], [f"https://example.com/{n}" for n in range(9)])
    assert "[8 example.com](https://example.com/7)" in text
    assert "[9 " not in text


def test_a_search_cannot_format_the_footer() -> None:
    """Markdown characters go and blank space is one space."""
    assert footer(["a](https://x) *b*\n c \\`_{}[<>#|~"], []) == ("\n\nLooked up: “a(link) x b c”")
