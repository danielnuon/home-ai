"""Where secrets are kept: the System keychain on the Mac (spec 10.9)."""

import subprocess
from typing import Protocol


class StoreUnavailableError(RuntimeError):
    """The keychain could not be read."""


class SecretStore(Protocol):
    """Reads one secret by name."""

    def get(self, name: str) -> str | None:
        """The secret's value, or None when there is no such secret."""
        ...


SECURITY = "/usr/bin/security"
SYSTEM_KEYCHAIN = "/Library/Keychains/System.keychain"
SERVICE = "aiplatform"
_NOT_FOUND = 44  # errSecItemNotFound, as `security` reports it [CHECK on macOS 27]


class KeychainStore:
    """Generic passwords in the System keychain with service ``aiplatform``, account = name.

    Reading runs ``security find-generic-password``, so the value goes from the keychain to this
    process's memory only. Writing new secrets is the approval gate's job (spec C10) and arrives
    with it in Phase 4; until then the Owner adds a secret at the desk with ``security -i`` so
    the value never appears in a process list, as ``60-starter-backup.sh`` does.
    """

    def __init__(self, keychain: str = SYSTEM_KEYCHAIN, service: str = SERVICE) -> None:
        """Read from ``keychain``, items under ``service``."""
        self.keychain = keychain
        self.service = service

    def get(self, name: str) -> str | None:
        """Look the secret up.

        Args:
            name: The secret's name, stored as the item's account.

        Returns:
            The value, or None when the keychain has no such item.

        Raises:
            StoreUnavailableError: ``security`` failed for a reason other than "not found".
        """
        command = [SECURITY, "find-generic-password", "-s", self.service, "-a", name, "-w"]
        result = subprocess.run(
            [*command, self.keychain], capture_output=True, text=True, check=False, timeout=10
        )
        if result.returncode == _NOT_FOUND:
            return None
        if result.returncode != 0:
            msg = f"security exited {result.returncode}"
            raise StoreUnavailableError(msg)
        return result.stdout.removesuffix("\n")

    def put(self, name: str, value: str) -> None:
        """Add or replace a secret (the desk CLI, as root).

        The value goes to ``security -i`` on its standard input, so it never appears in a process
        list [CHECK the quoting rules of ``security -i`` on macOS 27].

        Args:
            name: The secret's name.
            value: The new value.

        Raises:
            StoreUnavailableError: ``security`` failed, or the value has characters the
                interactive command line cannot carry safely.
        """
        if any(c in value for c in '"\n\r\\'):
            msg = "secret contains a quote, backslash or line break"
            raise StoreUnavailableError(msg)
        line = (
            f'add-generic-password -U -s {self.service} -a "{name}" -w "{value}" {self.keychain}\n'
        )
        result = subprocess.run(
            [SECURITY, "-i"], input=line, capture_output=True, text=True, check=False, timeout=10
        )
        if result.returncode != 0:
            msg = f"security exited {result.returncode}"
            raise StoreUnavailableError(msg)


class MemoryStore:
    """An in-memory store for tests."""

    def __init__(self, secrets: dict[str, str]) -> None:
        """Hold these secrets."""
        self._secrets = dict(secrets)

    def get(self, name: str) -> str | None:
        """The secret, if held."""
        return self._secrets.get(name)

    def put(self, name: str, value: str) -> None:
        """Hold a new secret.

        Args:
            name: The secret's name.
            value: The new value.
        """
        self._secrets[name] = value
