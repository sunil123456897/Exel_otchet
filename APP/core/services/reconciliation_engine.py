"""Deep ReconciliationEngine for transaction discrepancy reconciliation (Ticket 05).

Encapsulates 4-tier matching cascade execution via MatchingCascadeEngine,
discrepancy analysis, and atomic multi-sheet reporting via ExcelReportWriter.
"""

from __future__ import annotations

import datetime
import logging
import threading
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence


from core.domain.matching import (
    MatchCandidate,
    MatchingCascadeEngine,
    MatchingOptions,
)
from core.infra.event_queue import (
    OperationCompletedEvent,
    PipelineProgressEvent,
    WorkerEventQueue,
)
from core.infra.excel import ExcelReportWriter, ExportOptions, ReportSheetSpec
from core.infra.utils import is_file_writable
from core.services.reconciliation_formatter import (
    RECONCILIATION_HEADERS,
    build_reconciliation_sheet_spec,
    candidates_from_records,
    collect_master_candidates_from_file,
    collect_rsch_candidates_from_file,
)

logger = logging.getLogger(__name__)

_RECONCILIATION_HEADERS = list(RECONCILIATION_HEADERS)


@dataclass(frozen=True)
class ReconciliationRequest:
    """Input request specification for discrepancy reconciliation run."""

    master_file: Optional[Path] = None
    rsch_file: Optional[Path] = None
    tolerance: Decimal = Decimal("0.00")
    output_path: Optional[Path] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    curator_code: Optional[str] = None
    master_files: Optional[Mapping[str, Path]] = None
    master_records: Optional[Sequence[Mapping[str, Any]]] = None
    rsch_records: Optional[Sequence[Mapping[str, Any]]] = None


@dataclass(frozen=True)
class ReconciliationResult:
    """Observable outcome of discrepancy reconciliation execution."""

    success: bool
    output_path: Optional[Path]
    matched_count: int
    discrepancy_count: int
    unmapped_count: int
    match_rate: float
    error: Optional[str] = None


