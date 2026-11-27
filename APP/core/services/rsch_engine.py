"""Deep RschEngine for bank statement processing and consolidation (Ticket 05).

Encapsulates reading statement workbooks via Calamine, date/account normalization
via parse_decimal, balance aggregation, and atomic export via ExcelReportWriter.
"""

from __future__ import annotations

import datetime
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence


from core.infra.event_queue import (
    OperationCompletedEvent,
    PipelineProgressEvent,
    WorkerEventQueue,
)
from core.infra.excel import ExcelReportWriter, ExportOptions, ReportSheetSpec
from core.infra.utils import is_file_writable
from core.services.rsch_parser import (
    parse_date_soft,
    read_workbook_statements,
)

logger = logging.getLogger(__name__)

_DEFAULT_RSCH_HEADERS = [
    "Исполнитель",
    "Заказчик",
    "Контрагент",
    "Комментарий",
    "Приход",
    "Расход",
    "Р/С",
    "Источник",
]

_DEFAULT_RSCH_TABLE_HEADERS = [
    "Дата",
    "Исполнитель",
    "Заказчик",
    "Контрагент",
    "Комментарий",
    "Приход",
    "Расход",
    "Р/С",
    "Источник",
]


@dataclass(frozen=True)
class RschRequest:
    """Input request specification for RSCH bank statement processing."""

    target_date: str
    period_mode: str = "day"
    network_path: Optional[str] = None
    output_path: Optional[Path] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    source_paths: Optional[Sequence[Path]] = None
    export_excel: bool = True


@dataclass(frozen=True)
class RschResult:
    """Observable outcome of RSCH statement execution."""

    success: bool
    output_path: Optional[Path]
    total_statements: int
    total_rows: int
    unmapped_rows: int = 0
    error: Optional[str] = None
    execution_time_seconds: float = 0.0
    rows: Sequence[Mapping[str, Any]] = ()


