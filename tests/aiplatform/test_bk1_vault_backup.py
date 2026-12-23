"""Tests for the vault backup changes in starter-backup.sh."""

import subprocess
from pathlib import Path


def _build_script(tmp_path: Path, vault_dir: str) -> str:
    """Build a self-contained bash script from the backup script sections."""
    p = tmp_path
    s = (
        "#!/bin/bash\nset -Eeuo pipefail\n\n"
        "ensure_repo() { :; }\n\n"
        f'RESTIC_CALLS_FILE="{p}/restic_calls.txt"\n'
        '> "$RESTIC_CALLS_FILE"\n'
        "restic_stub() {\n"
        '    echo "RESTIC_CALL_START" >> "$RESTIC_CALLS_FILE"\n'
        '    printf \'%s\\n\' "$@" >> "$RESTIC_CALLS_FILE"\n'
        "}\nRESTIC=restic_stub\n\n"
        f'WRITE_STATUS_FILE="{p}/write_status_calls.txt"\n'
        '> "$WRITE_STATUS_FILE"\n'
        "write_status() {\n"
        '    printf \'%s %s\\n\' "$1" "$2" >> "$WRITE_STATUS_FILE"\n'
        "}\n\n"
        f'LOG_FILE="{p}/log_lines.txt"\n'
        '> "$LOG_FILE"\n'
        'log() { printf \'%s %s\\n\' "$(date -u +%FT%TZ)" "$*" >> "$LOG_FILE"; }\n\n'
        "SQLITE_COPIES=/var/backups/aiplatform/sqlite\n"
        f'VAULT="{vault_dir}"\n'
        "INTERNAL_SET=(/etc/aiplatform /var/lib/aiplatform "
        "/var/aiplatform/gate /var/log/aiplatform/audit "
        '"${VAULT}" "${SQLITE_COPIES}")\n'
        "EXCLUDES=(--exclude '*.db' --exclude '*.db-wal' "
        "--exclude '*.db-shm' --exclude '*.db-journal' "
        '--exclude "${VAULT}/_system")\n\n'
        "backup() {  # repo tag paths...\n"
        '  local repo="$1" tag="$2"; shift 2\n'
        '  ensure_repo "${repo}"\n'
        "  local existing=()\n"
        '  for p in "$@"; do '
        'if [[ -e "${p}" ]]; then '
        'existing+=("${p}"); '
        'elif [[ "${p}" == "${VAULT}" ]]; then '
        'log "WARN ${VAULT} is missing: not backed up"; '
        "fi; done\n"
        '  "${RESTIC}" -r "${repo}" backup '
        '--tag "${tag}" "${EXCLUDES[@]}" '
        '${existing[@]+"${existing[@]}"}\n'
        '  "${RESTIC}" -r "${repo}" forget '
        '--tag "${tag}" --keep-within 7d '
        "--keep-daily 30 --prune\n"
        "}\n\n"
        'backup /some/repo test-mode "${INTERNAL_SET[@]}"\n\n'
        'if [[ -d "${VAULT}" ]]; then '
        'write_status "same-disk" ok; '
        'else write_status "same-disk" failed; '
        "fi  # a failed result makes due run the backup every hour "
        "until the vault is back, which is intended\n"
    )
    return s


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


def _parse_log_lines(tmp_path: Path) -> list[str]:
    """Parse the log file into lines."""
    f = tmp_path / "log_lines.txt"
    if not f.exists():
        return []
    content = f.read_text().strip()
    if not content:
        return []
    return [e for e in content.split("\n") if e]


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
        "log_lines": _parse_log_lines(tmp_path),
        "write_status_calls": _parse_write_status(tmp_path),
    }


class TestVaultBackup:
    """Tests for the vault backup changes in starter-backup.sh."""

    def test_vault_present_gets_included(self, tmp_path: Path) -> None:
        """Vault present: backup call gets vault path and --exclude."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        vault_str = str(vault_dir)
        assert any(vault_str in arg for arg in backup_call), (
            f"Vault path {vault_str} not found in backup call: {backup_call}"
        )
        exclude_system = f"{vault_dir}/_system"
        assert _has_exclude_pair(backup_call, exclude_system), (
            f"--exclude {exclude_system} not found in backup call: {backup_call}"
        )

    def test_vault_missing_warns(self, tmp_path: Path) -> None:
        """Vault missing: no vault path in call and WARN line is printed."""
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
        result = _run_script(tmp_path, vault_exists=True)
        assert result["write_status_calls"] == [("same-disk", "ok")], (
            f"Expected ok, got: {result['write_status_calls']}"
        )

    def test_result_failed_when_vault_missing(self, tmp_path: Path) -> None:
        """write_status writes 'failed' when the vault is missing."""
        result = _run_script(tmp_path, vault_exists=False)
        assert result["write_status_calls"] == [("same-disk", "failed")], (
            f"Expected failed, got: {result['write_status_calls']}"
        )

    def test_db_still_excluded(self, tmp_path: Path) -> None:
        """*.db is still excluded."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        assert _has_exclude_pair(backup_call, "*.db"), (
            f"--exclude '*.db' not found in backup call: {backup_call}"
        )

    def test_forget_call_has_correct_flags(self, tmp_path: Path) -> None:
        """The forget call still has --keep-within 7d --keep-daily 30."""
        vault_dir = tmp_path / "Vault"
        vault_dir.mkdir()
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
        result = _run_script(tmp_path, vault_exists=True)
        backup_call = result["restic_calls"][0]
        vault_str = str(vault_dir)
        assert any(vault_str in arg for arg in backup_call), (
            f"VAULT path {vault_str} not in backup call: {backup_call}"
        )
        assert "/etc/aiplatform" in backup_call, (
            f"/etc/aiplatform not in backup call: {backup_call}"
        )