def _parse_date_soft(val: Any) -> Optional[datetime.date]:
    """Safely convert value to date object."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime.date):
        return val if not isinstance(val, datetime.datetime) else val.date()
    val_str = str(val).strip()
    if not val_str:
        return None
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%Y.%m.%d"):
        try:
            return datetime.datetime.strptime(val_str, fmt).date()
        except ValueError:
            continue
    return None


class ReconciliationEngine:
    """Deep domain engine for master vs RSCH discrepancy reconciliation."""

    def __init__(
        self,
        alias_resolver: Optional[Any] = None,
        excel_writer: Optional[Any] = None,
        event_queue: Optional[WorkerEventQueue] = None,
    ) -> None:
        self.alias_resolver = alias_resolver
        self.excel_writer = excel_writer
        self.event_queue = event_queue
        self.cascade_engine = MatchingCascadeEngine(alias_resolver=alias_resolver)

    def _publish_progress(self, pct: float, msg: str) -> None:
        if self.event_queue is not None:
            self.event_queue.publish(PipelineProgressEvent(percentage=pct, message=msg))

    @staticmethod
    def _is_cancelled(cancel_event: Optional[threading.Event]) -> bool:
        return cancel_event is not None and cancel_event.is_set()

    def _read_rsch_candidates_from_file(
        self,
        rsch_path: Path,
        start_d: Optional[datetime.date],
        end_d: Optional[datetime.date],
    ) -> List[MatchCandidate]:
        return collect_rsch_candidates_from_file(rsch_path, start_d, end_d)

    def _read_master_candidates_from_file(
        self,
        master_path: Path,
        curator_name: str,
    ) -> List[MatchCandidate]:
        return collect_master_candidates_from_file(master_path, curator_name)

    def _candidates_from_records(
        self,
        records: Sequence[Mapping[str, Any]],
        prefix: str,
    ) -> List[MatchCandidate]:
        return candidates_from_records(records, prefix)

    def _reconcile_single_sheet(
        self,
        sheet_name: str,
        master_candidates: List[MatchCandidate],
        rsch_candidates: List[MatchCandidate],
        tolerance: Decimal,
    ) -> tuple[ReportSheetSpec, int, int, int]:
        opts = MatchingOptions(
            tolerance=tolerance,
            fuzzy_threshold=0.85,
            bigram_threshold=0.80,
            allow_partial_name=True,
            audit_unmapped=True,
            allow_id_match=False,
        )
        summary = self.cascade_engine.match(master_candidates, rsch_candidates, options=opts)
        return build_reconciliation_sheet_spec(sheet_name, summary, tolerance)

    def reconcile(
        self,
        request: ReconciliationRequest,
        cancel_event: Optional[threading.Event] = None,
    ) -> ReconciliationResult:
        """Run 4-tier cascade discrepancy reconciliation and generate Excel report."""
        if self._is_cancelled(cancel_event):
            return ReconciliationResult(
                success=False,
                output_path=None,
                matched_count=0,
                discrepancy_count=0,
                unmapped_count=0,
                match_rate=0.0,
                error="Операция отменена",
            )

        self._publish_progress(0.05, "Запуск сверки расхождений")

        # 1. Handle in-memory records if provided
        if request.master_records is not None or request.rsch_records is not None:
            m_candidates = self._candidates_from_records(request.master_records or [], "master")
            r_candidates = self._candidates_from_records(request.rsch_records or [], "rsch")
            spec, matched_c, disc_c, unmapped_c = self._reconcile_single_sheet(
                request.curator_code or "Сверка",
                m_candidates,
                r_candidates,
                request.tolerance,
            )
            total_cand = len(m_candidates)
            rate = float(matched_c / total_cand) if total_cand > 0 else 0.0

            out_p = request.output_path or Path(f"Сверка_{request.curator_code or 'свод'}.xlsx")
            writer = (
                self.excel_writer
                if (self.excel_writer is not None and hasattr(self.excel_writer, "write_workbook"))
                else ExcelReportWriter()
            )
            res = writer.write_workbook(
                target_path=out_p,
                sheets=[spec],
                options=ExportOptions(atomic_replace=True, create_backup=True),
            )
            return ReconciliationResult(
                success=res.success,
                output_path=res.output_path or out_p,
                matched_count=matched_c,
                discrepancy_count=disc_c,
                unmapped_count=unmapped_c,
                match_rate=rate,
                error=res.warning if not res.success else None,
            )

        # 2. File-based reconciliation
        if not request.rsch_file or not Path(request.rsch_file).exists():
            return ReconciliationResult(
                success=False,
                output_path=None,
                matched_count=0,
                discrepancy_count=0,
                unmapped_count=0,
                match_rate=0.0,
                error=f"Не найден файл РСЧ: {request.rsch_file}",
            )

        master_map: Dict[str, Path] = {}
        if request.master_files:
            master_map = {k: Path(p) for k, p in request.master_files.items() if Path(p).exists()}
        elif request.master_file and Path(request.master_file).exists():
            master_map = {request.curator_code or "Общий": Path(request.master_file)}

        if not master_map:
            return ReconciliationResult(
                success=False,
                output_path=None,
                matched_count=0,
                discrepancy_count=0,
                unmapped_count=0,
                match_rate=0.0,
                error="Не найдены мастер-файлы для сверки",
            )

        out_path = request.output_path or Path(f"Сверка_{request.curator_code or 'свод'}.xlsx")
        if out_path.exists() and not is_file_writable(str(out_path)):
            return ReconciliationResult(
                success=False,
                output_path=None,
                matched_count=0,
                discrepancy_count=0,
                unmapped_count=0,
                match_rate=0.0,
                error=f"Файл '{out_path.name}' заблокирован в Excel. Закройте его и повторите.",
            )

        start_d = _parse_date_soft(request.start_date)
        end_d = _parse_date_soft(request.end_date)

        self._publish_progress(0.20, "Чтение выписки РСЧ")
        rsch_candidates = self._read_rsch_candidates_from_file(
            Path(request.rsch_file), start_d, end_d
        )

        specs: List[ReportSheetSpec] = []
        total_matched = 0
        total_discrepancies = 0
        total_unmapped = 0
        total_master_count = 0

        for cur_label, m_path in master_map.items():
            if self._is_cancelled(cancel_event):
                return ReconciliationResult(
                    success=False,
                    output_path=None,
                    matched_count=total_matched,
                    discrepancy_count=total_discrepancies,
                    unmapped_count=total_unmapped,
                    match_rate=0.0,
                    error="Операция отменена",
                )
            self._publish_progress(0.40, f"Чтение мастер-отчета: {cur_label}")
            m_candidates = self._read_master_candidates_from_file(m_path, cur_label)
            total_master_count += len(m_candidates)

            spec, matched_c, disc_c, unmapped_c = self._reconcile_single_sheet(
                cur_label,
                m_candidates,
                rsch_candidates,
                request.tolerance,
            )
            specs.append(spec)
            total_matched += matched_c
            total_discrepancies += disc_c
            total_unmapped += unmapped_c

        overall_rate = float(total_matched / total_master_count) if total_master_count > 0 else 0.0

        self._publish_progress(0.85, "Запись файла сверки Excel")
        writer = (
            self.excel_writer
            if (self.excel_writer is not None and hasattr(self.excel_writer, "write_workbook"))
            else ExcelReportWriter()
        )
        export_res = writer.write_workbook(
            target_path=out_path,
            sheets=specs,
            options=ExportOptions(atomic_replace=True, create_backup=True),
        )

        if not export_res.success:
            return ReconciliationResult(
                success=False,
                output_path=None,
                matched_count=total_matched,
                discrepancy_count=total_discrepancies,
                unmapped_count=total_unmapped,
                match_rate=overall_rate,
                error=export_res.warning or "Ошибка записи отчета сверки",
            )

        self._publish_progress(1.0, f"Сверка завершена ({total_matched} совпадений)")
        if self.event_queue is not None:
            self.event_queue.publish(
                OperationCompletedEvent(
                    success=True,
                    message=f"Сверка завершена: {total_matched} совпадений, {total_discrepancies} расхождений",
                    output_path=export_res.output_path or out_path,
                )
            )

        return ReconciliationResult(
            success=True,
            output_path=export_res.output_path or out_path,
            matched_count=total_matched,
            discrepancy_count=total_discrepancies,
            unmapped_count=total_unmapped,
            match_rate=overall_rate,
            error=None,
        )


__all__ = [
    "ReconciliationEngine",
    "ReconciliationRequest",
    "ReconciliationResult",
]
