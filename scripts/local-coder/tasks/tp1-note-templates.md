---
id: tp1-note-templates
kind: feature
priority: 45
steps: 80
minutes: 35
data_class: public
allowed_paths:
  - config/vault/templates/
  - tests/aiplatform/test_vault_templates.py
checks:
  - python -m pytest -q tests/aiplatform/test_vault_templates.py tests/aiplatform/test_vault_interfaces.py
  - ruff check tests/aiplatform/test_vault_templates.py
  - ruff format --check tests/aiplatform/test_vault_templates.py
---
# Vault note templates, one per note type

## Goal
Spec v2 §7.1/§7.2: the vault's `_system/templates/` holds one starter note per type. Write them
as Markdown files in the repo at `config/vault/templates/<type>.md` (the install copies them;
not your job), and a test that every template parses.

## The seven files
Types: project, task, note, area, asset, obligation, idea. Each file is:
```
---
type: <type>
<other keys below>
---
# <Heading>

<a few short lines of guidance, as Markdown>
```
Front matter per type (only these keys, in this order; omit a key that has no value):
- project: `type: project`, `status: active`, `next_action: "Write the first step"`
- task: `type: task`, `status: active`
- note: `type: note`
- area: `type: area`
- asset: `type: asset`
- obligation: `type: obligation`, `repeat: "FREQ=YEARLY"`, `lead_days: 14`
- idea: `type: idea`, `status: someday`
Headings: "New project", "New task", "New note", "New area", "New asset", "New obligation",
"New idea". The project and task templates end with a checklist line `- [ ] First step`.
The body says (one or two lines) to fill in `area:` and `due:` (as `YYYY-MM-DD`) in the
front matter. Do not write `area:` or `due:` lines with empty values.

## Test file `tests/aiplatform/test_vault_templates.py`
```python
from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.notes import TYPES, parse_note

TEMPLATES = Path(__file__).resolve().parents[2] / "config" / "vault" / "templates"
```
Tests (one-line docstring, `-> None`):
1. The folder holds exactly one `<type>.md` per entry of `TYPES` and nothing else.
2. Parametrized over `TYPES`: `parse_note(text, rel=f"{t}.md", cls=DataClass.INTERNAL)`
   gives `note.type == t` and `note.title == "New " + t`.
3. project and task have exactly one open checklist task "First step".
4. obligation has `lead_days == 14` and `repeat == "FREQ=YEARLY"`; idea has status `someday`.
5. Every file is under 2000 bytes and ends with a newline.
Run `ruff format` on the test file before finishing.