class RschEngine:
    """Deep domain engine for bank statement ingestion and balance consolidation."""

    def __init__(
        self,
        persistence: Optional[Any] = None,
        discovery: Optional[Any] = None,
        excel_writer: Optional[Any] = None,
        event_queue: Optional[WorkerEventQueue] = None,
    ) -> None:
        self.persistence = persistence
        self.discovery = discovery
        self.excel_writer = excel_writer
        self.event_queue = event_queue

    def _publish_progress(
        self,
        pct: float,
        msg: str,
        current_file: Optional[str] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
        file_idx: int = 0,
        total_files: int = 0,
    ) -> None:
        if on_progress is not None:
            try:
                pct_100 = min(100.0, max(0.0, pct * 100.0 if pct <= 1.0 else pct))
                on_progress(pct_100)
            except Exception:
                logger.debug("on_progress callback failed", exc_info=True)
        if on_current_file is not None and current_file is not None:
            try:
                on_current_file(current_file, file_idx, total_files)
            except Exception:
                logger.debug("on_current_file callback failed", exc_info=True)
        if self.event_queue is not None:
            self.event_queue.publish(
                PipelineProgressEvent(
                    percentage=pct,
                    message=msg,
                    current_file=current_file or "",
                    step=file_idx,
                    total_steps=total_files,
                )
            )

    @staticmethod
    def _is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
        return cancel_event is not None and cancel_event.is_set()

    def _resolve_sources(self, request: RschRequest) -> List[Path]:
        if request.source_paths:
            return [Path(p) for p in request.source_paths if Path(p).exists()]
        if request.network_path:
            p = Path(request.network_path)
            if p.is_dir():
                return sorted(
                    [
                        f
                        for f in p.glob("*.xls*")
                        if not f.name.startswith("~$") and f.suffix in (".xlsx", ".xls", ".xlsm")
                    ]
                )
            if p.is_file():
                return [p]
        if self.discovery is not None and hasattr(self.discovery, "get_rsch_sources"):
            discovered = self.discovery.get_rsch_sources()
            if isinstance(discovered, (list, tuple)):
                return [Path(p) for p in discovered if Path(p).exists()]
        return []

    def _resolve_date_filter(
        self, request: RschRequest
    ) -> tuple[str, Optional[datetime.date], Optional[datetime.date]]:
        mode = (request.period_mode or "day").lower()
        if mode in ("all", "all_dates"):
            return "all", None, None
        if mode in ("month", "monthly", "period"):
            start = parse_date_soft(request.start_date)
            end = parse_date_soft(request.end_date)
            if start is None and request.target_date:
                start = parse_date_soft(request.target_date)
            if start is not None and end is None:
                next_month = (
                    datetime.date(start.year + 1, 1, 1)
                    if start.month == 12
                    else datetime.date(start.year, start.month + 1, 1)
                )
                end = next_month - datetime.timedelta(days=1)
            return "period", start, end

        target_date_obj = parse_date_soft(request.target_date)
        return "day", target_date_obj, target_date_obj

    def _read_workbook_statements(
        self,
        file_path: Path,
        filter_mode: str,
        start_d: Optional[datetime.date],
        end_d: Optional[datetime.date],
    ) -> tuple[List[Dict[str, Any]], int]:
        return read_workbook_statements(file_path, filter_mode, start_d, end_d)

    def _build_sheets_spec(
        self,
        rows: List[Dict[str, Any]],
        filter_mode: str,
        target_date: str,
    ) -> List[ReportSheetSpec]:
        sheets: List[ReportSheetSpec] = []
        if filter_mode == "all":
            headers = list(_DEFAULT_RSCH_TABLE_HEADERS)
            table_rows = [
                [
                    r["date"],
                    r["executor"],
                    r["customer"],
                    r["contractor"],
                    r["comment"],
                    float(r["income"]),
                    float(r["expense"]),
                    r["account"],
                    r["source"],
                ]
                for r in rows
            ]
            sheets.append(
                ReportSheetSpec(
                    name="СВОД",
                    headers=headers,
                    rows=table_rows,
                    total_columns=[5, 6],
                )
            )
            return sheets

        def _date_sort_key(date_key: str) -> tuple[int, int, int, int, str]:
            try:
                dt = datetime.datetime.strptime(date_key, "%d.%m.%Y")
                return (0, dt.year, dt.month, dt.day, date_key)
            except ValueError:
                return (1, 9999, 99, 99, date_key)

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            grouped.setdefault(r["date"], []).append(r)

        headers = list(_DEFAULT_RSCH_HEADERS)
        for d_str in sorted(grouped.keys(), key=_date_sort_key):
            group_rows = grouped[d_str]
            formatted_rows = [
                [
                    r["executor"],
                    r["customer"],
                    r["contractor"],
                    r["comment"],
                    float(r["income"]),
                    float(r["expense"]),
                    r["account"],
                    r["source"],
                ]
                for r in group_rows
            ]
            sheets.append(
                ReportSheetSpec(
                    name=d_str,
                    headers=headers,
                    rows=formatted_rows,
                    total_columns=[4, 5],
                )
            )
        if not sheets:
            sheets.append(
                ReportSheetSpec(
                    name=target_date or "РСЧ",
                    headers=headers,
                    rows=[],
                    total_columns=[4, 5],
                )
            )
        return sheets

    def process_statements(
        self,
        request: RschRequest,
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[float], None]] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> RschResult:
        """Process bank statement workbooks, aggregate balances, and export atomically."""
        t0 = time.monotonic()
        if self._is_cancelled(cancel_event):
            return RschResult(
                success=False,
                output_path=None,
                total_statements=0,
                total_rows=0,
                error="Операция отменена",
                execution_time_seconds=time.monotonic() - t0,
            )

        sources = self._resolve_sources(request)
        if not sources:
            return RschResult(
                success=False,
                output_path=None,
                total_statements=0,
                total_rows=0,
                error="Файлы выписок РСЧ не найдены",
                execution_time_seconds=time.monotonic() - t0,
            )

        output_path: Optional[Path] = request.output_path
        if request.export_excel:
            output_path = output_path or Path(f"РСЧ_отчет_{request.target_date}.xlsx")
            if output_path.exists() and not is_file_writable(str(output_path)):
                return RschResult(
                    success=False,
                    output_path=None,
                    total_statements=len(sources),
                    total_rows=0,
                    error=f"Файл '{output_path.name}' заблокирован в Excel. Закройте его и повторите.",
                    execution_time_seconds=time.monotonic() - t0,
                )

        filter_mode, start_d, end_d = self._resolve_date_filter(request)
        all_rows: List[Dict[str, Any]] = []
        total_unmapped = 0
        total_files = len(sources)

        for idx, src in enumerate(sources, start=1):
            if self._is_cancelled(cancel_event):
                return RschResult(
                    success=False,
                    output_path=None,
                    total_statements=total_files,
                    total_rows=len(all_rows),
                    unmapped_rows=total_unmapped,
                    error="Операция отменена",
                    execution_time_seconds=time.monotonic() - t0,
                    rows=all_rows,
                )

            progress_pct = 0.10 + (idx / total_files) * 0.60
            self._publish_progress(
                progress_pct,
                f"Чтение выписки {idx}/{total_files}: {src.name}",
                current_file=src.name,
                on_progress=on_progress,
                on_current_file=on_current_file,
                file_idx=idx,
                total_files=total_files,
            )

            file_rows, unmapped = self._read_workbook_statements(src, filter_mode, start_d, end_d)
            all_rows.extend(file_rows)
            total_unmapped += unmapped

        if not all_rows:
            return RschResult(
                success=False,
                output_path=None,
                total_statements=total_files,
                total_rows=0,
                unmapped_rows=total_unmapped,
                error="РСЧ: нет строк за выбранную дату",
                execution_time_seconds=time.monotonic() - t0,
            )

        if self._is_cancelled(cancel_event):
            return RschResult(
                success=False,
                output_path=None,
                total_statements=total_files,
                total_rows=len(all_rows),
                unmapped_rows=total_unmapped,
                error="Операция отменена",
                execution_time_seconds=time.monotonic() - t0,
                rows=all_rows,
            )

        if not request.export_excel:
            self._publish_progress(
                1.0, f"РСЧ выписки прочитаны ({len(all_rows)} строк)", on_progress=on_progress
            )
            return RschResult(
                success=True,
                output_path=None,
                total_statements=total_files,
                total_rows=len(all_rows),
                unmapped_rows=total_unmapped,
                error=None,
                execution_time_seconds=time.monotonic() - t0,
                rows=all_rows,
            )

        assert output_path is not None
        self._publish_progress(0.80, "Формирование отчета РСЧ", on_progress=on_progress)
        sheets = self._build_sheets_spec(all_rows, filter_mode, request.target_date)

        writer = (
            self.excel_writer
            if (self.excel_writer is not None and hasattr(self.excel_writer, "write_workbook"))
            else ExcelReportWriter()
        )
        self._publish_progress(0.90, "Запись файла Excel", on_progress=on_progress)
        export_res = writer.write_workbook(
            target_path=output_path,
            sheets=sheets,
            options=ExportOptions(atomic_replace=True, create_backup=True),
        )

        if not export_res.success:
            return RschResult(
                success=False,
                output_path=None,
                total_statements=total_files,
                total_rows=len(all_rows),
                unmapped_rows=total_unmapped,
                error=export_res.warning or "Ошибка записи файла Excel",
                execution_time_seconds=time.monotonic() - t0,
                rows=all_rows,
            )

        self._publish_progress(
            1.0, f"РСЧ отчет сформирован ({len(all_rows)} строк)", on_progress=on_progress
        )
        if self.event_queue is not None:
            self.event_queue.publish(
                OperationCompletedEvent(
                    success=True,
                    message=f"РСЧ отчет сформирован: {len(all_rows)} строк из {total_files} файлов",
                    output_path=export_res.output_path or output_path,
                )
            )

        return RschResult(
            success=True,
            output_path=export_res.output_path or output_path,
            total_statements=total_files,
            total_rows=len(all_rows),
            unmapped_rows=total_unmapped,
            error=None,
            execution_time_seconds=time.monotonic() - t0,
            rows=all_rows,
        )


__all__ = [
    "RschEngine",
    "RschRequest",
    "RschResult",
]
