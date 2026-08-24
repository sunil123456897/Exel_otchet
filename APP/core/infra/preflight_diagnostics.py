"""Pre-flight health diagnostics module for Master-Report startup."""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.infra.utils import path_exists_with_timeout

logger = logging.getLogger("PreFlightHealth")


class HealthStatus(str, enum.Enum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    ERROR = "ERROR"


@dataclass
class ComponentHealth:
    name: str
    status: HealthStatus
    message: str = ""
    details: Optional[str] = None


@dataclass
class PreFlightReport:
    database: ComponentHealth
    template: ComponentHealth
    network_drives: Dict[str, ComponentHealth] = field(default_factory=dict)

    @property
    def is_healthy(self) -> bool:
        if self.database.status == HealthStatus.ERROR:
            return False
        if self.template.status == HealthStatus.ERROR:
            return False
        if any(d.status == HealthStatus.ERROR for d in self.network_drives.values()):
            return False
        return True


class PreFlightHealthChecker:
    """Performs proactive startup sanity checks across database, templates, and network."""

    def __init__(
        self,
        db_manager: Any,
        template_path: Path,
        network_drives: Optional[List[str]] = None,
        timeout_seconds: float = 2.5,
    ) -> None:
        self.db_manager = db_manager
        self.template_path = Path(template_path)
        self.network_drives = network_drives or ["Q", "Z"]
        self.timeout_seconds = timeout_seconds

    def _get_connection(self) -> Any:
        if hasattr(self.db_manager, "get_connection") and callable(self.db_manager.get_connection):
            return self.db_manager.get_connection()
        if hasattr(self.db_manager, "connection_manager"):
            cm = self.db_manager.connection_manager
            if hasattr(cm, "get_connection") and callable(cm.get_connection):
                return cm.get_connection()
        if hasattr(self.db_manager, "_get_connection") and callable(
            self.db_manager._get_connection
        ):
            return self.db_manager._get_connection()
        raise AttributeError(f"{type(self.db_manager).__name__} has no get_connection method")

    def check_database(self) -> ComponentHealth:
        try:
            conn = self._get_connection()
            try:
                row = conn.execute("PRAGMA quick_check;").fetchone()
                msg = row[0] if row else "unknown"
                if msg == "ok":
                    return ComponentHealth(
                        name="Database",
                        status=HealthStatus.OK,
                        message="SQLite WAL database is healthy",
                    )
                return ComponentHealth(
                    name="Database",
                    status=HealthStatus.ERROR,
                    message=f"Integrity check failed: {msg}",
                )
            finally:
                conn.close()
        except Exception as e:
            logger.error("Preflight database check failed: %s", e, exc_info=True)
            return ComponentHealth(
                name="Database",
                status=HealthStatus.ERROR,
                message=f"Database connection failed: {e}",
            )

    def check_template(self) -> ComponentHealth:
        try:
            if not self.template_path.exists():
                return ComponentHealth(
                    name="Template",
                    status=HealthStatus.ERROR,
                    message=f"Template file not found: {self.template_path.name}",
                )
            if self.template_path.stat().st_size == 0:
                return ComponentHealth(
                    name="Template",
                    status=HealthStatus.ERROR,
                    message=f"Template file is empty: {self.template_path.name}",
                )
            return ComponentHealth(
                name="Template",
                status=HealthStatus.OK,
                message="Template workbook is available",
            )
        except Exception as e:
            return ComponentHealth(
                name="Template",
                status=HealthStatus.ERROR,
                message=f"Error inspecting template: {e}",
            )

    def check_network_drive(self, drive_letter: str) -> ComponentHealth:
        root_path = Path(f"{drive_letter}:\\")
        try:
            exists = path_exists_with_timeout(root_path, timeout=self.timeout_seconds)
            if exists:
                return ComponentHealth(
                    name=f"Drive {drive_letter}:",
                    status=HealthStatus.OK,
                    message="Network drive online",
                )
            return ComponentHealth(
                name=f"Drive {drive_letter}:",
                status=HealthStatus.DEGRADED,
                message="Network drive unreachable or offline",
            )
        except Exception as e:
            return ComponentHealth(
                name=f"Drive {drive_letter}:",
                status=HealthStatus.DEGRADED,
                message=f"Timeout or access error: {e}",
            )

    def run_diagnostics(self) -> PreFlightReport:
        db_health = self.check_database()
        template_health = self.check_template()

        network_health: Dict[str, ComponentHealth] = {}
        for d in self.network_drives:
            network_health[d] = self.check_network_drive(d)

        return PreFlightReport(
            database=db_health,
            template=template_health,
            network_drives=network_health,
        )
