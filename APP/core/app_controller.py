from __future__ import annotations

import concurrent.futures
import logging
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, cast

from core.app.cancellation import cancel_message as _cancel_message, is_cancelled as _is_cancelled
from core.app.curator_paths import build_drive_letters_fn
from core.app.file_processor import check_master_lock
from core.app.maintenance import (
    build_consolidation_request,
    build_controller_services,
    check_db_integrity_status,
    ensure_alias_repo,
    execute_db_vacuum,
    execute_universal_reconciliation_request,
    format_date_arg,
    purge_old_sessions_safe,
    resolve_cached_employees_override,
    run_consolidation_background_task,
    shutdown_controller_runtime,
)
from core.app.performance import DaemonThreadPoolExecutor, resolve_max_workers
from core.app.refresh_status import run_refresh_status as run_employee_status_refresh
from core.domain.interfaces import IDataSource, IExporter, ILogicService, IPersistence, IValidator
from core.infra.config_controller import ConfigController
from core.infra.event_queue import WorkerEventQueue
from core.services.auto_reconciliation_service import (
    ConsolidationRunError,
    execute_auto_reconciliation_day_task,
    run_auto_master_report,
    write_empty_auto_reconciliation_report,
)
from core.services.consolidation_service import ConsolidationService
from core.services.pipelines import UniversalReconciliationRequest, UniversalReconciliationResult
from core.services.reconciliation_engine import ReconciliationRequest, ReconciliationResult
from core.services.reconciliation_service import ReconciliationService
from core.services.rsch_engine import RschRequest, RschResult
from core.services.rsch_service import RschService

__all__ = ["AppController", "_cancel_message", "_is_cancelled"]

_SHUTDOWN_GRACE_SECONDS = 15.0

