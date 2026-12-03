"""Write `config/settings.defaults.yaml`, the gate's setting specs (spec 22.13), from the fixtures.

Usage: uv run python scripts/export_settings_defaults.py config/settings.defaults.yaml

Brain's mock gate and the real gate must agree on what each setting may hold and which way is
loosening, so both come from one place: the settings fixtures. The file is JSON, which is also
YAML, as `models.lock` is. `make generated` rewrites it and fails if it changed.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from control_center.backends.mock.fixtures import settings


def main() -> None:
    """Dump each setting's key, kind, default, choices, loosening direction and ceiling."""
    entries = []
    for setting in settings.settings(datetime(2026, 1, 1, tzinfo=UTC)):
        entry: dict[str, object] = {
            "key": setting.key,
            "kind": setting.kind,
            "default": setting.default,
        }
        if setting.choices:
            entry["choices"] = setting.choices
        if setting.kind == "switch":
            entry["on_is_loosening"] = setting.on_is_loosening
        if setting.ceiling is not None:
            entry["ceiling"] = setting.ceiling
        entries.append(entry)
    document = {"version": 1, "settings": entries}
    Path(sys.argv[1]).write_text(json.dumps(document, indent=2) + "\n")


if __name__ == "__main__":
    main()
