"""Maintenance, shutdown, and request-building helpers for AppController."""

from __future__ import annotations

import concurrent.futures
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.app.curator_paths import (
    filter_employees_for_curator,
    get_curator_config,
    get_enabled_curator_employee_keys,
)
from core.domain.interfaces import IDataSource, IExporter, ILogicService, IPersistence, IValidator
from core.infra import DiscoveryService
from core.infra.config_controller import ConfigController
from core.infra.event_queue import WorkerEventQueue
from core.services.consolidation_engine import ConsolidationEngine, ConsolidationRequest
from core.services.pipelines import (
    ConsolidationPipeline,
    ReconciliationPipeline,
    RschIngestionPipeline,
    SafeExportPipeline,
    UniversalMapperPipeline,
    UniversalReconciliationRequest,
    UniversalReconciliationResult,
)
from core.services.reconciliation_engine import ReconciliationEngine
from core.services.rsch_engine import RschEngine


@dataclass(frozen=True)
class ControllerServices:
    """Bundle of domain engines and pipelines initialized for AppController."""

    discovery: DiscoveryService
    consolidation_engine: ConsolidationEngine
    consolidation_pipeline: ConsolidationPipeline
    rsch_engine: RschEngine
    reconciliation_engine: ReconciliationEngine
    rsch_pipeline: RschIngestionPipeline
    reconciliation_pipeline: ReconciliationPipeline
    universal_mapper_pipeline: UniversalMapperPipeline
    export_pipeline: SafeExportPipeline


def build_controller_services(
    config_controller: ConfigController,
    ingestion: IDataSource,
    persistence: IPersistence,
    validator: IValidator,
    logic_service: ILogicService,
    writer: IExporter,
    alias_repo: Any,
    event_queue: WorkerEventQueue,
) -> ControllerServices:
    """Construct all discovery, engine, and pipeline collaborators."""
    discovery = DiscoveryService(config_controller, ingestion, persistence=persistence)
    cons_engine = ConsolidationEngine(
        persistence=persistence,
        discovery=discovery,
        logic_service=logic_service,
        excel_writer=writer,
        event_queue=event_queue,
        config_controller=config_controller,
        ingestion=ingestion,
        validator=validator,
    )
    rsch_engine = RschEngine(persistence=persistence, discovery=discovery, excel_writer=writer, event_queue=event_queue)
    recon_engine = ReconciliationEngine(alias_resolver=alias_repo, excel_writer=writer, event_queue=event_queue)
    return ControllerServices(
        discovery=discovery,
        consolidation_engine=cons_engine,
        consolidation_pipeline=ConsolidationPipeline(
            logic_service=logic_service, persistence=persistence, event_queue=event_queue, engine=cons_engine
        ),
        rsch_engine=rsch_engine,
        reconciliation_engine=recon_engine,
        rsch_pipeline=RschIngestionPipeline(event_queue=event_queue, engine=rsch_engine),
        reconciliation_pipeline=ReconciliationPipeline(alias_repo=alias_repo, event_queue=event_queue, engine=recon_engine),
        universal_mapper_pipeline=UniversalMapperPipeline(event_queue=event_queue),
        export_pipeline=SafeExportPipeline(),
    )


def purge_old_sessions_safe(persistence: Any, max_age_days: int = 30) -> None:
    """Delete sessions older than ``max_age_days`` (best-effort)."""
    try:
        purge = getattr(persistence, "purge_old_sessions", None)
        if callable(purge):
            purge(max_age_days)
    except Exception:
        logging.warning("Startup session purge failed (non-fatal)", exc_info=True)


def execute_db_vacuum(persistence: Any) -> None:
    """Run database maintenance (wait for writes, purge old sessions, VACUUM)."""
    if hasattr(persistence, "wait_for_writes"):
        try:
            persistence.wait_for_writes(timeout=5.0)
        except Exception as e:
            logging.warning("wait_for_writes before VACUUM failed: %s", e)

    if hasattr(persistence, "purge_old_sessions"):
        try:
            persistence.purge_old_sessions(max_age_days=14)
        except Exception as e:
            logging.warning("purge_old_sessions before VACUUM failed: %s", e)

    get_conn = getattr(persistence, "get_connection", None)
    if not callable(get_conn):
        conn_mgr = getattr(persistence, "connection_manager", None)
        if conn_mgr and hasattr(conn_mgr, "get_connection"):
            get_conn = conn_mgr.get_connection

    if callable(get_conn):
        conn = get_conn()
        try:
            prev_isolation = conn.isolation_level
            conn.isolation_level = None
            try:
                conn.execute("VACUUM;")
            finally:
                conn.isolation_level = prev_isolation
        finally:
            conn.close()


def check_db_integrity_status(persistence: Any) -> tuple[bool, str]:
    """Run synchronous SQLite integrity check via persistence connection manager."""
    try:
        conn_mgr = getattr(persistence, "connection_manager", None)
        if conn_mgr and hasattr(conn_mgr, "check_integrity"):
            try:
                ok, message = conn_mgr.check_integrity(force=True)
            except TypeError:
                ok, message = conn_mgr.check_integrity()
            return bool(ok), str(message or "OK")
        return True, "OK"
    except Exception as e:
        return False, str(e)


