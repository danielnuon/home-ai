"""Pin the reviewed additive index migration so any change requires review."""

import hashlib
import inspect

from aiplatform.vault.index import Index


def test_migrate_digest_is_locked() -> None:
    """Lock the migrate source digest to the independently reviewed value."""
    # The expected digest was computed once from the reviewed source and must
    # not change without a fresh review.  Future migration changes need review.
    expected = "7744588e7e3980f0"
    actual = hashlib.sha256(inspect.getsource(Index.migrate).encode()).hexdigest()[:16]
    assert actual == expected, (
        f"migrate source digest changed from {expected} to {actual}. "
        "Future migration changes need review."
    )
