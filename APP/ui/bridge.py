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

from core.app_controller import AppController
from core.bootstrap import Bootstrap
from core.infra.config_controller import ConfigController
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.event_queue import (
    LogMessageEvent,
    OperationCompletedEvent,
    PipelineProgressEvent,
    StatusChangedEvent,
    WorkerEventQueue,
)
from core.infra.universal_mapper import auto_detect_columns, inspect_table_headers
from core.infra.utils import open_path
from ui.bridge_operations import (
    execute_consolidation,
    execute_network_refresh,
    execute_reconciliation,
    execute_rsch,
    execute_universal_reconciliation,
    execute_vacuum,
)
from ui.state import AppState

logger = logging.getLogger("UIBridge")


class BackendBridge:
    """Orchestrates operations between Modern UI AppState and Core Services."""

    def __init__(self, state: AppState) -> None:
        self.state = state
        self.app_root = _APP_DIR
        self.config_path = self.app_root / "config.yaml"
        self._op_lock = threading.Lock()
        self._op_active: bool = False
        self._op_completed: bool = False

        self.cfg_ctl: ConfigController
        self.app_ctl: AppController
        self.db: Any
        self.alias_repo: CustomerAliasRepository

        self._init_backend()

    @property
    def controller(self) -> AppController:
        return self.app_ctl

    @property
    def event_queue(self) -> WorkerEventQueue:
        return self.app_ctl.event_queue

    def begin_ui_operation(self, operation_name: str) -> None:
        """Mark UI operation active and reset single-completion guard."""
        with self._op_lock:
            self._op_active = True
            self._op_completed = False
        self.state.start_operation(operation_name)

    def finish_ui_operation(
        self,
        success: bool,
        message: str,
        output_path: Optional[Path] = None,
    ) -> None:
        """Complete active UI operation exactly once (suppresses duplicate bus/callback events)."""
        with self._op_lock:
            if self._op_active:
                if self._op_completed:
                    return
                self._op_completed = True
        self.state.end_operation(
            success=success,
            message=message,
            output_path=output_path,
        )

    def _handle_progress_event(self, event: PipelineProgressEvent) -> None:
        pct = event.percentage * 100.0 if event.percentage <= 1.0 else event.percentage
        self.state.update_progress(pct, file_info=event.current_file or "")
        if event.message:
            self.state.status_message = event.message
        self.state.notify()

    def _handle_status_event(self, event: StatusChangedEvent) -> None:
        self.state.is_busy = event.is_busy
        if event.operation_name:
            self.state.current_operation_name = event.operation_name
        if event.status_message:
            self.state.status_message = event.status_message
        self.state.notify()

    def _handle_worker_event(self, event: Any) -> None:
        if isinstance(event, PipelineProgressEvent):
            self._handle_progress_event(event)
        elif isinstance(event, LogMessageEvent):
            self.state.append_log(f"[{event.level}] {event.message}")
        elif isinstance(event, StatusChangedEvent):
            self._handle_status_event(event)
        elif isinstance(event, OperationCompletedEvent):
            self.finish_ui_operation(
                success=event.success,
                message=event.message,
                output_path=event.output_path,
            )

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
            if hasattr(self.app_ctl, "cancel_event"):
                self.state.cancel_event = self.app_ctl.cancel_event
            self.app_ctl.event_queue.subscribe(self._handle_worker_event)
            self.refresh_network_and_employees()
        except Exception as e:
            logger.critical("Failed to bootstrap backend: %s", e, exc_info=True)
            self.state.show_toast(f"Ошибка инициализации ядра: {e}", "error")

    def request_cancel(self) -> None:
        """Signal cooperative cancellation to controller and UI state."""
        if hasattr(self, "app_ctl") and self.app_ctl:
            self.app_ctl.cancel()
        self.state.request_cancel()

    def refresh_network_and_employees(self) -> None:
        """Scan network drives, run pre-flight diagnostics, and discover employee files."""
        self.app_ctl.submit_task(
            execute_network_refresh,
            self,
            self.state,
            self.app_root,
        )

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

        self.begin_ui_operation(f"Консолидация ({curator_title})")
        execute_consolidation(self, self.state, curator)

    def run_rsch(self, sources: List[Path], output_dir: Optional[Path] = None) -> None:
        """Build RSCH report from source workbooks."""
        if self.state.is_busy:
            return

        if not sources:
            self.state.show_toast("Выберите хотя бы один файл или папку РСЧ", "warning")
            return

        self.begin_ui_operation("Сборка отчета РСЧ")
        out_path = (
            output_dir or self.app_root / "output"
        ) / f"РСЧ_{self.state.target_date.strftime('%d.%m.%Y')}.xlsx"

        execute_rsch(self, self.state, sources, out_path)

    def run_reconciliation(
        self, master_paths: Dict[str, Path], rsch_path: Path, output_path: Path
    ) -> None:
        """Run discrepancy reconciliation."""
        if self.state.is_busy:
            return

        self.begin_ui_operation("Сверка Master vs РСЧ")
        execute_reconciliation(self, self.state, master_paths, rsch_path, output_path)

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

    def get_paths_config(self) -> Dict[str, Any]:
        if hasattr(self, "cfg_ctl") and self.cfg_ctl and hasattr(self.cfg_ctl, "config"):
            return dict(self.cfg_ctl.config.get("paths", {}))
        return {}

    def get_network_config(self) -> Dict[str, Any]:
        if hasattr(self, "cfg_ctl") and self.cfg_ctl and hasattr(self.cfg_ctl, "config"):
            return dict(self.cfg_ctl.config.get("network", {}))
        return {}

    def get_backup_config(self) -> Dict[str, Any]:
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

    def add_employee_with_file(self, emp_name: str, file_path: str = "") -> bool:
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

    def get_integrity_warning(self) -> Optional[str]:
        return getattr(Bootstrap, "_integrity_warning", None)

    def check_db_integrity(self) -> tuple[bool, str]:
        try:
            return self.app_ctl.check_db_integrity()
        except Exception as e:
            return False, str(e)

    def vacuum_db(self) -> None:
        self.app_ctl.submit_task(execute_vacuum, self, self.state)

    def export_diagnostic_package(self) -> Optional[Path]:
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
        try:
            open_path(str(path))
        except Exception as e:
            self.state.show_toast(f"Не удалось открыть файл: {e}", "error")

    def open_folder(self, path: Path | str) -> None:
        try:
            p = Path(path).resolve()
            if p.is_file():
                subprocess.Popen(["explorer", f"/select,{p}"])
            elif p.is_dir():
                subprocess.Popen(["explorer", str(p)])
        except Exception as e:
            self.state.show_toast(f"Не удалось открыть папку: {e}", "error")

    def get_suggested_reconciliation_files(self) -> tuple[Optional[Path], Optional[Path]]:
        from core.infra.path_resolver import find_suggested_reconciliation_files

        search_dirs = [self.app_root / "output", _REPO_ROOT / "output", self.app_root, _REPO_ROOT]
        return find_suggested_reconciliation_files(search_dirs)

    def inspect_universal_file(
        self, file_path: Path, sheet_name: Optional[str] = None
    ) -> tuple[list[str], list[str], dict[str, Optional[str]]]:
        sheets, headers, _ = inspect_table_headers(file_path, sheet_name)
        auto_mapped = auto_detect_columns(headers)
        return sheets, headers, auto_mapped

    def run_universal_reconciliation_task(
        self,
        source_a: Any,
        source_b: Any,
        tolerance: str | float = "0.00",
        output_path: Optional[Path] = None,
    ) -> None:
        if self.state.is_busy:
            self.state.show_toast("Операция уже выполняется", "warning")
            return

        self.begin_ui_operation("Универсальная сверка таблиц")
        import datetime as _dt_u

        ts = _dt_u.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_p = output_path or (self.app_root / "output" / f"Универсальная_Сверка_{ts}.xlsx")

        self.app_ctl.submit_task(
            execute_universal_reconciliation,
            self,
            self.state,
            source_a,
            source_b,
            tolerance,
            out_p,
        )

    def shutdown(self) -> None:
        try:
            if hasattr(self, "app_ctl") and self.app_ctl:
                self.app_ctl.shutdown()
        except Exception as e:
            logger.error("Error shutting down backend: %s", e)
