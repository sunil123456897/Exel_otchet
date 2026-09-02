import logging
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, cast

from core.app.curator_paths import build_drive_letters_fn
from core.app.file_processor import check_master_lock
from core.app.performance import DaemonThreadPoolExecutor, resolve_max_workers
from core.app.refresh_status import run_refresh_status as run_employee_status_refresh
from core.domain.interfaces import (
    IDataSource,
    IExporter,
    ILogicService,
    IPersistence,
    IValidator,
)
from core.infra import DiscoveryService
from core.infra.config_controller import ConfigController
from core.infra.event_queue import WorkerEventQueue
from core.services.auto_reconciliation_service import (
    execute_auto_reconciliation_day_task,
    run_auto_master_report,
    write_empty_auto_reconciliation_report,
)
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationRequest,
)
from core.services.consolidation_service import ConsolidationService
from core.services.pipelines import (
    ConsolidationPipeline,
    ReconciliationPipeline,
    RschIngestionPipeline,
    SafeExportPipeline,
)
from core.app.cancellation import cancel_message as _cancel_message, is_cancelled as _is_cancelled
from core.services.reconciliation_engine import (
    ReconciliationEngine,
    ReconciliationRequest,
    ReconciliationResult,
)
from core.services.reconciliation_service import ReconciliationService
from core.services.rsch_engine import (
    RschEngine,
    RschRequest,
    RschResult,
)
from core.services.rsch_service import RschService

__all__ = ["AppController", "_cancel_message", "_is_cancelled"]

_SHUTDOWN_GRACE_SECONDS = 15.0


