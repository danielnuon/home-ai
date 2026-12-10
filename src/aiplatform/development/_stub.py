"""The stand-in body for functions a queued local-agent task writes (Phase 11 batch)."""

from typing import NoReturn


def not_written(task: str) -> NoReturn:
    """Stand in for a body queue task ``task`` writes; its last task deletes the call.

    Args:
        task: The queue task id that writes the body.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")
