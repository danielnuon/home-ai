"""Generate an internal image output note from a completed render."""

from collections.abc import Mapping
from datetime import UTC, datetime

from aiplatform.inference.image_jobs import SEED_MAX, ImageRequest
from aiplatform.vault.migrate import front_matter


def image_note(
    request: ImageRequest,
    model: str,
    created: datetime,
    seed: int,
) -> str:
    """Build a Markdown note for a completed image render.

    Args:
        request: The approved ImageRequest with prompt, workspace, etc.
        model: The model name used for rendering.
        created: Timezone-aware timestamp of the render completion.
        seed: The effective numeric seed used.

    Returns:
        Markdown note text with front matter (type: note, updated at UTC minute)
        and a body containing a heading, model/seed/timestamp rows, a blank line,
        and the exact prompt.

    Raises:
        ValueError: If *created* is naive, *model* is blank or multiline,
            or *seed* is not an int or out of range [0, 2**32-1].
    """
    # Validate created is timezone-aware
    if created.utcoffset() is None:
        raise ValueError("created must be timezone-aware")

    # Validate model: not blank, not multiline
    if model.strip() == "" or not model.isprintable():
        raise ValueError("model must be a single non-empty line")

    # Validate seed: must be int and in range
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    if seed < 0 or seed > SEED_MAX:
        raise ValueError(f"seed must be in range [0, {SEED_MAX}]")

    # Build front matter: type=note, updated at UTC minute
    updated_utc = created.astimezone(UTC).replace(second=0, microsecond=0)
    values: Mapping[str, str | int | None] = {
        "type": "note",
        "updated": updated_utc.isoformat(),
    }
    fm = front_matter(values)

    # Build body
    offset_ts = created.isoformat()
    body_lines = [
        "# Generated image",
        f"Model: {model}",
        f"Seed: {seed}",
        f"Created: {offset_ts}",
        "",
        request.prompt,
    ]
    body = "\n".join(body_lines)

    return fm + body
