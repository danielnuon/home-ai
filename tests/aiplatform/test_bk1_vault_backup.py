"""Tests for the vault backup changes in starter-backup.sh."""

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/phase0/starter-backup.sh"


def _assert_one_match(text: str, pattern: str, label: str) -> None:
    """Assert that pattern appears exactly once in text."""
    count = text.count(pattern)
    assert count == 1, f"{label} found {count} times (expected 1): {text!r}"


def _extract_config_lines(script_lines: list[str]) -> list[str]:
    """Extract config lines starting with SQLITE_COPIES=, VAULT=, INTERNAL_SET=, EXCLUDES=."""
    config_lines: list[str] = []
    for line in script_lines:
        stripped = line.strip()
        if (
            stripped.startswith("SQLITE_COPIES=")
            or stripped.startswith("VAULT=")
            or stripped.startswith("INTERNAL_SET=")
            or stripped.startswith("EXCLUDES=")
        ):
            config_lines.append(line)
    return config_lines


def _extract_log_line(script_lines: list[str]) -> str | None:
    """Extract the log() function line."""
    for line in script_lines:
        if line.strip().startswith("log() {"):
            return line
    return None


def _extract_backup_func(script_lines: list[str]) -> list[str]:
    """Extract the backup() function from first line to next line that is only }."""
    backup_func: list[str] = []
    in_backup = False
    for line in script_lines:
        if line.startswith("backup() {"):
            in_backup = True
        if in_backup:
            backup_func.append(line)
            if line.strip() == "}" and len(backup_func) > 1:
                break
    return backup_func


def _extract_main_func(script_lines: list[str]) -> list[str]:
    """Extract the main() function from first line to next line that is only }."""
    main_func: list[str] = []
    in_main = False
    for line in script_lines:
        if line.startswith("main() {"):
            in_main = True
        if in_main:
            main_func.append(line)
            if line.strip() == "}" and len(main_func) > 1:
                break
    return main_func


def _apply_replacements(line: str, replacements: dict[str, str]) -> str:
    """Apply path replacements to a single line."""
    for old, new in replacements.items():
        line = line.replace(old, new)
    return line


def _build_stubs(tmp_path: Path) -> list[str]:
    """Build the stub section of the test script."""
    parts: list[str] = []
    parts.append("#!/bin/bash")
    parts.append("set -Eeuo pipefail")
    parts.append("")
    parts.append("ensure_repo() { :; }")
    parts.append("")
    parts.append(f'RESTIC_CALLS_FILE="{tmp_path}/restic_calls.txt"')
    parts.append('> "$RESTIC_CALLS_FILE"')
    parts.append("restic_stub() {")
    parts.append('    echo "RESTIC_CALL_START" >> "$RESTIC_CALLS_FILE"')
    parts.append('    printf \'%s\\n\' "$@" >> "$RESTIC_CALLS_FILE"')
    parts.append("}")
    parts.append("RESTIC=restic_stub")
    parts.append("")
    parts.append(f'WRITE_STATUS_FILE="{tmp_path}/write_status_calls.txt"')
    parts.append('> "$WRITE_STATUS_FILE"')
    parts.append("write_status() {")
    parts.append('    printf \'%s %s\\n\' "$1" "$2" >> "$WRITE_STATUS_FILE"')
    parts.append("}")
    parts.append("")
    parts.append("mode=same-disk")
    parts.append("")
    return parts


def _build_config_section(config_lines: list[str], tmp_path: Path, vault_dir: str) -> list[str]:
    """Build the config section with path replacements."""
    vault_path = vault_dir
    sqlite_copies_path = str(tmp_path / "var_backups_aiplatform_sqlite")
    etc_aiplatform_path = str(tmp_path / "etc_aiplatform")
    var_lib_aiplatform_path = str(tmp_path / "var_lib_aiplatform")
    var_aiplatform_gate_path = str(tmp_path / "var_aiplatform_gate")
    var_log_aiplatform_audit_path = str(tmp_path / "var_log_aiplatform_audit")

    replacements = {
        "/Users/owner/Vault": vault_path,
        "/etc/aiplatform": etc_aiplatform_path,
        "/var/lib/aiplatform": var_lib_aiplatform_path,
        "/var/aiplatform/gate": var_aiplatform_gate_path,
        "/var/log/aiplatform/audit": var_log_aiplatform_audit_path,
        "/var/backups/aiplatform/sqlite": sqlite_copies_path,
    }

    parts: list[str] = []
    for line in config_lines:
        parts.append(_apply_replacements(line, replacements))
    parts.append("")
    return parts


