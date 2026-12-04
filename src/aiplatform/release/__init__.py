"""Platform releases installed from Brain with the Owner's passkey (spec C18, 10.11; decision 223).

The path from a merged pull request to the running platform:

1. `watcher.py` runs as the Owner (a LaunchAgent, so it can use the Owner's GitHub sign-in). It
   fetches `origin/main` into the Owner's clone and writes what is waiting, and what it changes,
   to `/var/aiplatform/updates/available.json`, where Brain shows "Update ready".
2. The Owner taps Install and confirms with a passkey. The passkey signs a challenge that is the
   hash of a release descriptor (`descriptor.py`): the commit, the commit it replaces, a nonce and
   the time. The gate checks the assertion and signs an `install_release` control record that
   carries the descriptor and the assertion itself.
3. `applier.py` runs as root (C18). It checks the gate's signature, then checks the passkey
   assertion again on its own against public keys pinned at the desk (`passkeys.py`), so a
   compromised gate cannot install code. It copies the commit out of the Owner's clone as a
   git bundle into a root-owned repository, refuses changes that belong to the desk, and runs
   that commit's installer to build the release beside the current one, restart only the
   services the change touches (`impact.py`), check them, and roll back if a check fails.

No account gets passwordless sudo: the Owner's only power is the passkey.
"""
