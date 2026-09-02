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
from typing import Any, Dict, List, Mapping, Optional, Sequence, cast

from core.app.curator_paths import (
    filter_employees_for_curator,
    get_curator_config,
    get_enabled_curator_employee_keys,
    is_report_writable,
    resolve_report_path,
)
from core.app.file_processor import run_engine
from core.app.message_formatting import normalize_consolidation_dates
from core.domain.data_loss_log import record_loss
from core.domain.interfaces import IDataSource, IValidator
from core.infra.event_queue import OperationCompletedEvent, PipelineProgressEvent, WorkerEventQueue
from core.infra.excel import ExcelReportWriter, ExportOptions, ReportSheetSpec
from core.infra.export_helpers import (
    DEFAULT_HEADERS,
    _CURATOR_HEADERS,
    get_row_values,
    group_rows_by_valid_date,
)
from core.infra.utils import is_file_writable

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

    def _publish_progress(self, pct: float, msg: str) -> None:
        if self.event_queue is not None:
            self.event_queue.publish(PipelineProgressEvent(percentage=pct, message=msg))

    @staticmethod
    def _is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
        return cancel_event is not None and cancel_event.is_set()

    def _resolve_period_dates(
        self, request: ConsolidationRequest
    ) -> tuple[str, Optional[str], Optional[str], Optional[str], Optional[str]]:
        mode = (request.period_mode or "day").lower()
        try:
            if mode in ("month", "monthly"):
                session_type = "monthly"
                if request.start_date and request.end_date:
                    t, s, e, err, _ = normalize_consolidation_dates(
                        None, request.start_date, request.end_date
                    )
                    return session_type, t, s, e, err
                t, s, e, err, _ = normalize_consolidation_dates(request.target_date, None, None)
                return session_type, t, s, e, err
            if mode in ("all_dates", "all"):
                return "all_dates", None, None, None, None
            session_type = "daily"
            t, s, e, err, _ = normalize_consolidation_dates(request.target_date, None, None)
            return session_type, t, s, e, err
        except (ValueError, Exception) as exc:
            return "daily", None, None, None, f"Неверный формат даты: {exc}"

    def _resolve_curator_config(
        self, request: ConsolidationRequest
    ) -> tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
        cfg: Dict[str, Any] = {}
        if self.config_controller is not None:
            cfg = getattr(self.config_controller, "config", {}) or {}
        elif self.discovery is not None and hasattr(self.discovery, "config_controller"):
            cfg = getattr(self.discovery.config_controller, "config", {}) or {}
        curator_cfg = get_curator_config(cfg, request.curator) if cfg else None
        return curator_cfg, cfg

    def _resolve_employee_map(
        self,
        request: ConsolidationRequest,
        curator_config: Optional[Dict[str, Any]],
        config: Dict[str, Any],
    ) -> Dict[str, List[Dict[str, Any]]]:
        if request.employee_map is not None:
            res: Dict[str, List[Dict[str, Any]]] = {}
            for emp, paths in request.employee_map.items():
                metas: List[Dict[str, Any]] = []
                for p in paths:
                    if isinstance(p, dict):
                        metas.append(dict(p))
                    else:
                        p_str = str(p)
                        metas.append({"path": p_str, "name": Path(p_str).name})
                res[str(emp)] = metas
            return res

        if self.discovery is not None and hasattr(self.discovery, "get_employees_map"):
            discovered = self.discovery.get_employees_map(allow_network_scan=True)
            if config and curator_config:
                return filter_employees_for_curator(
                    discovered,
                    curator_config,
                    get_enabled_curator_employee_keys(config),
                )
            return cast(Dict[str, List[Dict[str, Any]]], discovered)

        return {}

    def _resolve_target_path(
        self, request: ConsolidationRequest, curator_config: Optional[Dict[str, Any]]
    ) -> Path:
        if request.output_path is not None:
            return Path(request.output_path)
        if self.config_controller is not None:
            return resolve_report_path(self.config_controller, curator_config)
        return Path(f"Master_Report_{request.curator or 'general'}.xlsx")

    def _check_report_writable(
        self, output_path: Path, curator_config: Optional[Dict[str, Any]]
    ) -> bool:
        if self.config_controller is not None and not is_report_writable(
            self.config_controller, curator_config
        ):
            return False
        if output_path.exists() and not is_file_writable(str(output_path)):
            return False
        return True

    def _ingest_curator_files(
        self,
        employees_map: Dict[str, List[Dict[str, Any]]],
        session_id: str,
        eff_target: Optional[str],
        eff_start: Optional[str],
        eff_end: Optional[str],
        cancel_event: Optional[threading.Event],
    ) -> tuple[bool, List[Dict[str, str]]]:
        if not (self.persistence and self.ingestion and self.validator):
            return True, []

        file_errors: List[Dict[str, str]] = []

        def _on_prog(p: float) -> None:
            self._publish_progress(0.10 + (p / 100.0) * 0.50, f"Чтение файлов: {p:.0f}%")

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
        unmapped_count = 0
        for row in rows:
            emp = row.get("Сотрудник") or row.get("Источник")
            company = row.get("ЗАКАЗЧИК (название проекта, наименование ЮЛ)") or row.get("Компания")
            if not emp or not company or company in ("Не указано", "Unknown", ""):
                unmapped_count += 1
                record_loss(
                    source=str(source_path),
                    kind="unmapped_row",
                    reason="Строка без привязки сотрудника или заказчика",
                    original_value=str(row),
                )
        for err in template_errors:
            unmapped_count += 1
            record_loss(
                source=str(err.get("path") or source_path),
                kind="template_error",
                reason=str(err.get("error") or "Ошибка шаблона"),
                original_value=str(err),
            )
        return unmapped_count

    def _build_sheets(
        self,
        data: Sequence[Dict[str, Any]],
        target_date: str,
        curator: Optional[str],
        template_errors: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> List[ReportSheetSpec]:
        headers = list(_CURATOR_HEADERS.get(curator or "", DEFAULT_HEADERS))
        currency_cols = {
            "Приход",
            "Расход",
            "Комиссия",
            "ИТОГ",
            "ОТПРАВКА ТРАНЗИТНЫХ ОБЯЗАТЕЛЬСТВ",
        }
        total_cols = [i for i, h in enumerate(headers, start=1) if h in currency_cols]

        grouped = group_rows_by_valid_date(list(data), "output")
        sheets: List[ReportSheetSpec] = []
        if not grouped:
            rows = [get_row_values(r, curator=curator) for r in data]
            sheet_name = target_date if (target_date and target_date != "all") else "СВОД"
            sheets.append(
                ReportSheetSpec(
                    name=sheet_name,
                    headers=headers,
                    rows=rows,
                    total_columns=total_cols,
                )
            )
        else:
            for date_str, group_rows in sorted(grouped.items()):
                rows = [get_row_values(r, curator=curator) for r in group_rows]
                sheets.append(
                    ReportSheetSpec(
                        name=date_str,
                        headers=headers,
                        rows=rows,
                        total_columns=total_cols,
                    )
                )

        if template_errors:
            err_headers = ["Файл", "Ошибка", "Тип"]
            err_rows = [
                [
                    str(e.get("path") or ""),
                    str(e.get("error") or ""),
                    str(e.get("error_type") or ""),
                ]
                for e in template_errors
            ]
            sheets.append(
                ReportSheetSpec(
                    name="Ошибки шаблона",
                    headers=err_headers,
                    rows=err_rows,
                )
            )

        return sheets

    def _write_output(
        self,
        consolidated_data: List[Dict[str, Any]],
        output_path: Path,
        request: ConsolidationRequest,
        curator_config: Optional[Dict[str, Any]],
        template_errors: List[Dict[str, Any]],
    ) -> tuple[bool, Optional[Path], Optional[str]]:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if self.excel_writer is not None and hasattr(self.excel_writer, "write_workbook"):
            sheets = self._build_sheets(
                consolidated_data, request.target_date, request.curator, template_errors
            )
            res = self.excel_writer.write_workbook(
                target_path=output_path,
                sheets=sheets,
                options=ExportOptions(create_backup=True, atomic_replace=True),
            )
            if not res.success:
                return False, None, res.warning or "Ошибка записи файла Excel"
            return True, res.output_path, None

        if self.excel_writer is not None and hasattr(self.excel_writer, "write_report"):
            write_kwargs: Dict[str, Any] = {}
            if template_errors:
                write_kwargs["template_errors"] = template_errors
            if curator_config:
                write_kwargs["curator"] = request.curator
                write_kwargs["curator_config"] = curator_config
            write_ok = bool(
                self.excel_writer.write_report(consolidated_data, output_path, **write_kwargs)
            )
            if not write_ok:
                return False, None, "Ошибка записи файла Excel"
            return True, output_path, None

        writer = ExcelReportWriter()
        sheets = self._build_sheets(
            consolidated_data, request.target_date, request.curator, template_errors
        )
        res = writer.write_workbook(
            target_path=output_path,
            sheets=sheets,
            options=ExportOptions(create_backup=True, atomic_replace=True),
        )
        if not res.success:
            return False, None, res.warning or "Ошибка записи файла Excel"
        return True, res.output_path, None

    def _prepare_consolidation_context(
        self,
        request: ConsolidationRequest,
        cancel_event: Optional[threading.Event],
        t0: float,
    ) -> tuple[
        Optional[ConsolidationResult],
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[str],
        Optional[Path],
        Optional[Dict[str, Any]],
        Optional[Dict[str, Any]],
    ]:
        if self._is_cancelled(cancel_event):
            return (
                ConsolidationResult(
                    success=False,
                    output_path=None,
                    total_rows=0,
                    unmapped_rows=0,
                    error="Операция отменена",
                    execution_time_seconds=time.monotonic() - t0,
                ),
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            )

        session_type, eff_target, eff_start, eff_end, date_err = self._resolve_period_dates(request)
        if date_err:
            return (
                ConsolidationResult(
                    success=False,
                    output_path=None,
                    total_rows=0,
                    unmapped_rows=0,
                    error=date_err,
                    execution_time_seconds=time.monotonic() - t0,
                ),
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            )

        curator_config, cfg = self._resolve_curator_config(request)
        output_path = self._resolve_target_path(request, curator_config)

        if not self._check_report_writable(output_path, curator_config):
            return (
                ConsolidationResult(
                    success=False,
                    output_path=None,
                    total_rows=0,
                    unmapped_rows=0,
                    error="Файл отчета занят в Excel! Закройте его и повторите.",
                    execution_time_seconds=time.monotonic() - t0,
                ),
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            )

        employees_map = self._resolve_employee_map(request, curator_config, cfg)
        if not employees_map:
            record_loss(
                source="ConsolidationEngine",
                kind="no_files",
                reason=f"No curator files found for date {request.target_date}",
            )
            return (
                ConsolidationResult(
                    success=False,
                    output_path=None,
                    total_rows=0,
                    unmapped_rows=0,
                    error="Файлы кураторов не найдены",
                    execution_time_seconds=time.monotonic() - t0,
                ),
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            )

        return (
            None,
            session_type,
            eff_target,
            eff_start,
            eff_end,
            output_path,
            curator_config,
            employees_map,
        )

    def _run_session_ingestion(
        self,
        employees_map: Dict[str, Any],
        session_type: Optional[str],
        eff_target: Optional[str],
        eff_start: Optional[str],
        eff_end: Optional[str],
        cancel_event: Optional[threading.Event],
    ) -> tuple[bool, str, List[Dict[str, Any]]]:
        session_id = str(uuid.uuid4())
        if self.persistence and hasattr(self.persistence, "save_session"):
            meta: Dict[str, Any] = {"type": session_type}
            if eff_target:
                meta["date"] = eff_target
            if eff_start and eff_end:
                meta["start_date"] = eff_start
                meta["end_date"] = eff_end
            self.persistence.save_session(session_id, meta)

        ingest_ok, file_errors = self._ingest_curator_files(
            employees_map, session_id, eff_target, eff_start, eff_end, cancel_event
        )
        for ferr in file_errors:
            record_loss(
                source=str(ferr.get("path") or ""),
                kind="file_error",
                reason=str(ferr.get("error") or "Ошибка чтения файла"),
            )

        if not ingest_ok:
            if self.persistence and hasattr(self.persistence, "update_session_status"):
                self.persistence.update_session_status(session_id, "failed")
            return False, session_id, file_errors
        return True, session_id, file_errors

    def consolidate(
        self,
        request: ConsolidationRequest,
        cancel_event: Optional[threading.Event] = None,
    ) -> ConsolidationResult:
        """Consolidate multi-curator financial transactions into output report."""
        t0 = time.monotonic()
        self._publish_progress(0.05, f"Запуск консолидации: {request.target_date}")

        (
            early_exit,
            session_type,
            eff_target,
            eff_start,
            eff_end,
            output_path,
            curator_config,
            employees_map,
        ) = self._prepare_consolidation_context(request, cancel_event, t0)
        if early_exit or output_path is None or employees_map is None:
            return early_exit or ConsolidationResult(
                success=False,
                output_path=None,
                total_rows=0,
                unmapped_rows=0,
                error="Ошибка контекста",
                execution_time_seconds=time.monotonic() - t0,
            )

        ingest_ok, session_id, file_errors = self._run_session_ingestion(
            employees_map, session_type, eff_target, eff_start, eff_end, cancel_event
        )
        if not ingest_ok:
            return ConsolidationResult(
                success=False,
                output_path=None,
                total_rows=0,
                unmapped_rows=0,
                error="Не удалось обработать файлы сотрудников",
                execution_time_seconds=time.monotonic() - t0,
            )

        if self._is_cancelled(cancel_event):
            if self.persistence and hasattr(self.persistence, "update_session_status"):
                self.persistence.update_session_status(session_id, "cancelled")
            return ConsolidationResult(
                success=False,
                output_path=None,
                total_rows=0,
                unmapped_rows=0,
                error="Операция отменена",
                execution_time_seconds=time.monotonic() - t0,
            )

        self._publish_progress(0.70, "Применение финансовых правил")
        consolidated_data = self._apply_domain_logic(session_id, request, curator_config)

        if not consolidated_data:
            if self.persistence and hasattr(self.persistence, "update_session_status"):
                self.persistence.update_session_status(session_id, "failed")
            record_loss(
                source=str(output_path),
                kind="empty_data",
                reason=f"No data for date {request.target_date}",
            )
            return ConsolidationResult(
                success=False,
                output_path=None,
                total_rows=0,
                unmapped_rows=0,
                error="Нет данных для формирования отчета",
                execution_time_seconds=time.monotonic() - t0,
            )

        template_errors = (
            self.persistence.get_template_errors(session_id)
            if self.persistence and hasattr(self.persistence, "get_template_errors")
            else []
        )
        unmapped_count = self._audit_unmapped_rows(consolidated_data, template_errors, output_path)

        self._publish_progress(0.85, "Запись файла отчета")
        write_ok, final_path, write_err = self._write_output(
            consolidated_data, output_path, request, curator_config, template_errors
        )
        if not write_ok or final_path is None:
            if self.persistence and hasattr(self.persistence, "update_session_status"):
                self.persistence.update_session_status(session_id, "failed")
            return ConsolidationResult(
                success=False,
                output_path=None,
                total_rows=len(consolidated_data),
                unmapped_rows=unmapped_count,
                error=write_err or "Ошибка записи отчета",
                execution_time_seconds=time.monotonic() - t0,
            )

        if self.persistence and hasattr(self.persistence, "update_session_status"):
            status = (
                "completed_with_warnings" if (unmapped_count > 0 or file_errors) else "completed"
            )
            self.persistence.update_session_status(session_id, status)

        self._publish_progress(1.0, f"Консолидация завершена ({len(consolidated_data)} строк)")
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
