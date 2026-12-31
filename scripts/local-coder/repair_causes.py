"""Normalize terminal queue failures for the repair budget."""


def failure_cause(
    exit_status: str,
    *,
    infrastructure: bool,
    outside_paths: bool,
    changed: bool,
    passed: bool,
) -> str | None:
    """Determine the failure cause from queue facts.

    Validates all inputs up front and returns a cause string or None.

    Args:
        exit_status: The terminal exit status string from the queue.
        infrastructure: Whether the failure was due to infrastructure.
        outside_paths: Whether the task was outside allowed paths.
        changed: Whether any files were changed.
        passed: Whether the check passed.

    Returns:
        A cause string such as ``"infra"``, ``"overflow"``,
        ``"outside_paths"``, ``"steps"``, ``"no_change"``,
        ``"check_failed"``, or ``None`` for a partial patch.

    Raises:
        ValueError: If *exit_status* is not a string or any bool flag
            is not an actual bool.
    """
    if not isinstance(exit_status, str) or not all(
        isinstance(v, bool) for v in (infrastructure, outside_paths, changed, passed)
    ):
        raise ValueError("invalid failure facts")

    result: str | None = None
    if infrastructure:
        result = "infra"
    elif exit_status in ("ContextWindowExceeded", "ContextLengthExceeded"):
        result = "overflow"
    elif outside_paths:
        result = "outside_paths"
    elif exit_status == "LimitsExceeded" and not changed:
        result = "steps"
    elif not changed:
        result = "no_change"
    elif not passed:
        result = "check_failed"
    return result
