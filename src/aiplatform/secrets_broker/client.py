"""How a service gets its secrets at start (spec 10.9).

Config files name secrets as ``secret://<name>``; `resolve` swaps each one for its value in
memory, so the value never reaches a file.
"""

from pathlib import Path

from aiplatform import ipc

DEFAULT_SOCKET = Path("/var/aiplatform/run/secrets.sock")
SCHEME = "secret://"


class SecretUnavailableError(RuntimeError):
    """The broker refused, did not have the secret, or could not be reached."""


def get_secret(name: str, socket_path: Path = DEFAULT_SOCKET) -> str:
    """Ask the broker for one secret this process's account holds.

    Args:
        name: The secret's name, ``<namespace>.<name>``.
        socket_path: The broker's socket.

    Returns:
        The secret's value.

    Raises:
        SecretUnavailableError: With the broker's reason (``denied``, ``not_found``, ...).
    """
    try:
        answer = ipc.call(socket_path, {"op": "get", "name": name})
    except OSError as error:
        raise SecretUnavailableError("unreachable") from error
    value = answer.get("value")
    if not answer.get("ok") or not isinstance(value, str):
        raise SecretUnavailableError(str(answer.get("error", "unknown")))
    return value


def resolve(value: str, socket_path: Path = DEFAULT_SOCKET) -> str:
    """Return ``value``, or the secret it names when it is a ``secret://`` reference."""
    if value.startswith(SCHEME):
        return get_secret(value.removeprefix(SCHEME), socket_path)
    return value
