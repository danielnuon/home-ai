"""Detect the Owner's hint to use a harder model tier.

The Owner can signal "think harder" in their last message.  The router reads
this hint and bumps the tier when it is present.
"""

import re


def owner_hint(text: str) -> bool:
    """Return True when *text* contains an Owner hint to use a harder model.

    The hint is present when the cleaned text (no fenced code blocks, no
    quoted lines starting with ``>``) either:

    * starts with ``/deep`` followed by end-of-string or a blank character, or
    * contains the whole words ``think hard``, ``think harder`` or ``use the
      best model`` (case-insensitive, any whitespace between words).

    The hint is *not* present when a negation word (``don't``, ``do not``,
    ``no need to``, ``never`` — also with a curly apostrophe) comes directly
    before the phrase.

    Args:
        text: The Owner's last message text.

    Returns:
        True when the Owner is hinting for a harder model tier.
    """
    # Remove fenced code blocks (``` ... ```)
    cleaned = re.sub(r"```.*?```", "", text, flags=re.DOTALL)

    # Remove lines starting with ">" (quoted lines)
    lines = cleaned.split("\n")
    cleaned_lines = [line for line in lines if not line.lstrip().startswith(">")]
    cleaned = "\n".join(cleaned_lines)

    # Strip leading/trailing whitespace for the /deep check
    stripped = cleaned.strip()

    # Check for /deep at the start
    if re.match(r"^/deep(?=\s|$)", stripped, re.IGNORECASE):
        return True

    # Build the positive phrases pattern (whole words, any whitespace between)
    # "think hard", "think harder", "use the best model"
    positive_patterns = [
        r"\bthink\s+hard\b",
        r"\bthink\s+harder\b",
        r"\buse\s+the\s+best\s+model\b",
    ]

    # Negation words (including curly apostrophe)
    negation_words = r"\b(?:don['\u2019]t|do\s+not|no\s+need\s+to|never)"

    for pattern in positive_patterns:
        # Find all matches of the positive pattern
        for match in re.finditer(pattern, cleaned, re.IGNORECASE):
            start = match.start()
            # Check if a negation word comes directly before this match
            # Look at the text before the match for a negation
            before = cleaned[:start].rstrip()
            if re.search(negation_words + r"\s*$", before, re.IGNORECASE):
                continue
            return True

    return False