ProgressFn = Callable[[float], None]
CompleteFn = Callable[[bool, str, Optional[Path]], None]
CurrentFileFn = Callable[[str, int, int], None]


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
        event_queue: Optional[WorkerEventQueue] = None,
    ) -> None:
        self.config_controller = config_controller
        self.ingestion = ingestion
        self.persistence = persistence
        self.validator = validator
        self.logic_service = logic_service
        self.writer = writer
        self.alias_repo = alias_repo
        self.event_queue = event_queue if event_queue is not None else WorkerEventQueue()
        self.cancel_event: threading.Event = threading.Event()

        services = build_controller_services(
            config_controller, ingestion, persistence, validator,
            logic_service, writer, alias_repo, self.event_queue,
        )
        self.discovery = services.discovery
        self.consolidation_engine = services.consolidation_engine
        self.consolidation_pipeline = services.consolidation_pipeline
        self.rsch_engine = services.rsch_engine
        self.reconciliation_engine = services.reconciliation_engine
        self.rsch_pipeline = services.rsch_pipeline
        self.reconciliation_pipeline = services.reconciliation_pipeline
        self.universal_mapper_pipeline = services.universal_mapper_pipeline
        self.export_pipeline = services.export_pipeline

        self._max_workers = resolve_max_workers(getattr(config_controller, "config", None))
        self._executor = DaemonThreadPoolExecutor(
            max_workers=self._max_workers, thread_name_prefix="hermes-worker"
        )
        self._lock = threading.Lock()
        self._cached_employees: Dict[str, List[Dict[str, Any]]] = {}
        self._active_futures: set[concurrent.futures.Future[Any]] = set()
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
        drive_fn = build_drive_letters_fn(self.config_controller)
        self._rsch = RschService(
            start_thread_fn=self._start_thread, get_drive_letters_fn=drive_fn, engine=self.rsch_engine
        )
        self._reconciliation = ReconciliationService(
            start_thread_fn=self._start_thread,
            get_drive_letters_fn=drive_fn,
            alias_repo=self.alias_repo,
            engine=self.reconciliation_engine,
        )
        self._purge_old_sessions_on_startup()

    def _purge_old_sessions_on_startup(self, max_age_days: int = 30) -> None:
        purge_old_sessions_safe(self.persistence, max_age_days=max_age_days)

    @property
    def rename_detected(self) -> bool:
        return self.discovery.rename_detected

    def _get_employees_map(
        self, *, allow_network_scan: bool = True
    ) -> Dict[str, List[Dict[str, Any]]]:
        return self.discovery.get_employees_map(allow_network_scan=allow_network_scan)

    def _track_future(
        self, future: concurrent.futures.Future[Any]
    ) -> concurrent.futures.Future[Any]:
        with self._lock:
            self._active_futures.add(future)

        def _cleanup(done_fut: concurrent.futures.Future[Any]) -> None:
            with self._lock:
                self._active_futures.discard(done_fut)

        future.add_done_callback(_cleanup)
        return future

    def submit_task(
        self, fn: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> concurrent.futures.Future[Any]:
        """Submit a background worker task directly to the controller's thread pool executor."""
        return self._track_future(self._executor.submit(fn, *args, **kwargs))

    def _start_thread(self, target: Callable[..., Any]) -> None:
        self._track_future(self._executor.submit(target))

    def cancel(self) -> None:
        """Signal cooperative cancellation to running workers and active engines."""
        self.cancel_event.set()

    def reset_cancel(self) -> None:
        """Clear cooperative cancellation flag."""
        self.cancel_event.clear()

    def is_cancelled(self) -> bool:
        """Return True if cancellation has been requested."""
        return self.cancel_event.is_set()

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
        on_progress: ProgressFn,
        on_complete: CompleteFn,
        target_date_str: Optional[str],
        start_date_str: Optional[str],
        end_date_str: Optional[str],
        session_type: str,
        use_fresh_employees: bool,
        curator: Optional[str] = None,
        on_failure_code: Optional[Callable[[str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        self._consolidation.execute_consolidation(
            on_progress, on_complete, target_date_str, start_date_str, end_date_str,
            session_type, use_fresh_employees, curator=curator, on_failure_code=on_failure_code,
            cancel_event=cancel_event, on_current_file=on_current_file,
        )

    def refresh_status(
        self,
        selected_date: Any,
        on_progress: ProgressFn,
        on_complete: Callable[[List[tuple[Any, ...]], Dict[str, Any], bool], None],
        curator: Optional[str] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Refresh employee file status for the selected date."""
        if not check_master_lock(self.config_controller):
            on_complete([], {}, False)
            logging.error("Master file is locked. Please close it in Excel.")
            if callable(on_error):
                on_error("Мастер-файл занят в Excel. Закройте его и повторите.")
            return
        self._start_thread(
            lambda: run_employee_status_refresh(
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
        )

    def _run_consolidation_core(
        self,
        on_progress: ProgressFn,
        on_complete: CompleteFn,
        target_date_str: Optional[str] = None,
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
        session_type: str = "daily",
        use_fresh_employees: bool = False,
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        emp_override = resolve_cached_employees_override(
            lock=self._lock,
            has_cached_fn=lambda: bool(self._cached_employees),
            clear_cache_fn=lambda: self._cached_employees.clear(),
            resolve_employees_fn=self._resolve_employees_for_run,
            config_controller=self.config_controller,
            curator=curator,
            use_fresh_employees=use_fresh_employees,
        )
        req = build_consolidation_request(
            target_date_str=target_date_str, start_date_str=start_date_str,
            end_date_str=end_date_str, session_type=session_type,
            curator=curator, employee_map_override=emp_override,
        )
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._start_thread(
            lambda: run_consolidation_background_task(
                self.consolidation_engine, req, eff_cancel, on_progress, on_complete, on_current_file
            )
        )

    def run_consolidation(
        self, selected_date: Any, on_progress: ProgressFn, on_complete: CompleteFn,
        curator: Optional[str] = None, cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        """Run consolidation for a single selected date."""
        self._run_consolidation_core(
            on_progress, on_complete, target_date_str=format_date_arg(selected_date),
            session_type="daily", curator=curator, cancel_event=cancel_event, on_current_file=on_current_file,
        )

    def run_consolidation_all_dates(
        self, on_progress: ProgressFn, on_complete: CompleteFn,
        curator: Optional[str] = None, cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        """Run consolidation for all available dates."""
        self._run_consolidation_core(
            on_progress, on_complete, session_type="all_dates", use_fresh_employees=True,
            curator=curator, cancel_event=cancel_event, on_current_file=on_current_file,
        )

    def run_consolidation_month(
        self, start_date: Any, end_date: Any, on_progress: ProgressFn, on_complete: CompleteFn,
        curator: Optional[str] = None, cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        """Run consolidation for a date range (monthly)."""
        self._run_consolidation_core(
            on_progress, on_complete, start_date_str=format_date_arg(start_date),
            end_date_str=format_date_arg(end_date), session_type="monthly", curator=curator,
            cancel_event=cancel_event, on_current_file=on_current_file,
        )

    def _run_consolidation_blocking(
        self, *, target_date_str: Optional[str], start_date_str: Optional[str],
        end_date_str: Optional[str], session_type: str, curator: Optional[str],
    ) -> Path:
        req = build_consolidation_request(
            target_date_str=target_date_str, start_date_str=start_date_str,
            end_date_str=end_date_str, session_type=session_type, curator=curator,
        )
        res = self.consolidation_engine.consolidate(req)
        if not res.success or res.output_path is None:
            err_msg = res.error or "Не удалось собрать отчет"
            err_code = (
                "empty_data"
                if any(tok in err_msg.lower() for tok in ("нет данных", "no data"))
                else "failed"
            )
            raise ConsolidationRunError(err_msg, code=err_code)
        return res.output_path

    def _write_empty_auto_reconciliation_report(self, curator: str, target_date: Any) -> Path:
        return write_empty_auto_reconciliation_report(self.config_controller, self.writer, curator, target_date)

    def _run_auto_master_report(
        self, *, label: str, curator: Optional[str], date_suffix: str, target_date: Any
    ) -> Path:
        return run_auto_master_report(
            self._run_consolidation_blocking, self.config_controller, self.writer,
            label=label, curator=curator, date_suffix=date_suffix, target_date=target_date,
        )

    def run_auto_reconciliation_day(
        self, source_paths: Path | Sequence[Path], output_path: Path, selected_date: Any,
        on_complete: CompleteFn, cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Rebuild daily reports, rebuild RSC, then write one 3-sheet reconciliation."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._start_thread(
            lambda: execute_auto_reconciliation_day_task(
                self._run_auto_master_report, self.config_controller, self.alias_repo,
                source_paths, output_path, selected_date, on_complete, eff_cancel,
                rsch_engine=self.rsch_engine, recon_engine=self.reconciliation_engine,
            )
        )

    def run_reconciliation_report(
        self, master_paths: Dict[str, Path], rsch_path: Path, output_path: Path,
        selected_date: Any, on_complete: CompleteFn,
        cancel_event: Optional[threading.Event] = None,
        on_results: Optional[Callable[[Sequence[Mapping[str, Any]]], None]] = None,
    ) -> None:
        """Build a reconciliation report from already selected report and RSC files."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._reconciliation.run_reconciliation_report(
            master_paths, rsch_path, output_path, selected_date, on_complete, eff_cancel, on_results=on_results
        )

    def run_rsch_report(
        self, source_paths: Path | Sequence[Path], output_path: Path, selected_date: Any,
        on_complete: CompleteFn, cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[ProgressFn] = None, on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        """Build an RSC control report from selected workbooks."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._rsch.run_rsch_report(
            source_paths, output_path, selected_date, on_complete, eff_cancel,
            on_progress=on_progress, on_current_file=on_current_file,
        )

    def run_rsch_report_period(
        self, source_paths: Path | Sequence[Path], output_path: Path, start_date: Any,
        end_date: Any, on_complete: CompleteFn, cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[ProgressFn] = None, on_current_file: Optional[CurrentFileFn] = None,
    ) -> None:
        """Build one RSC control workbook with one sheet per row date in range."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._rsch.run_rsch_report_period(
            source_paths, output_path, start_date, end_date, on_complete, eff_cancel,
            on_progress=on_progress, on_current_file=on_current_file,
        )

    def run_rsch_report_period_batch(
        self, source_paths: Path | Sequence[Path], output_dir: Path, start_date: Any,
        end_date: Any, on_complete: CompleteFn, cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC workbooks for each date in the selected range."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._rsch.run_rsch_report_period_batch(
            source_paths, output_dir, start_date, end_date, on_complete, eff_cancel
        )

    def run_rsch_report_batch(
        self, source_paths: Sequence[Path], output_paths: Sequence[Path], selected_date: Any,
        on_complete: CompleteFn, cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC reports per source workbook."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        self._rsch.run_rsch_report_batch(
            source_paths, output_paths, selected_date, on_complete, eff_cancel
        )

    def run_rsch_consolidation(
        self, target_date: str, source_paths: Optional[Sequence[Path]] = None,
        output_path: Optional[Path] = None, cancel_event: Optional[threading.Event] = None,
    ) -> RschResult:
        """Run RSCH bank statement consolidation through deep RschEngine."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        return self.rsch_engine.process_statements(
            RschRequest(target_date=target_date, source_paths=source_paths, output_path=output_path),
            cancel_event=eff_cancel,
        )

    def run_rsch(
        self, target_date: str, source_paths: Optional[Sequence[Path]] = None,
        output_path: Optional[Path] = None, cancel_event: Optional[threading.Event] = None,
    ) -> RschResult:
        """Convenience alias for run_rsch_consolidation."""
        return self.run_rsch_consolidation(
            target_date=target_date, source_paths=source_paths, output_path=output_path, cancel_event=cancel_event
        )

    def run_reconciliation(
        self, request: ReconciliationRequest, cancel_event: Optional[threading.Event] = None
    ) -> ReconciliationResult:
        """Run discrepancy reconciliation through deep ReconciliationEngine."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        return self.reconciliation_engine.reconcile(request, cancel_event=eff_cancel)

    def run_auto_reconciliation(
        self, request: ReconciliationRequest, cancel_event: Optional[threading.Event] = None
    ) -> ReconciliationResult:
        """Convenience alias for run_reconciliation."""
        return self.run_reconciliation(request, cancel_event=cancel_event)

    def run_universal_reconciliation(
        self, source_a: Any = None, source_b: Any = None, tolerance: str | float = "0.00",
        output_path: Optional[Path] = None, request: Optional[UniversalReconciliationRequest] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> UniversalReconciliationResult:
        """Launch universal mapping reconciliation through the controller facade."""
        eff_cancel = cancel_event if cancel_event is not None else self.cancel_event
        return execute_universal_reconciliation_request(
            self.universal_mapper_pipeline, self.alias_repo, eff_cancel,
            source_a=source_a, source_b=source_b, tolerance=tolerance,
            output_path=output_path, request=request,
        )

    def execute_vacuum(self) -> None:
        """Run database maintenance (purge old sessions, cache cleanup, and VACUUM) safely."""
        execute_db_vacuum(self.persistence)

    def check_db_integrity(self) -> tuple[bool, str]:
        """Check SQLite database integrity through persistence connection manager."""
        return check_db_integrity_status(self.persistence)

    def shutdown(self) -> None:
        """Gracefully shut down: drain in-flight futures, flush DB writes, and close DB."""
        shutdown_controller_runtime(
            self.cancel, self._lock, self._active_futures,
            self.persistence, self._executor, grace_seconds=_SHUTDOWN_GRACE_SECONDS,
        )

    def get_customer_aliases(self) -> List[Any]:
        return cast(List[Any], self.alias_repo.get_all_aliases()) if self.alias_repo else []

    def add_customer_alias(self, master_customer: str, rsch_customer: str, notes: str = "") -> int:
        return cast(int, ensure_alias_repo(self.alias_repo).add_alias(master_customer, rsch_customer, notes))

    def update_customer_alias(
        self, alias_id: int, master_customer: str, rsch_customer: str, notes: str = ""
    ) -> None:
        ensure_alias_repo(self.alias_repo).update_alias(alias_id, master_customer, rsch_customer, notes)

    def delete_customer_alias(self, alias_id: int) -> None:
        ensure_alias_repo(self.alias_repo).delete_alias(alias_id)