class AppController:
    """Main orchestrator — coordinates file discovery, ingestion, and export."""

    def __init__(
        self,
        config_controller: ConfigController,
        ingestion: IDataSource,
        persistence: IPersistence,
        validator: IValidator,
        logic_service: ILogicService,
        writer: IExporter,
        alias_repo: Any = None,
    ) -> None:
        self.config_controller = config_controller
        self.ingestion = ingestion
        self.persistence = persistence
        self.validator = validator
        self.logic_service = logic_service
        self.writer = writer
        self.alias_repo = alias_repo

        self.event_queue = WorkerEventQueue()
        self.discovery = DiscoveryService(config_controller, ingestion, persistence=persistence)
        self.consolidation_engine = ConsolidationEngine(
            persistence=self.persistence,
            discovery=self.discovery,
            logic_service=self.logic_service,
            excel_writer=self.writer,
            event_queue=self.event_queue,
            config_controller=self.config_controller,
            ingestion=self.ingestion,
            validator=self.validator,
        )
        self.consolidation_pipeline = ConsolidationPipeline(
            logic_service=self.logic_service,
            persistence=self.persistence,
            event_queue=self.event_queue,
            engine=self.consolidation_engine,
        )
        self.rsch_engine = RschEngine(
            persistence=self.persistence,
            discovery=self.discovery,
            excel_writer=self.writer,
            event_queue=self.event_queue,
        )
        self.reconciliation_engine = ReconciliationEngine(
            alias_resolver=self.alias_repo,
            excel_writer=self.writer,
            event_queue=self.event_queue,
        )
        self.rsch_pipeline = RschIngestionPipeline(
            event_queue=self.event_queue,
            engine=self.rsch_engine,
        )
        self.reconciliation_pipeline = ReconciliationPipeline(
            alias_repo=self.alias_repo,
            event_queue=self.event_queue,
            engine=self.reconciliation_engine,
        )
        self.export_pipeline = SafeExportPipeline()
        self._max_workers = resolve_max_workers(getattr(config_controller, "config", None))
        self._executor = DaemonThreadPoolExecutor(
            max_workers=self._max_workers,
            thread_name_prefix="hermes-worker",
        )
        self._lock = threading.Lock()
        self._cached_employees: Dict[str, List[Dict[str, Any]]] = {}
        self._active_threads: List[threading.Thread] = []

        self._consolidation = ConsolidationService(
            config_controller=self.config_controller,
            ingestion=self.ingestion,
            persistence=self.persistence,
            validator=self.validator,
            logic_service=self.logic_service,
            writer=self.writer,
            resolve_employees_fn=self._resolve_employees_for_run,
            build_no_files_msg_fn=self._build_no_files_message,
            start_thread_fn=self._start_thread,
            engine=self.consolidation_engine,
        )
        self._rsch = RschService(
            start_thread_fn=self._start_thread,
            get_drive_letters_fn=build_drive_letters_fn(self.config_controller),
            engine=self.rsch_engine,
        )
        self._reconciliation = ReconciliationService(
            start_thread_fn=self._start_thread,
            get_drive_letters_fn=build_drive_letters_fn(self.config_controller),
            alias_repo=self.alias_repo,
            engine=self.reconciliation_engine,
        )

        self._purge_old_sessions_on_startup()

    def _purge_old_sessions_on_startup(self, max_age_days: int = 30) -> None:
        """Delete sessions older than ``max_age_days`` (best-effort)."""
        try:
            purge = getattr(self.persistence, "purge_old_sessions", None)
            if callable(purge):
                purge(max_age_days)
        except Exception:
            logging.warning("Startup session purge failed (non-fatal)", exc_info=True)

    @property
    def rename_detected(self) -> bool:
        return self.discovery.rename_detected

    def _get_employees_map(
        self, *, allow_network_scan: bool = True
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Discover and return employee-to-file mapping."""
        return self.discovery.get_employees_map(allow_network_scan=allow_network_scan)

    def _start_thread(self, target: Callable[..., Any]) -> None:
        """Start a task thread and track it for graceful shutdown."""
        t = threading.Thread(target=target, daemon=True)
        with self._lock:
            self._active_threads = [th for th in self._active_threads if th.is_alive()]
            self._active_threads.append(t)
        t.start()

    def _cache_employees_map(self, employees_map: Dict[str, List[Dict[str, Any]]]) -> None:
        with self._lock:
            self._cached_employees = employees_map

    def _resolve_employees_for_run(
        self, use_fresh_employees: bool
    ) -> Dict[str, List[Dict[str, Any]]]:
        if not use_fresh_employees:
            with self._lock:
                if self._cached_employees:
                    return cast(Dict[str, List[Dict[str, Any]]], dict(self._cached_employees))

        employees_map = self._get_employees_map()
        with self._lock:
            self._cached_employees = employees_map
        return employees_map

    def _build_no_files_message(self) -> str:
        raw_count = getattr(self.discovery, "last_discovered_count", 0)
        discovered_count = raw_count if isinstance(raw_count, int) else 0
        if discovered_count:
            return (
                f"Найдено {discovered_count} файл(ов), но 0 привязано к сотрудникам. "
                "Проверьте employees.yaml или привязки файлов."
            )
        return "Нет файлов"

    def _execute_consolidation(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        target_date_str: Optional[str],
        start_date_str: Optional[str],
        end_date_str: Optional[str],
        session_type: str,
        use_fresh_employees: bool,
        curator: Optional[str] = None,
        on_failure_code: Optional[Callable[[str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        self._consolidation.execute_consolidation(
            on_progress,
            on_complete,
            target_date_str,
            start_date_str,
            end_date_str,
            session_type,
            use_fresh_employees,
            curator=curator,
            on_failure_code=on_failure_code,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def refresh_status(
        self,
        selected_date: Any,
        on_progress: Callable[[float], None],
        on_complete: Callable[[List[tuple[Any, ...]], Dict[str, Any], bool], None],
        curator: Optional[str] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Refresh employee file status for the selected date."""
        if not check_master_lock(self.config_controller):
            on_complete([], {}, False)
            msg = "Мастер-файл занят в Excel. Закройте его и повторите."
            logging.error("Master file is locked. Please close it in Excel.")
            if callable(on_error):
                on_error(msg)
            return

        def task() -> None:
            run_employee_status_refresh(
                persistence=self.persistence,
                ingestion=self.ingestion,
                executor=self._executor,
                employees_map_provider=lambda: self._get_employees_map(allow_network_scan=False),
                rename_detected=lambda: self.rename_detected,
                on_employees_loaded=self._cache_employees_map,
                selected_date=selected_date,
                on_progress=on_progress,
                on_complete=on_complete,
                on_error=on_error,
            )

        self._start_thread(task)

    def _run_consolidation_core(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        target_date_str: Optional[str] = None,
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
        session_type: str = "daily",
        use_fresh_employees: bool = False,
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        period_mode = "day"
        if session_type in ("monthly", "month") or (start_date_str and end_date_str):
            period_mode = "month"
        elif session_type in ("all_dates", "all"):
            period_mode = "all_dates"

        target = target_date_str or start_date_str or "all"
        req = ConsolidationRequest(
            target_date=target,
            curator=curator,
            period_mode=period_mode,
            start_date=start_date_str,
            end_date=end_date_str,
        )

        def task() -> None:
            on_progress(10.0)
            res = self.consolidation_engine.consolidate(req, cancel_event=cancel_event)
            on_progress(100.0)
            if res.success:
                on_complete(
                    True,
                    f"Консолидация завершена ({res.total_rows} строк)",
                    res.output_path,
                )
            else:
                on_complete(False, res.error or "Ошибка консолидации", res.output_path)

        self._start_thread(task)

    def run_consolidation(
        self,
        selected_date: Any,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        """Run consolidation for a single selected date."""
        target_date_str = (
            selected_date.strftime("%d.%m.%Y")
            if hasattr(selected_date, "strftime")
            else str(selected_date)
        )
        self._run_consolidation_core(
            on_progress,
            on_complete,
            target_date_str=target_date_str,
            session_type="daily",
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def run_consolidation_all_dates(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        """Run consolidation for all available dates."""
        self._run_consolidation_core(
            on_progress,
            on_complete,
            session_type="all_dates",
            use_fresh_employees=True,
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def run_consolidation_month(
        self,
        start_date: Any,
        end_date: Any,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        """Run consolidation for a date range (monthly)."""
        start_str = (
            start_date.strftime("%d.%m.%Y") if hasattr(start_date, "strftime") else str(start_date)
        )
        end_str = end_date.strftime("%d.%m.%Y") if hasattr(end_date, "strftime") else str(end_date)
        self._run_consolidation_core(
            on_progress,
            on_complete,
            start_date_str=start_str,
            end_date_str=end_str,
            session_type="monthly",
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def _run_consolidation_blocking(
        self,
        *,
        target_date_str: Optional[str],
        start_date_str: Optional[str],
        end_date_str: Optional[str],
        session_type: str,
        curator: Optional[str],
    ) -> Path:
        period_mode = "day"
        if session_type in ("monthly", "month") or (start_date_str and end_date_str):
            period_mode = "month"
        elif session_type in ("all_dates", "all"):
            period_mode = "all_dates"

        target = target_date_str or start_date_str or "all"
        req = ConsolidationRequest(
            target_date=target,
            curator=curator,
            period_mode=period_mode,
            start_date=start_date_str,
            end_date=end_date_str,
        )
        res = self.consolidation_engine.consolidate(req)
        if not res.success or res.output_path is None:
            raise RuntimeError(res.error or "Не удалось собрать отчет")
        return res.output_path

    def _write_empty_auto_reconciliation_report(self, curator: str, target_date: Any) -> Path:
        return write_empty_auto_reconciliation_report(
            self.config_controller, self.writer, curator, target_date
        )

    def _run_auto_master_report(
        self,
        *,
        label: str,
        curator: Optional[str],
        date_suffix: str,
        target_date: Any,
    ) -> Path:
        return run_auto_master_report(
            self._run_consolidation_blocking,
            self.config_controller,
            self.writer,
            label=label,
            curator=curator,
            date_suffix=date_suffix,
            target_date=target_date,
        )

    def run_auto_reconciliation_day(
        self,
        source_paths: Path | Sequence[Path],
        output_path: Path,
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Rebuild daily reports, rebuild RSC, then write one 3-sheet reconciliation."""

        def task() -> None:
            execute_auto_reconciliation_day_task(
                self._run_auto_master_report,
                self.config_controller,
                self.alias_repo,
                source_paths,
                output_path,
                selected_date,
                on_complete,
                cancel_event,
                rsch_engine=self.rsch_engine,
                recon_engine=self.reconciliation_engine,
            )

        self._start_thread(task)

    def run_reconciliation_report(
        self,
        master_paths: Dict[str, Path],
        rsch_path: Path,
        output_path: Path,
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build a reconciliation report from already selected report and RSC files."""
        self._reconciliation.run_reconciliation_report(
            master_paths, rsch_path, output_path, selected_date, on_complete, cancel_event
        )

    def run_rsch_report(
        self,
        source_paths: Path | Sequence[Path],
        output_path: Path,
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        """Build an RSC control report from selected workbooks."""
        self._rsch.run_rsch_report(
            source_paths,
            output_path,
            selected_date,
            on_complete,
            cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )

    def run_rsch_report_period(
        self,
        source_paths: Path | Sequence[Path],
        output_path: Path,
        start_date: Any,
        end_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        """Build one RSC control workbook with one sheet per row date in range."""
        self._rsch.run_rsch_report_period(
            source_paths,
            output_path,
            start_date,
            end_date,
            on_complete,
            cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )

    def run_rsch_report_period_batch(
        self,
        source_paths: Path | Sequence[Path],
        output_dir: Path,
        start_date: Any,
        end_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC workbooks for each date in the selected range."""
        self._rsch.run_rsch_report_period_batch(
            source_paths, output_dir, start_date, end_date, on_complete, cancel_event
        )

    def run_rsch_report_batch(
        self,
        source_paths: Sequence[Path],
        output_paths: Sequence[Path],
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC reports per source workbook."""
        self._rsch.run_rsch_report_batch(
            source_paths, output_paths, selected_date, on_complete, cancel_event
        )

    def run_rsch_consolidation(
        self,
        target_date: str,
        source_paths: Optional[Sequence[Path]] = None,
        output_path: Optional[Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> RschResult:
        """Run RSCH bank statement consolidation through deep RschEngine."""
        req = RschRequest(
            target_date=target_date,
            source_paths=source_paths,
            output_path=output_path,
        )
        return self.rsch_engine.process_statements(req, cancel_event=cancel_event)

    def run_rsch(
        self,
        target_date: str,
        source_paths: Optional[Sequence[Path]] = None,
        output_path: Optional[Path] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> RschResult:
        """Convenience alias for run_rsch_consolidation."""
        return self.run_rsch_consolidation(
            target_date=target_date,
            source_paths=source_paths,
            output_path=output_path,
            cancel_event=cancel_event,
        )

    def run_reconciliation(
        self,
        request: ReconciliationRequest,
        cancel_event: Optional[threading.Event] = None,
    ) -> ReconciliationResult:
        """Run discrepancy reconciliation through deep ReconciliationEngine."""
        return self.reconciliation_engine.reconcile(request, cancel_event=cancel_event)

    def run_auto_reconciliation(
        self,
        request: ReconciliationRequest,
        cancel_event: Optional[threading.Event] = None,
    ) -> ReconciliationResult:
        """Convenience alias for run_reconciliation."""
        return self.run_reconciliation(request, cancel_event=cancel_event)

    def shutdown(self) -> None:
        """Gracefully shut down: wait for threads and close DB."""
        deadline = time.monotonic() + _SHUTDOWN_GRACE_SECONDS
        logging.info("[APP] Завершение: ожидаю завершения записей в БД...")
        try:
            self.persistence.wait_for_writes(timeout=_SHUTDOWN_GRACE_SECONDS)
        except Exception as e:
            logging.warning("[APP] Очередь записи не опустела за отведённое время: %s", e)

        self._executor.shutdown(wait=False, cancel_futures=True)
        logging.info("[APP] Завершение: пул потоков остановлен.")

        with self._lock:
            threads = list(self._active_threads)
        for t in threads:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            t.join(timeout=remaining)

        self.persistence.close()
        logging.info("[APP] Завершение: БД закрыта.")

    def get_customer_aliases(self) -> List[Any]:
        if self.alias_repo is None:
            return []
        return cast(List[Any], self.alias_repo.get_all_aliases())

    def add_customer_alias(self, master_customer: str, rsch_customer: str, notes: str = "") -> int:
        if self.alias_repo is None:
            raise RuntimeError("Алиасы не настроены")
        return cast(int, self.alias_repo.add_alias(master_customer, rsch_customer, notes))

    def update_customer_alias(
        self, alias_id: int, master_customer: str, rsch_customer: str, notes: str = ""
    ) -> None:
        if self.alias_repo is None:
            raise RuntimeError("Алиасы не настроены")
        self.alias_repo.update_alias(alias_id, master_customer, rsch_customer, notes)

    def delete_customer_alias(self, alias_id: int) -> None:
        if self.alias_repo is None:
            raise RuntimeError("Алиасы не настроены")
        self.alias_repo.delete_alias(alias_id)
