"""Universal Table Mapper & Reconciliation Pipeline."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from core.infra.event_queue import PipelineProgressEvent, WorkerEventQueue
from core.infra.universal_mapper import (
    UniversalComparisonResult,
    export_universal_reconciliation_to_excel,
    read_table_as_universal_rows,
    run_universal_reconciliation,
)

logger = logging.getLogger("UniversalMapperPipeline")


@dataclass(frozen=True)
class TableSourceSpec:
    file_path: Path
    sheet_name: Optional[str] = None
    name_col: Optional[str] = None
    amt_col: str = ""
    id_col: Optional[str] = None
    date_col: Optional[str] = None


@dataclass
class UniversalReconciliationRequest:
    source_a: TableSourceSpec
    source_b: TableSourceSpec
    tolerance: str | float = "0.00"
    output_path: Optional[Path] = None
    alias_repo: Any = None
    cancel_event: Optional[threading.Event] = None


@dataclass
class UniversalReconciliationResult:
    success: bool
    summary: Optional[UniversalComparisonResult] = None
    output_path: Optional[Path] = None
    error_message: Optional[str] = None


class UniversalMapperPipeline:
    """Service pipeline orchestrating universal multi-table reconciliation."""

    def __init__(self, event_queue: Optional[WorkerEventQueue] = None) -> None:
        self.event_queue = event_queue

    def _publish_progress(self, pct: float, message: str) -> None:
        if self.event_queue:
            try:
                self.event_queue.publish(PipelineProgressEvent(percentage=pct, message=message))
            except Exception as e:
                logger.debug("Failed to emit progress event: %s", e)

    def execute(self, request: UniversalReconciliationRequest) -> UniversalReconciliationResult:
        try:
            if request.cancel_event is not None and request.cancel_event.is_set():
                return UniversalReconciliationResult(
                    success=False,
                    error_message="Операция отменена пользователем",
                )
            a = request.source_a
            b = request.source_b

            self._publish_progress(0.15, f"Чтение таблицы А ({a.file_path.name})...")
            rows_a = read_table_as_universal_rows(
                file_path=a.file_path,
                sheet_name=a.sheet_name,
                name_col=a.name_col,
                amount_col=a.amt_col,
                id_col=a.id_col,
                date_col=a.date_col,
            )
            if request.cancel_event is not None and request.cancel_event.is_set():
                return UniversalReconciliationResult(
                    success=False,
                    error_message="Операция отменена пользователем",
                )

            self._publish_progress(0.35, f"Чтение таблицы Б ({b.file_path.name})...")
            rows_b = read_table_as_universal_rows(
                file_path=b.file_path,
                sheet_name=b.sheet_name,
                name_col=b.name_col,
                amount_col=b.amt_col,
                id_col=b.id_col,
                date_col=b.date_col,
            )

            self._publish_progress(0.60, "Сопоставление строк и вычисление дельт...")
            summary = run_universal_reconciliation(
                rows_a=rows_a,
                rows_b=rows_b,
                file_a_name=a.file_path.name,
                file_b_name=b.file_path.name,
                tolerance=request.tolerance,
                alias_repo=request.alias_repo,
            )

            if request.output_path:
                self._publish_progress(0.85, "Формирование итогового Excel-акта сверки...")
                export_universal_reconciliation_to_excel(summary, request.output_path)

            self._publish_progress(
                1.0,
                f"Сверка завершена: сопоставлено {summary.total_matched} из "
                f"{summary.total_rows_a + summary.total_rows_b} ({summary.match_rate_percent}%)",
            )

            return UniversalReconciliationResult(
                success=True,
                summary=summary,
                output_path=request.output_path,
            )
        except Exception as e:
            logger.error("Universal reconciliation pipeline failed: %s", e, exc_info=True)
            return UniversalReconciliationResult(
                success=False,
                error_message=str(e),
            )
