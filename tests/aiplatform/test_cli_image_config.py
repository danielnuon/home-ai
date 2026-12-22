"""Tests for scripts/local-coder/image/write_cli_config.py."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

from aiplatform.isolation.cli_config import ConfigMismatchError, check, generate

# Load the module under test
_repo = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "write_cli_config",
    _repo / "scripts" / "local-coder" / "image" / "write_cli_config.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


def expected() -> str:
    """Canonical config text from the module."""
    return mod.expected()


class TestExpectedOutput:
    """Verify expected() matches generate() and ends with exactly one newline."""

    def test_expected_matches_generate(self):
        """expected() equals generate() byte for byte."""
        text = expected()
        expected_text = generate(
            "mini-swe-agent",
            model_endpoint=mod.ENDPOINT,
            model=mod.MODEL,
            grants=(),
        )
        assert text == expected_text

    def test_expected_ends_with_one_newline(self):
        """expected() ends with exactly one newline."""
        text = expected()
        assert text.endswith("\n")
        assert not text.endswith("\n\n")


class TestParsedJson:
    """Verify the parsed JSON structure."""

    def test_mcp_grants_empty(self):
        """The parsed JSON has mcp == {"tool-server": {"grants": []}}."""
        text = expected()
        data = json.loads(text)
        assert data["mcp"] == {"tool-server": {"grants": []}}

    def test_permissions_all_false(self):
        """All three permissions are false."""
        text = expected()
        data = json.loads(text)
        perms = data["permissions"]
        assert perms["network"] is False
        assert perms["host_install"] is False
        assert perms["listen"] is False

    def test_plugins_and_skills_empty(self):
        """Plugins and skills are empty lists."""
        text = expected()
        data = json.loads(text)
        assert data["plugins"] == []
        assert data["skills"] == []


class TestMainFileOutput:
    """Verify main() writes to a file."""

    def test_main_writes_file(self, tmp_path: Path):
        """main([str(tmp_path / "c.json")]) writes the same text as expected()."""
        out = tmp_path / "c.json"
        mod.main([str(out)])
        text = out.read_text()
        assert text == expected()


class TestMainStdout:
    """Verify main() prints to stdout when no path given."""

    def test_main_prints_to_stdout(self, capsys):
        """main([]) prints expected() to stdout."""
        mod.main([])
        captured = capsys.readouterr()
        assert captured.out == expected()


class TestModelOverride:
    """Verify --model flag changes the model name."""

    def test_model_override(self, tmp_path: Path):
        """--model sets model.name to the given value."""
        out = tmp_path / "c.json"
        mod.main(["--model", "other-model", str(out)])
        text = out.read_text()
        data = json.loads(text)
        assert data["model"]["name"] == "other-model"

    def test_model_override_differs_from_expected(self, tmp_path: Path):
        """The overridden text differs from expected()."""
        out = tmp_path / "c.json"
        mod.main(["--model", "other-model", str(out)])
        text = out.read_text()
        assert text != expected()

    def test_model_override_raises_config_mismatch(self, tmp_path: Path):
        """check() raises ConfigMismatchError for the overridden text."""
        out = tmp_path / "c.json"
        mod.main(["--model", "other-model", str(out)])
        text = out.read_text()
        with pytest.raises(ConfigMismatchError):
            check(text, expected())


class TestModelConstant:
    """Verify MODEL matches run.py."""

    def test_model_matches_run_py(self):
        """MODEL equals the MODEL string in scripts/local-coder/run.py."""
        run_py = _repo / "scripts" / "local-coder" / "run.py"
        text = run_py.read_text()
        match = re.search(r'^MODEL = "([^"]+)"', text, re.MULTILINE)
        assert match is not None
        assert match.group(1) == mod.MODEL


class TestImagePath:
    """Verify IMAGE_PATH appears in Dockerfile."""

    def test_image_path_in_dockerfile(self):
        """IMAGE_PATH appears in the Dockerfile as the target of COPY cli-config.json."""
        dockerfile = _repo / "scripts" / "local-coder" / "image" / "Dockerfile"
        text = dockerfile.read_text()
        assert mod.IMAGE_PATH in text
        assert re.search(
            r"COPY\s+cli-config\.json\s+" + re.escape(mod.IMAGE_PATH),
            text,
        )