def _build_main_section(tmp_path: Path) -> list[str]:
    """Build the main section with stubs and variables."""
    parts: list[str] = []
    parts.append("due() { return 0; }")
    parts.append("data_mounted() { return 1; }")
    parts.append("copy_databases() { :; }")
    parts.append("")
    parts.append(f'REPO_SAME_DISK="{tmp_path}/restic-same-disk"')
    parts.append(f'REPO_INTERNAL_OF_DATA="{tmp_path}/restic-of-working-drive"')
    parts.append(f'REPO_DATA_OF_INTERNAL="{tmp_path}/backups/restic-of-internal"')
    parts.append(f'DATA="{tmp_path}/data"')
    parts.append("CRITICAL_SET_LIMIT_GB=100")
    parts.append(f'STATUS_DIR="{tmp_path}/status"')
    parts.append('STATUS="${STATUS_DIR}/starter-backup-last.json"')
    parts.append("")
    return parts


def _build_script(tmp_path: Path, vault_dir: str) -> str:
    """Build a self-contained bash script from the backup script sections."""
    script_text = SCRIPT.read_text()
    script_lines = script_text.split("\n")

    # Extract sections from the actual script
    config_lines = _extract_config_lines(script_lines)
    log_line = _extract_log_line(script_lines)
    backup_func = _extract_backup_func(script_lines)
    main_func = _extract_main_func(script_lines)

    # Build the test script
    parts: list[str] = []
    parts.extend(_build_stubs(tmp_path))
    parts.extend(_build_config_section(config_lines, tmp_path, vault_dir))

    # Log line (prints to stdout)
    if log_line:
        parts.append(log_line)
    parts.append("")

    # Backup function
    for line in backup_func:
        parts.append(line)
    parts.append("")

    # Main section with stubs
    parts.extend(_build_main_section(tmp_path))

    # Main function
    for line in main_func:
        parts.append(line)
    parts.append("")

    # Call main
    parts.append('main "$@"')
    parts.append("")

    return "\n".join(parts)


def _parse_restic_calls(tmp_path: Path) -> list[list[str]]:
    """Parse the RESTIC calls file into grouped invocations."""
    f = tmp_path / "restic_calls.txt"
    if not f.exists():
        return []
    content = f.read_text().strip()
    if not content:
        return []
    lines_list = content.split("\n")
    restic_calls: list[list[str]] = []
    current: list[str] = []
    for line in lines_list:
        if line == "RESTIC_CALL_START":
            if current:
                restic_calls.append(current)
            current = []
        else:
            current.append(line)
    if current:
        restic_calls.append(current)
    return restic_calls


def _parse_log_lines(stdout: str) -> list[str]:
    """Parse log lines from stdout."""
    return [e for e in stdout.split("\n") if e]


def _parse_write_status(tmp_path: Path) -> list[tuple[str, str]]:
    """Parse the write_status file into (mode, result) tuples."""
    f = tmp_path / "write_status_calls.txt"
    if not f.exists():
        return []
    content = f.read_text().strip()
    if not content:
        return []
    return [tuple(e.split(" ", 1)) for e in content.split("\n") if e]


def _has_exclude_pair(call_args: list[str], exclude_val: str) -> bool:
    """Check if call_args contains --exclude followed by exclude_val."""
    for idx, arg in enumerate(call_args):
        if arg == "--exclude" and idx + 1 < len(call_args) and call_args[idx + 1] == exclude_val:
            return True
    return False


def _get_path_args(call_args: list[str]) -> list[str]:
    """Get the path arguments from a RESTIC call."""
    try:
        tag_idx = call_args.index("--tag")
    except ValueError:
        return []
    after_tag = call_args[tag_idx + 2 :]
    paths: list[str] = []
    idx = 0
    while idx < len(after_tag):
        if after_tag[idx] == "--exclude":
            idx += 2
        else:
            paths.append(after_tag[idx])
            idx += 1
    return paths


