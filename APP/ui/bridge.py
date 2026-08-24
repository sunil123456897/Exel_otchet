"""Bridge connecting Modern UI State with Master-Report Backend Services."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

_APP_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _APP_DIR.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from core.bootstrap import Bootstrap
from core.app_controller import AppController
from core.infra.config_controller import ConfigController
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.event_queue import (
    WorkerEventQueue,
    PipelineProgressEvent,
    LogMessageEvent,
    StatusChangedEvent,
    OperationCompletedEvent,
)
from core.infra.utils import open_path
from ui.state import AppState

logger = logging.getLogger("UIBridge")


class BackendBridge:
    """Orchestrates operations between Modern UI AppState and Core Services."""

    def __init__(self, state: AppState) -> None:
        self.state = state
        self.app_root = _APP_DIR
        self.config_path = self.app_root / "config.yaml"
        self.event_queue = WorkerEventQueue()
        self.event_queue.subscribe(self._handle_worker_event)

        # Initialize Backend Core
        self.cfg_ctl: ConfigController
        self.app_ctl: AppController
        self.db: Any
        self.alias_repo: CustomerAliasRepository

        self._init_backend()

    def _handle_worker_event(self, event: Any) -> None:
        if isinstance(event, PipelineProgressEvent):
            self.state.progress_value = event.percentage
            if event.message:
                self.state.status_message = event.message
            if event.current_file:
                self.state.current_file_info = event.current_file
            self.state.notify()
        elif isinstance(event, LogMessageEvent):
            self.state.append_log(f"[{event.level}] {event.message}")
        elif isinstance(event, StatusChangedEvent):
            self.state.is_busy = event.is_busy
            if event.operation_name:
                self.state.current_operation_name = event.operation_name
            if event.status_message:
                self.state.status_message = event.status_message
            self.state.notify()
        elif isinstance(event, OperationCompletedEvent):
            self.state.is_busy = False
            self.state.progress_value = 0.0
            self.state.status_message = event.message
            if event.output_path:
                self.state.last_output_path = event.output_path
            self.state.notify()

    def _init_backend(self) -> None:
        """Bootstrap the core application dependencies."""
        try:
            cfg_ctl, app_ctl, db = Bootstrap.setup(self.app_root, str(self.config_path))
            if cfg_ctl is None or app_ctl is None or db is None:
                raise RuntimeError("Bootstrap returned incomplete components")
            self.cfg_ctl = cfg_ctl
            self.app_ctl = app_ctl
            self.db = db
            self.alias_repo = getattr(self.app_ctl, "alias_repo", None) or CustomerAliasRepository(
                self.db
            )
            if hasattr(self.app_ctl, "event_queue") and self.app_ctl.event_queue:
                from core.infra.event_queue import PipelineProgressEvent

                def _handle_event(ev: Any) -> None:
                    if isinstance(ev, PipelineProgressEvent):
                        self.state.update_progress(ev.percentage)

                self.app_ctl.event_queue.subscribe(_handle_event)
            self.refresh_network_and_employees()
        except Exception as e:
            logger.critical("Failed to bootstrap backend: %s", e, exc_info=True)
            self.state.show_toast(f"Ошибка инициализации ядра: {e}", "error")

    def refresh_network_and_employees(self) -> None:
        """Scan network drives, run pre-flight diagnostics, and discover employee files."""

        def _task() -> None:
            try:
                drive_letters = self.cfg_ctl.config.get("network", {}).get(
                    "drive_letters", ["Q", "Z"]
                )
                from core.infra.preflight_diagnostics import PreFlightHealthChecker, HealthStatus

                template_path = Path(
                    self.cfg_ctl.config.get("paths", {}).get("master_file", "Master_Report.xlsx")
                )
                if not template_path.is_absolute():
                    template_path = self.app_root.parent / template_path

                checker = PreFlightHealthChecker(
                    db_manager=self.db,
                    template_path=template_path,
                    network_drives=drive_letters,
                    timeout_seconds=2.5,
                )
                report = checker.run_diagnostics()
                self.state.preflight_report = report

                drive_status = {}
                for d, comp in report.network_drives.items():
                    drive_status[d] = comp.status == HealthStatus.OK
                self.state.network_drive_status = drive_status

                # Load employee map from discovery service
                emp_map = self.app_ctl._get_employees_map(allow_network_scan=False)
                self.state.employees_map = emp_map
                self.state.notify()
            except Exception as e:
                logger.error("Error refreshing employees/drives/diagnostics: %s", e)

        threading.Thread(target=_task, daemon=True).start()

    # ──────────────────────────────────────────────────────────
    # 1. Consolidation (Master Report / Curators)
    # ──────────────────────────────────────────────────────────

    def run_consolidation(self) -> None:
        """Run consolidation for single day or period."""
        if self.state.is_busy:
            return

        curator = None if self.state.selected_curator == "all" else self.state.selected_curator
        curator_title = {
            "all": "Общий отчет",
            "boris": "Отчет Бориса",
            "ivan": "Отчет Ивана",
        }.get(self.state.selected_curator, "Консолидация")

        self.state.start_operation(f"Консолидация ({curator_title})")

        def _on_progress(pct: float) -> None:
            self.state.update_progress(pct)

        def _on_current_file(filename: str, idx: int, total: int) -> None:
            self.state.update_progress(
                self.state.progress_value * 100,
                file_info=f"Файл {idx}/{total}: {filename}",
            )

        def _on_complete(success: bool, msg: str, output_path: Optional[Path]) -> None:
            self.state.end_operation(success, msg, output_path)

        def _worker() -> None:
            try:
                if self.state.period_mode:
                    self.app_ctl.run_consolidation_month(
                        start_date=self.state.start_date,
                        end_date=self.state.end_date,
                        on_progress=_on_progress,
                        on_complete=_on_complete,
                        curator=curator,
                        cancel_event=self.state.cancel_event,
                        on_current_file=_on_current_file,
                    )
                else:
                    self.app_ctl.run_consolidation(
                        selected_date=self.state.target_date,
                        on_progress=_on_progress,
                        on_complete=_on_complete,
                        curator=curator,
                        cancel_event=self.state.cancel_event,
                        on_current_file=_on_current_file,
                    )
            except Exception as e:
                logger.exception("Consolidation worker error: %s", e)
                self.state.end_operation(False, f"Ошибка консолидации: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    # ──────────────────────────────────────────────────────────
    # 2. RSCH (Bank accounts control report)
    # ──────────────────────────────────────────────────────────

    def run_rsch(self, sources: List[Path], output_dir: Optional[Path] = None) -> None:
        """Build RSCH report from source workbooks."""
        if self.state.is_busy:
            return

        if not sources:
            self.state.show_toast("Выберите хотя бы один файл или папку РСЧ", "warning")
            return

        self.state.start_operation("Сборка отчета РСЧ")

        out_path = (
            output_dir or self.app_root / "output"
        ) / f"РСЧ_{self.state.target_date.strftime('%d.%m.%Y')}.xlsx"

        def _on_progress(pct: float) -> None:
            self.state.update_progress(pct)

        def _on_complete(success: bool, msg: str, output_path: Optional[Path]) -> None:
            self.state.end_operation(success, msg, output_path)

        def _worker() -> None:
            try:
                self.app_ctl.run_rsch_report(
                    source_paths=sources,
                    output_path=out_path,
                    selected_date=self.state.target_date,
                    on_complete=_on_complete,
                    cancel_event=self.state.cancel_event,
                    on_progress=_on_progress,
                )
            except Exception as e:
                logger.exception("RSCH worker error: %s", e)
                self.state.end_operation(False, f"Ошибка РСЧ: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    # ──────────────────────────────────────────────────────────
    # 3. Reconciliation (Сверка)
    # ──────────────────────────────────────────────────────────

    def run_reconciliation(
        self, master_paths: Dict[str, Path], rsch_path: Path, output_path: Path
    ) -> None:
        """Run discrepancy reconciliation."""
        if self.state.is_busy:
            return

        self.state.start_operation("Сверка Master vs РСЧ")

        def _on_complete(success: bool, msg: str, out_p: Optional[Path]) -> None:
            self.state.end_operation(success, msg, out_p)

        def _worker() -> None:
            try:
                self.app_ctl.run_reconciliation_report(
                    master_paths=master_paths,
                    rsch_path=rsch_path,
                    output_path=output_path,
                    selected_date=self.state.target_date,
                    on_complete=_on_complete,
                    cancel_event=self.state.cancel_event,
                )
            except Exception as e:
                logger.exception("Reconciliation worker error: %s", e)
                self.state.end_operation(False, f"Ошибка сверки: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    # ──────────────────────────────────────────────────────────
    # 4. Customer Aliases CRUD
    # ──────────────────────────────────────────────────────────

    def get_all_aliases(self) -> List[Dict[str, Any]]:
        """Fetch all customer aliases from SQLite."""
        try:
            aliases = self.alias_repo.get_all_aliases()
            return [
                {
                    "id": a.id,
                    "master_customer": a.master_customer,
                    "rsch_customer": a.rsch_customer,
                    "notes": a.notes,
                }
                for a in aliases
            ]
        except Exception as e:
            logger.error("Error fetching aliases: %s", e)
            return []

    def save_alias(self, master_name: str, rsch_name: str, notes: str = "") -> bool:
        try:
            self.alias_repo.add_alias(master_name, rsch_name, notes)
            self.state.show_toast(f"Алиас '{master_name}' сохранен", "success")
            return True
        except Exception as e:
            self.state.show_toast(f"Ошибка сохранения алиаса: {e}", "error")
            return False

    def update_alias(
        self,
        alias_id: int,
        master_name: str,
        rsch_name: str,
        notes: str = "",
    ) -> bool:
        try:
            self.alias_repo.update_alias(alias_id, master_name, rsch_name, notes)
            self.state.show_toast("Алиас обновлен", "success")
            return True
        except Exception as e:
            self.state.show_toast(f"Ошибка обновления алиаса: {e}", "error")
            return False

    def search_aliases(self, query: str = "", limit: int = 100) -> List[Dict[str, Any]]:
        try:
            aliases = self.alias_repo.search_aliases(query=query, limit=limit)
            return [
                {
                    "id": a.id,
                    "master_customer": a.master_customer,
                    "rsch_customer": a.rsch_customer,
                    "notes": a.notes,
                }
                for a in aliases
            ]
        except Exception as e:
            logger.error("Error searching aliases: %s", e)
            return []

    def delete_alias(self, alias_id: int) -> bool:
        try:
            self.alias_repo.delete_alias(alias_id)
            self.state.show_toast("Алиас удален", "info")
            return True
        except Exception as e:
            self.state.show_toast(f"Ошибка удаления: {e}", "error")
            return False

    # ──────────────────────────────────────────────────────────
    # 5. Configuration Management (Encapsulated)
    # ──────────────────────────────────────────────────────────

    def get_paths_config(self) -> Dict[str, Any]:
        """Retrieve paths section from configuration."""
        if hasattr(self, "cfg_ctl") and self.cfg_ctl and hasattr(self.cfg_ctl, "config"):
            return dict(self.cfg_ctl.config.get("paths", {}))
        return {}

    def get_network_config(self) -> Dict[str, Any]:
        """Retrieve network section from configuration."""
        if hasattr(self, "cfg_ctl") and self.cfg_ctl and hasattr(self.cfg_ctl, "config"):
            return dict(self.cfg_ctl.config.get("network", {}))
        return {}

    def get_backup_config(self) -> Dict[str, Any]:
        """Retrieve backup section from configuration."""
        if hasattr(self, "cfg_ctl") and self.cfg_ctl and hasattr(self.cfg_ctl, "config"):
            return dict(self.cfg_ctl.config.get("backup", {}))
        return {}

    def save_app_settings(
        self,
        master_file: Optional[str] = None,
        output_dir: Optional[str] = None,
        backup_keep: Optional[int] = None,
        drive_letters: Optional[List[str]] = None,
    ) -> bool:
        """Atomically update application configuration settings."""
        try:
            if not hasattr(self, "cfg_ctl") or not self.cfg_ctl:
                return False
            cfg = dict(self.cfg_ctl.config) if hasattr(self.cfg_ctl, "config") else {}
            if master_file is not None:
                cfg.setdefault("paths", {})["master_file"] = master_file.strip()
            if output_dir is not None:
                cfg.setdefault("paths", {})["output_dir"] = output_dir.strip()
            if backup_keep is not None:
                cfg.setdefault("backup", {})["excel_keep"] = int(backup_keep)
            if drive_letters is not None:
                cfg.setdefault("network", {})["drive_letters"] = [
                    d.strip().upper() for d in drive_letters if d.strip()
                ]
            self.cfg_ctl.save_config(cfg)
            self.refresh_network_and_employees()
            return True
        except Exception as e:
            logger.error("Error saving app settings: %s", e)
            return False

    # ──────────────────────────────────────────────────────────
    # 6. Employees Management (YAML)
    # ──────────────────────────────────────────────────────────

    def add_employee_with_file(self, emp_name: str, file_path: str = "") -> bool:
        """Add or update employee and optional file path in employees.yaml."""
        try:
            emp_name = emp_name.strip()
            if not emp_name:
                self.state.show_toast("Имя сотрудника не может быть пустым", "warning")
                return False
            if hasattr(self, "cfg_ctl") and self.cfg_ctl:
                self.cfg_ctl.add_employee(emp_name)
                if file_path and file_path.strip():
                    self.cfg_ctl.attach_files(emp_name, [file_path.strip()], append=True)
            self.refresh_network_and_employees()
            self.state.show_toast(f"Сотрудник '{emp_name}' успешно сохранен", "success")
            return True
        except Exception as e:
            logger.error("Error adding employee: %s", e)
            self.state.show_toast(f"Ошибка сохранения сотрудника: {e}", "error")
            return False

    def delete_employee(self, emp_name: str) -> bool:
        """Remove employee from employees.yaml."""
        try:
            if hasattr(self, "cfg_ctl") and self.cfg_ctl:
                self.cfg_ctl.delete_employee(emp_name)
            self.refresh_network_and_employees()
            self.state.show_toast(f"Сотрудник '{emp_name}' удален", "info")
            return True
        except Exception as e:
            logger.error("Error deleting employee: %s", e)
            self.state.show_toast(f"Ошибка удаления сотрудника: {e}", "error")
            return False

    # ──────────────────────────────────────────────────────────
    # 6. Diagnostics & DB Maintenance
    # ──────────────────────────────────────────────────────────

    def get_integrity_warning(self) -> Optional[str]:
        """Return integrity warning surfaced during bootstrap if any."""
        return getattr(Bootstrap, "_integrity_warning", None)

    def check_db_integrity(self) -> tuple[bool, str]:
        try:
            conn_mgr = getattr(self.app_ctl.persistence, "connection_manager", None)
            if conn_mgr:
                ok, message = conn_mgr.check_integrity()
                return bool(ok), str(message)
            return True, "OK"
        except Exception as e:
            return False, str(e)

    def vacuum_db(self) -> None:
        """Run SQLite vacuum and purge old sessions."""

        def _task() -> None:
            self.state.start_operation("Оптимизация базы данных")
            try:
                if hasattr(self.app_ctl.persistence, "purge_old_sessions"):
                    self.app_ctl.persistence.purge_old_sessions(max_age_days=14)
                conn = self.db.get_connection()
                try:
                    conn.execute("VACUUM;")
                    conn.commit()
                finally:
                    conn.close()
                self.state.end_operation(True, "База данных успешно оптимизирована")
            except Exception as e:
                self.state.end_operation(False, f"Ошибка оптимизации: {e}")

        threading.Thread(target=_task, daemon=True).start()

    def export_diagnostic_package(self) -> Optional[Path]:
        """Build support diagnostic ZIP package (sanitized, no PII)."""
        try:
            import datetime as _dt_diag
            from tools.diagnostic_package import build_diagnostic_package

            timestamp = _dt_diag.datetime.now().strftime("%Y%m%d_%H%M%S")
            out_dir = self.app_root / "output"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_zip = out_dir / f"diagnostic_package_{timestamp}.zip"
            build_diagnostic_package(out_zip, repo_root=_REPO_ROOT)
            self.state.show_toast(f"Диагностический архив создан: {out_zip.name}", "success")
            return out_zip
        except Exception as e:
            logger.error("Error creating diagnostic package: %s", e)
            self.state.show_toast(f"Ошибка создания диагностического пакета: {e}", "error")
            return None

    def open_file(self, path: Path | str) -> None:
        """Open generated Excel file in default Windows app."""
        try:
            open_path(str(path))
        except Exception as e:
            self.state.show_toast(f"Не удалось открыть файл: {e}", "error")

    def open_folder(self, path: Path | str) -> None:
        """Reveal file or folder in Windows Explorer."""
        try:
            p = Path(path).resolve()
            if p.is_file():
                subprocess.Popen(["explorer", f"/select,{p}"])
            elif p.is_dir():
                subprocess.Popen(["explorer", str(p)])
        except Exception as e:
            self.state.show_toast(f"Не удалось открыть папку: {e}", "error")

    def get_suggested_reconciliation_files(self) -> tuple[Optional[Path], Optional[Path]]:
        """Find the most recently generated Master and RSCH reports."""
        from core.infra.path_resolver import find_suggested_reconciliation_files

        search_dirs = [self.app_root / "output", _REPO_ROOT / "output", self.app_root, _REPO_ROOT]
        return find_suggested_reconciliation_files(search_dirs)

    def inspect_universal_file(
        self, file_path: Path, sheet_name: Optional[str] = None
    ) -> tuple[list[str], list[str], dict[str, Optional[str]]]:
        """Inspect sheets and columns of any arbitrary Excel/CSV table."""
        from core.infra.universal_mapper import inspect_table_headers, auto_detect_columns

        sheets, headers, _ = inspect_table_headers(file_path, sheet_name)
        auto_mapped = auto_detect_columns(headers)
        return sheets, headers, auto_mapped

    def run_universal_reconciliation_task(
        self,
        source_a: Any,  # TableSourceSpec
        source_b: Any,  # TableSourceSpec
        tolerance: str | float = "0.00",
        output_path: Optional[Path] = None,
    ) -> None:
        """Run universal two-table reconciliation asynchronously in a background thread."""
        if self.state.is_busy:
            self.state.show_toast("Операция уже выполняется", "warning")
            return

        self.state.start_operation("Универсальная сверка таблиц")

        def _task() -> None:
            try:
                import datetime as _dt_u
                from core.services.pipelines import (
                    UniversalMapperPipeline,
                    UniversalReconciliationRequest,
                )

                ts = _dt_u.datetime.now().strftime("%Y%m%d_%H%M%S")
                out_p = output_path or (
                    self.app_root / "output" / f"Универсальная_Сверка_{ts}.xlsx"
                )

                pipeline = UniversalMapperPipeline(event_queue=self.event_queue)
                req = UniversalReconciliationRequest(
                    source_a=source_a,
                    source_b=source_b,
                    tolerance=tolerance,
                    output_path=out_p,
                    alias_repo=self.alias_repo,
                )

                res = pipeline.execute(req)

                if res.success and res.summary:
                    self.state.universal_last_result = res.summary
                    msg = (
                        f"Сверка завершена! Сопоставлено: {res.summary.total_matched} из "
                        f"{res.summary.total_rows_a + res.summary.total_rows_b} ({res.summary.match_rate_percent}%)"
                    )
                    self.state.end_operation(True, msg, out_p)
                else:
                    self.state.end_operation(False, f"Ошибка сверки: {res.error_message}")
            except Exception as err:
                logger.error("Universal reconciliation failed: %s", err, exc_info=True)
                self.state.end_operation(False, f"Ошибка универсальной сверки: {err}")

        threading.Thread(target=_task, daemon=True).start()

    def shutdown(self) -> None:
        """Gracefully shut down backend services and close database."""
        try:
            if hasattr(self, "app_ctl") and self.app_ctl:
                self.app_ctl.shutdown()
        except Exception as e:
            logger.error("Error shutting down backend: %s", e)
