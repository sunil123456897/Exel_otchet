"""Deep ConsolidationEngine for multi-curator financial consolidation (Ticket 04).

Encapsulates curator file discovery, Calamine spreadsheet ingestion, row validation,
financial rules application, data loss audit logging, and atomic Excel persistence
behind a clean request/response seam.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, cast

from core.app.file_processor import run_engine
from core.domain.data_loss_log import record_loss
from core.domain.interfaces import IDataSource, IValidator
from core.infra.event_queue import OperationCompletedEvent, PipelineProgressEvent, WorkerEventQueue
from core.infra.excel import ReportSheetSpec
from core.infra.utils import is_file_writable
from core.services.consolidation_export import (
    PreparedConsolidationContext,
    audit_unmapped_rows,
    build_consolidation_sheets,
    check_report_writable,
    is_cancelled as _ctx_cancelled,
    resolve_curator_config,
    resolve_employee_map,
    resolve_period_dates,
    resolve_target_path,
    write_consolidation_output,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConsolidationRequest:
    """Input request for financial consolidation run."""

    target_date: str
    curator: Optional[str] = None
    period_mode: str = "day"
    network_path: Optional[str] = None
    output_path: Optional[Path] = None
    employee_map: Optional[Mapping[str, Sequence[Any]]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


@dataclass(frozen=True)
class ConsolidationResult:
    """Observable outcome of consolidation execution."""

    success: bool
    output_path: Optional[Path]
    total_rows: int
    unmapped_rows: int
    error: Optional[str] = None
    execution_time_seconds: float = 0.0


def _fail_result(
    error: str,
    t0: float,
    total_rows: int = 0,
    unmapped_rows: int = 0,
) -> ConsolidationResult:
    return ConsolidationResult(
        success=False,
        output_path=None,
        total_rows=total_rows,
        unmapped_rows=unmapped_rows,
        error=error,
        execution_time_seconds=time.monotonic() - t0,
    )


class ConsolidationEngine:
    """Deep domain engine executing multi-curator financial consolidation."""

    def __init__(
        self,
        persistence: Optional[Any] = None,
        discovery: Optional[Any] = None,
        logic_service: Optional[Any] = None,
        excel_writer: Optional[Any] = None,
        event_queue: Optional[WorkerEventQueue] = None,
        config_controller: Optional[Any] = None,
        ingestion: Optional[IDataSource] = None,
        validator: Optional[IValidator] = None,
    ) -> None:
        self.persistence = persistence
        self.discovery = discovery
        self.logic_service = logic_service
        self.excel_writer = excel_writer
        self.event_queue = event_queue
        self.config_controller = config_controller
        self.ingestion = ingestion
        self.validator = validator

    def _publish_progress(
        self,
        pct: float,
        msg: str,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> None:
        if on_progress is not None:
            try:
                pct_100 = min(100.0, max(0.0, pct * 100.0 if pct <= 1.0 else pct))
                on_progress(pct_100)
            except Exception:
                logger.debug("on_progress callback failed", exc_info=True)
        if self.event_queue is not None:
            self.event_queue.publish(PipelineProgressEvent(percentage=pct, message=msg))

    @staticmethod
    def _is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
        return _ctx_cancelled(cancel_event)

    def _update_session_status(self, session_id: str, status: str) -> None:
        if self.persistence and hasattr(self.persistence, "update_session_status"):
            self.persistence.update_session_status(session_id, status)

    def _check_report_writable(
        self, output_path: Path, curator_config: Optional[Dict[str, Any]]
    ) -> bool:
        # Pass module-level `is_file_writable` so tests patching this symbol keep working.
        return check_report_writable(
            output_path,
            self.config_controller,
            curator_config,
            is_file_writable_fn=is_file_writable,
        )

    def _ingest_curator_files(
        self,
        employees_map: Dict[str, List[Dict[str, Any]]],
        session_id: str,
        eff_target: Optional[str],
        eff_start: Optional[str],
        eff_end: Optional[str],
        cancel_event: Optional[threading.Event],
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> tuple[bool, List[Dict[str, str]]]:
        if not (self.persistence and self.ingestion and self.validator):
            return True, []

        file_errors: List[Dict[str, str]] = []

        def _on_prog(p: float) -> None:
            pct = 0.10 + (p / 100.0) * 0.50
            self._publish_progress(pct, f"Чтение файлов: {p:.0f}%", on_progress=on_progress)

        ok = run_engine(
            persistence=self.persistence,
            ingestion=self.ingestion,
            validator=self.validator,
            employees_map=employees_map,
            session_id=session_id,
            target_date_str=eff_target,
            on_progress=_on_prog,
            start_date_str=eff_start,
            end_date_str=eff_end,
            on_file_error=file_errors.extend,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )
        return ok, file_errors

    def _apply_domain_logic(
        self,
        session_id: str,
        request: ConsolidationRequest,
        curator_config: Optional[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        if self.logic_service is not None:
            if hasattr(self.logic_service, "consolidate"):
                return cast(
                    List[Dict[str, Any]],
                    self.logic_service.consolidate(
                        session_id=session_id,
                        curator=request.curator,
                        curator_config=curator_config,
                    ),
                )
            if hasattr(self.logic_service, "apply_financial_rules"):
                raw: List[Dict[str, Any]] = []
                if self.persistence and hasattr(self.persistence, "get_consolidated_data"):
                    raw = self.persistence.get_consolidated_data(session_id)
                return cast(
                    List[Dict[str, Any]],
                    self.logic_service.apply_financial_rules(
                        raw,
                        curator=request.curator,
                        curator_config=curator_config,
                    ),
                )
        if self.persistence and hasattr(self.persistence, "get_consolidated_data"):
            return cast(List[Dict[str, Any]], self.persistence.get_consolidated_data(session_id))
        return []

    def _audit_unmapped_rows(
        self,
        rows: Sequence[Dict[str, Any]],
        template_errors: Sequence[Dict[str, Any]],
        source_path: Path,
    ) -> int:
        # Pass module-level `record_loss` so test patches on this module apply cleanly.
        return audit_unmapped_rows(rows, template_errors, source_path, record_loss_fn=record_loss)

    def _build_sheets(
        self,
        data: Sequence[Dict[str, Any]],
        target_date: str,
        curator: Optional[str],
        template_errors: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> List[ReportSheetSpec]:
        return build_consolidation_sheets(data, target_date, curator, template_errors)

    def _write_output(
        self,
        consolidated_data: List[Dict[str, Any]],
        output_path: Path,
        request: ConsolidationRequest,
        curator_config: Optional[Dict[str, Any]],
        template_errors: List[Dict[str, Any]],
    ) -> tuple[bool, Optional[Path], Optional[str]]:
        return write_consolidation_output(
            self.excel_writer,
            consolidated_data,
            output_path,
            request.target_date,
            request.curator,
            curator_config,
            template_errors,
        )

    def _prepare_consolidation_context(
        self,
        request: ConsolidationRequest,
        cancel_event: Optional[threading.Event],
        t0: float,
    ) -> tuple[Optional[ConsolidationResult], Optional[PreparedConsolidationContext]]:
        if self._is_cancelled(cancel_event):
            return _fail_result("Операция отменена", t0), None

        session_type, eff_target, eff_start, eff_end, date_err = resolve_period_dates(
            request.target_date, request.period_mode, request.start_date, request.end_date
        )
        if date_err:
            return _fail_result(date_err, t0), None

        curator_config, cfg = resolve_curator_config(
            self.config_controller, self.discovery, request.curator
        )
        output_path = resolve_target_path(
            request.output_path, request.curator, self.config_controller, curator_config
        )
        if not self._check_report_writable(output_path, curator_config):
            return _fail_result("Файл отчета занят в Excel! Закройте его и повторите.", t0), None

        employees_map = resolve_employee_map(
            request.employee_map, self.discovery, curator_config, cfg
        )
        if not employees_map:
            record_loss(
                source="ConsolidationEngine",
                kind="no_files",
                reason=f"No curator files found for date {request.target_date}",
            )
            return _fail_result("Файлы кураторов не найдены", t0), None

        ctx = PreparedConsolidationContext(
            session_type=session_type,
            eff_target=eff_target,
            eff_start=eff_start,
            eff_end=eff_end,
            output_path=output_path,
            curator_config=curator_config,
            employees_map=employees_map,
        )
        return None, ctx

    def _run_session_ingestion(
        self,
        ctx: PreparedConsolidationContext,
        cancel_event: Optional[threading.Event],
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> tuple[bool, str, List[Dict[str, str]]]:
        session_id = str(uuid.uuid4())
        if self.persistence and hasattr(self.persistence, "save_session"):
            meta: Dict[str, Any] = {"type": ctx.session_type}
            if ctx.eff_target:
                meta["date"] = ctx.eff_target
            if ctx.eff_start and ctx.eff_end:
                meta["start_date"] = ctx.eff_start
                meta["end_date"] = ctx.eff_end
            self.persistence.save_session(session_id, meta)

        ingest_ok, file_errors = self._ingest_curator_files(
            ctx.employees_map,
            session_id,
            ctx.eff_target,
            ctx.eff_start,
            ctx.eff_end,
            cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )
        for ferr in file_errors:
            record_loss(
                source=str(ferr.get("path") or ""),
                kind="file_error",
                reason=str(ferr.get("error") or "Ошибка чтения файла"),
            )

        if not ingest_ok:
            self._update_session_status(session_id, "failed")
            return False, session_id, file_errors
        return True, session_id, file_errors

    def consolidate(
        self,
        request: ConsolidationRequest,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> ConsolidationResult:
        """Consolidate multi-curator financial transactions into output report."""
        t0 = time.monotonic()
        self._publish_progress(
            0.05, f"Запуск консолидации: {request.target_date}", on_progress=on_progress
        )

        early_exit, ctx = self._prepare_consolidation_context(request, cancel_event, t0)
        if early_exit or ctx is None:
            return early_exit or _fail_result("Ошибка контекста", t0)

        ingest_ok, session_id, file_errors = self._run_session_ingestion(
            ctx,
            cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )
        if not ingest_ok:
            return _fail_result("Не удалось обработать файлы сотрудников", t0)

        if self._is_cancelled(cancel_event):
            self._update_session_status(session_id, "cancelled")
            return _fail_result("Операция отменена", t0)

        self._publish_progress(0.70, "Применение финансовых правил", on_progress=on_progress)
        consolidated_data = self._apply_domain_logic(session_id, request, ctx.curator_config)
        if not consolidated_data:
            self._update_session_status(session_id, "failed")
            record_loss(
                source=str(ctx.output_path),
                kind="empty_data",
                reason=f"No data for date {request.target_date}",
            )
            return _fail_result("Нет данных для формирования отчета", t0)

        template_errors = (
            self.persistence.get_template_errors(session_id)
            if self.persistence and hasattr(self.persistence, "get_template_errors")
            else []
        )
        unmapped_count = self._audit_unmapped_rows(
            consolidated_data, template_errors, ctx.output_path
        )

        self._publish_progress(0.85, "Запись файла отчета", on_progress=on_progress)
        write_ok, final_path, write_err = self._write_output(
            consolidated_data, ctx.output_path, request, ctx.curator_config, template_errors
        )
        if not write_ok or final_path is None:
            self._update_session_status(session_id, "failed")
            return _fail_result(
                write_err or "Ошибка записи отчета",
                t0,
                total_rows=len(consolidated_data),
                unmapped_rows=unmapped_count,
            )

        status = "completed_with_warnings" if (unmapped_count > 0 or file_errors) else "completed"
        self._update_session_status(session_id, status)

        self._publish_progress(
            1.0,
            f"Консолидация завершена ({len(consolidated_data)} строк)",
            on_progress=on_progress,
        )
        if self.event_queue is not None:
            self.event_queue.publish(
                OperationCompletedEvent(
                    success=True,
                    message=f"Консолидация завершена: {len(consolidated_data)} строк",
                    output_path=final_path,
                )
            )

        return ConsolidationResult(
            success=True,
            output_path=final_path,
            total_rows=len(consolidated_data),
            unmapped_rows=unmapped_count,
            error=None,
            execution_time_seconds=time.monotonic() - t0,
        )


__all__ = [
    "ConsolidationEngine",
    "ConsolidationRequest",
    "ConsolidationResult",
]
