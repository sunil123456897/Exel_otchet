"""Unit tests for core.infra.excel_backup."""

from __future__ import annotations

from pathlib import Path
import time

from core.infra.excel_backup import (
    backup_existing_excel_output,
    resolve_excel_backup_keep,
)


def test_resolve_excel_backup_keep() -> None:
    """Verify backup retention resolution."""
    assert resolve_excel_backup_keep(10) == 10
    assert resolve_excel_backup_keep("5") == 5
    assert resolve_excel_backup_keep(0) == 1
    assert resolve_excel_backup_keep(-5) == 1
    assert resolve_excel_backup_keep(None, default=10) == 10
    assert resolve_excel_backup_keep("invalid", default=8) == 8


def test_backup_existing_excel_output_success(tmp_path: Path) -> None:
    """Verify backup creation for an existing file."""
    source_file = tmp_path / "financial_report.xlsx"
    source_file.write_text("dummy excel content")

    backup_path = backup_existing_excel_output(source_file)
    assert backup_path is not None
    assert backup_path.exists()
    assert backup_path.read_text() == "dummy excel content"
    assert "financial_report" in backup_path.parent.name
    assert "excel_outputs" in str(backup_path)


def test_backup_nonexistent_or_lock_file(tmp_path: Path) -> None:
    """Verify nonexistent and lock files (~$...) are ignored."""
    nonexistent = tmp_path / "does_not_exist.xlsx"
    assert backup_existing_excel_output(nonexistent) is None

    lock_file = tmp_path / "~$temp_lock.xlsx"
    lock_file.write_text("lock")
    assert backup_existing_excel_output(lock_file) is None


def test_backup_pruning(tmp_path: Path) -> None:
    """Verify older backups are pruned when exceeding keep limit."""
    source_file = tmp_path / "prune_test.xlsx"
    source_file.write_text("v0")

    backup_root = tmp_path / "backups_root"

    # Create 5 backups with keep=3
    created: list[Path] = []
    for i in range(5):
        source_file.write_text(f"v{i}")
        time.sleep(0.01)
        bp = backup_existing_excel_output(
            source_file,
            backup_root=backup_root,
            keep=3,
        )
        assert bp is not None
        created.append(bp)

    backup_dir = backup_root / "excel_outputs" / source_file.stem
    remaining = sorted(p for p in backup_dir.iterdir() if p.is_file())
    assert len(remaining) == 3
    # The oldest 2 should be gone
    assert not created[0].exists()
    assert not created[1].exists()
    # The newest 3 should exist
    assert created[2].exists()
    assert created[3].exists()
    assert created[4].exists()
