"""Tests for Pre-Flight Health Diagnostics and SQLite WAL Mode (Ticket 01)."""

from pathlib import Path
from unittest.mock import patch

from core.infra.db_connection import SQLiteConnectionManager
from core.infra.session_repo import SessionRepository
from core.infra.preflight_diagnostics import (
    PreFlightHealthChecker,
    PreFlightReport,
    HealthStatus,
)


def test_sqlite_connection_uses_wal_and_normal_sync(tmp_path: Path) -> None:
    """Verify SQLiteConnectionManager sets WAL mode and NORMAL synchronous."""
    db_path = tmp_path / "test_cache.db"
    manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    conn = manager.get_connection()
    try:
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        sync_mode = conn.execute("PRAGMA synchronous;").fetchone()[0]

        assert journal_mode.upper() == "WAL"
        # In SQLite, PRAGMA synchronous NORMAL returns 1
        assert sync_mode in (1, "1", "NORMAL")
    finally:
        conn.close()


def test_preflight_health_checker_all_healthy(tmp_path: Path) -> None:
    """Verify PreFlightHealthChecker returns overall OK when all components are healthy."""
    db_path = tmp_path / "healthy.db"
    real_schema = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"
    if real_schema.exists():
        schema_path = real_schema
    else:
        schema_path = tmp_path / "db_schema.sql"
        schema_path.write_text(
            "CREATE TABLE staging_data (id INTEGER PRIMARY KEY);", encoding="utf-8"
        )

    manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    manager.init_db(schema_path)

    template_path = tmp_path / "Master_Report.xlsx"
    template_path.write_bytes(b"PK\x03\x04mock_excel_bytes")

    checker = PreFlightHealthChecker(
        db_manager=manager,
        template_path=template_path,
        network_drives=["C"],
        timeout_seconds=2.5,
    )

    report: PreFlightReport = checker.run_diagnostics()

    assert isinstance(report, PreFlightReport)
    assert report.is_healthy is True
    assert report.database.status == HealthStatus.OK
    assert report.template.status == HealthStatus.OK
    assert "C" in report.network_drives
    assert report.network_drives["C"].status == HealthStatus.OK


def test_preflight_health_checker_with_session_repository(tmp_path: Path) -> None:
    """Verify PreFlightHealthChecker works when passed a SessionRepository (from Bootstrap)."""
    db_path = tmp_path / "repo.db"
    real_schema = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"

    repo = SessionRepository(db_path, real_schema, {"database": {"timeout": 5.0}})

    checker = PreFlightHealthChecker(
        db_manager=repo,
        template_path=tmp_path / "Master_Report.xlsx",
        network_drives=["C"],
    )

    db_health = checker.check_database()
    assert db_health.status == HealthStatus.OK


def test_preflight_health_checker_detects_network_timeout(tmp_path: Path) -> None:
    """Verify PreFlightHealthChecker handles degraded or unreachable network shares."""
    db_path = tmp_path / "test.db"
    manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})

    checker = PreFlightHealthChecker(
        db_manager=manager,
        template_path=tmp_path / "non_existent_template.xlsx",
        network_drives=["Z", "Q"],
        timeout_seconds=0.1,
    )

    with patch("core.infra.preflight_diagnostics.path_exists_with_timeout", return_value=False):
        report = checker.run_diagnostics()

    assert report.is_healthy is False
    assert report.network_drives["Z"].status == HealthStatus.DEGRADED
    assert report.template.status == HealthStatus.ERROR