def shutdown_controller_runtime(
    cancel_fn: Callable[[], None],
    lock: threading.Lock,
    active_futures: set[concurrent.futures.Future[Any]],
    persistence: Any,
    executor: concurrent.futures.Executor,
    grace_seconds: float = 15.0,
) -> None:
    """Cancel tasks, drain in-flight futures, flush DB writes, and shut down pool/DB."""
    cancel_fn()
    deadline = time.monotonic() + grace_seconds

    with lock:
        pending_futures = [f for f in active_futures if not f.done()]
    if pending_futures:
        remaining = deadline - time.monotonic()
        if remaining > 0:
            concurrent.futures.wait(pending_futures, timeout=remaining)

    logging.info("[APP] Завершение: ожидаю завершения записей в БД...")
    try:
        write_timeout = max(0.5, deadline - time.monotonic())
        persistence.wait_for_writes(timeout=write_timeout)
    except Exception as e:
        logging.warning("[APP] Очередь записи не опустела за отведённое время: %s", e)

    executor.shutdown(wait=False, cancel_futures=True)
    logging.info("[APP] Завершение: пул потоков остановлен.")

    persistence.close()
    logging.info("[APP] Завершение: БД закрыта.")


def format_date_arg(value: Any) -> str:
    """Format date/datetime object as DD.MM.YYYY or fall back to string."""
    return value.strftime("%d.%m.%Y") if hasattr(value, "strftime") else str(value)


def resolve_period_mode(
    session_type: str, start_date_str: Optional[str], end_date_str: Optional[str]
) -> str:
    """Map controller session_type + bounds into engine period_mode."""
    if session_type in ("monthly", "month") or (start_date_str and end_date_str):
        return "month"
    if session_type in ("all_dates", "all"):
        return "all_dates"
    return "day"


def build_consolidation_request(
    *,
    target_date_str: Optional[str],
    start_date_str: Optional[str],
    end_date_str: Optional[str],
    session_type: str,
    curator: Optional[str],
    employee_map_override: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> ConsolidationRequest:
    """Construct ConsolidationRequest with normalized period_mode and target string."""
    period_mode = resolve_period_mode(session_type, start_date_str, end_date_str)
    target = target_date_str or start_date_str or "all"
    return ConsolidationRequest(
        target_date=target,
        curator=curator,
        period_mode=period_mode,
        employee_map=employee_map_override,
        start_date=start_date_str,
        end_date=end_date_str,
    )


def resolve_cached_employees_override(
    *,
    lock: threading.Lock,
    has_cached_fn: Callable[[], bool],
    clear_cache_fn: Callable[[], None],
    resolve_employees_fn: Callable[[bool], Dict[str, List[Dict[str, Any]]]],
    config_controller: Any,
    curator: Optional[str],
    use_fresh_employees: bool,
) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """Return cached curator-filtered employee map or clear cache for fresh discovery."""
    if use_fresh_employees:
        with lock:
            clear_cache_fn()
        return None
    with lock:
        has_cached = has_cached_fn()
    if not has_cached:
        return None
    resolved = resolve_employees_fn(False)
    cfg = getattr(config_controller, "config", {}) or {}
    curator_cfg = get_curator_config(cfg, curator) if cfg else None
    if cfg:
        return filter_employees_for_curator(
            resolved,
            curator_cfg,
            get_enabled_curator_employee_keys(cfg),
        )
    return resolved


def run_consolidation_background_task(
    engine: ConsolidationEngine,
    request: ConsolidationRequest,
    cancel_event: threading.Event,
    on_progress: Callable[[float], None],
    on_complete: Callable[[bool, str, Optional[Path]], None],
    on_current_file: Optional[Callable[[str, int, int], None]] = None,
) -> None:
    """Execute ConsolidationEngine inside worker thread with guaranteed completion callback."""
    try:
        on_progress(10.0)
        res = engine.consolidate(
            request,
            cancel_event=cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )
        on_progress(100.0)
        if res.success:
            on_complete(
                True,
                f"Консолидация завершена ({res.total_rows} строк)",
                res.output_path,
            )
        else:
            on_complete(False, res.error or "Ошибка консолидации", res.output_path)
    except Exception as exc:
        logging.exception("Consolidation task failed: %s", exc)
        on_complete(False, f"Ошибка консолидации: {exc}", None)


def execute_universal_reconciliation_request(
    pipeline: UniversalMapperPipeline,
    alias_repo: Any,
    eff_cancel: threading.Event,
    *,
    source_a: Any = None,
    source_b: Any = None,
    tolerance: str | float = "0.00",
    output_path: Optional[Path] = None,
    request: Optional[UniversalReconciliationRequest] = None,
) -> UniversalReconciliationResult:
    """Normalize or validate universal mapping request and run pipeline."""
    if request is None:
        if source_a is None or source_b is None:
            raise ValueError("Either request or both source_a and source_b must be provided")
        request = UniversalReconciliationRequest(
            source_a=source_a,
            source_b=source_b,
            tolerance=tolerance,
            output_path=output_path,
            alias_repo=alias_repo,
            cancel_event=eff_cancel,
        )
    else:
        if request.alias_repo is None and alias_repo is not None:
            request.alias_repo = alias_repo
        if request.cancel_event is None:
            request.cancel_event = eff_cancel
    return pipeline.execute(request)


def ensure_alias_repo(alias_repo: Any) -> Any:
    """Return configured alias repository or raise a clear Russian error."""
    if alias_repo is None:
        raise RuntimeError("Алиасы не настроены")
    return alias_repo