def _run_script(tmp_path: Path, vault_exists: bool) -> dict:
    """Run a copy of the relevant script sections with a stub RESTIC."""
    vault_dir = str(tmp_path / "Vault") if vault_exists else str(tmp_path / "Vault_missing")
    script_text = _build_script(tmp_path, vault_dir)
    script_file = tmp_path / "test_script.sh"
    script_file.write_text(script_text)
    result = subprocess.run(
        ["bash", str(script_file)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Script failed: {result.stderr}"
    return {
        "restic_calls": _parse_restic_calls(tmp_path),
        "log_lines": _parse_log_lines(result.stdout),
        "write_status_calls": _parse_write_status(tmp_path),
    }


class TestVaultBackup:
    """Tests for the vault backup changes in starter-backup.sh."""

    def test_vault_present_gets_included(self, tmp_path: Path) -> None:
        """Vault present: backup call gets vault path and --exclude."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        # Create all INTERNAL_SET paths so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        vault_str = str(vault_dir)
        assert any(vault_str in arg for arg in backup_call), (
            f"Vault path {vault_str} not found in backup call: {backup_call}"
        )
        for pattern in (f"{vault_dir}/_system/*", f"!{vault_dir}/_system/changes"):
            assert _has_exclude_pair(backup_call, pattern), (
                f"--exclude {pattern} not found in backup call: {backup_call}"
            )

    def test_vault_missing_warns(self, tmp_path: Path) -> None:
        """Vault missing: no vault path in call and WARN line is printed."""
        # Create all INTERNAL_SET paths except Vault so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=False)
        vault_dir = tmp_path / "Vault_missing"
        vault_str = str(vault_dir)
        backup_call = result["restic_calls"][0]
        path_args = _get_path_args(backup_call)
        assert not any(vault_str in arg for arg in path_args), (
            f"Vault path {vault_str} should not be in path args: {path_args}"
        )
        warn_found = any("WARN" in line and "missing" in line for line in result["log_lines"])
        assert warn_found, f"WARN line not found in log: {result['log_lines']}"

    def test_result_ok_when_vault_present(self, tmp_path: Path) -> None:
        """write_status writes 'ok' when the vault is a folder."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        # Create all INTERNAL_SET paths so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        assert result["write_status_calls"] == [("same-disk", "ok")], (
            f"Expected ok, got: {result['write_status_calls']}"
        )

    def test_result_failed_when_vault_missing(self, tmp_path: Path) -> None:
        """write_status writes 'failed' when the vault is missing."""
        # Create all INTERNAL_SET paths except Vault so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=False)
        assert result["write_status_calls"] == [("same-disk", "failed")], (
            f"Expected failed, got: {result['write_status_calls']}"
        )

    def test_db_still_excluded(self, tmp_path: Path) -> None:
        """*.db is still excluded."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        # Create all INTERNAL_SET paths so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        assert _has_exclude_pair(backup_call, "*.db"), (
            f"--exclude '*.db' not found in backup call: {backup_call}"
        )

    def test_forget_call_has_correct_flags(self, tmp_path: Path) -> None:
        """The forget call still has --keep-within 7d --keep-daily 30."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        # Create all INTERNAL_SET paths so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        forget_call = result["restic_calls"][1]
        assert "--keep-within" in forget_call, (
            f"--keep-within not found in forget call: {forget_call}"
        )
        assert "7d" in forget_call, f"7d not found in forget call: {forget_call}"
        assert "--keep-daily" in forget_call, (
            f"--keep-daily not found in forget call: {forget_call}"
        )
        assert "30" in forget_call, f"30 not found in forget call: {forget_call}"

    def test_internal_set_passed_in_same_disk_mode(self, tmp_path: Path) -> None:
        """In the script's text main still passes INTERNAL_SET in same-disk mode."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        # Create all INTERNAL_SET paths so they exist for the backup check
        (tmp_path / "etc_aiplatform").mkdir()
        (tmp_path / "var_lib_aiplatform").mkdir()
        (tmp_path / "var_aiplatform_gate").mkdir()
        (tmp_path / "var_log_aiplatform_audit").mkdir()
        (tmp_path / "var_backups_aiplatform_sqlite").mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        vault_str = str(vault_dir)
        assert any(vault_str in arg for arg in backup_call), (
            f"VAULT path {vault_str} not in backup call: {backup_call}"
        )
        assert str(tmp_path / "etc_aiplatform") in backup_call, (
            f"/etc/aiplatform not in backup call: {backup_call}"
        )
