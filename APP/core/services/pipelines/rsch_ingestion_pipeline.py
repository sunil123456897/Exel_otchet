"""Fast RSCH Ingestion Pipeline (Ticket 03)."""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from python_calamine import CalamineWorkbook

from core.domain.amount_soft import to_decimal_soft
from core.domain.utils_helpers import normalize_text
from core.infra.db_connection import SQLiteConnectionManager
from core.infra.event_queue import WorkerEventQueue, PipelineProgressEvent, LogMessageEvent

logger = logging.getLogger("RschIngestionPipeline")


@dataclass
class RschIngestionConfig:
    source_paths: Sequence[Path]
    target_date: Optional[date] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    cancel_event: Optional[threading.Event] = None


@dataclass
class RschIngestionResult:
    success: bool
    total_files: int = 0
    processed_files: int = 0
    total_rows: int = 0
    rows: List[Dict[str, Any]] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)
    elapsed_seconds: float = 0.0
    error_message: Optional[str] = None


class RschIngestionPipeline:
    """Isolated, fast pipeline for reading, normalizing, and storing RSCH bank statements."""

    def __init__(
        self,
        db_manager: Optional[SQLiteConnectionManager] = None,
        event_queue: Optional[WorkerEventQueue] = None,
    ) -> None:
        self.db_manager = db_manager
        self.event_queue = event_queue

    def execute(self, config: RschIngestionConfig) -> RschIngestionResult:
        start_time = time.time()
        source_paths = [Path(p) for p in config.source_paths if Path(p).exists()]
        total_files = len(source_paths)

        if total_files == 0:
            return RschIngestionResult(
                success=False,
                error_message="No valid source files found",
                elapsed_seconds=time.time() - start_time,
            )

        all_rows: List[Dict[str, Any]] = []
        issues: List[str] = []

        for idx, file_path in enumerate(source_paths):
            if config.cancel_event and config.cancel_event.is_set():
                if self.event_queue:
                    self.event_queue.publish(
                        LogMessageEvent(level="WARNING", message="Ingestion cancelled")
                    )
                return RschIngestionResult(
                    success=False,
                    total_files=total_files,
                    processed_files=idx,
                    total_rows=len(all_rows),
                    rows=all_rows,
                    issues=issues,
                    elapsed_seconds=time.time() - start_time,
                    error_message="Operation cancelled by user",
                )

            # Progress update
            percentage = (idx + 1) / total_files
            if self.event_queue:
                self.event_queue.publish(
                    PipelineProgressEvent(
                        percentage=percentage,
                        message=f"Чтение выписки {idx + 1}/{total_files}",
                        current_file=file_path.name,
                        step=idx + 1,
                        total_steps=total_files,
                    )
                )

            try:
                wb = CalamineWorkbook.from_path(str(file_path))
                sheet_names = wb.sheet_names
                for s_name in sheet_names:
                    sheet_data = wb.get_sheet_by_name(s_name).to_python()
                    if not sheet_data or len(sheet_data) < 2:
                        continue

                    # Scan for header row
                    header_row_idx = self._find_header_row(sheet_data)
                    if header_row_idx is None:
                        continue

                    headers = [normalize_text(h) for h in sheet_data[header_row_idx]]
                    col_map = self._map_columns(headers)

                    for r_idx in range(header_row_idx + 1, len(sheet_data)):
                        raw_row = sheet_data[r_idx]
                        if not raw_row or not any(raw_row):
                            continue

                        parsed = self._parse_row(raw_row, col_map, file_path.name, s_name)
                        if parsed:
                            # Filter by target date if specified
                            if config.target_date and parsed.get("date_obj"):
                                if parsed["date_obj"] != config.target_date:
                                    continue
                            all_rows.append(parsed)
            except Exception as e:
                logger.error("Error reading RSCH file %s: %s", file_path, e, exc_info=True)
                issues.append(f"{file_path.name}: {e}")

        # Store to SQLite staging if database is configured
        if self.db_manager and all_rows:
            self._save_to_staging(all_rows)

        elapsed = time.time() - start_time
        return RschIngestionResult(
            success=True,
            total_files=total_files,
            processed_files=total_files,
            total_rows=len(all_rows),
            rows=all_rows,
            issues=issues,
            elapsed_seconds=elapsed,
        )

    def _find_header_row(self, sheet_data: List[List[Any]]) -> Optional[int]:
        max_scan = min(len(sheet_data), 30)
        for r in range(max_scan):
            row_texts = [normalize_text(cell) for cell in sheet_data[r]]
            has_date = any(t == "дата" for t in row_texts)
            has_income = any("приход" in t for t in row_texts)
            has_expense = any("расход" in t for t in row_texts)
            if has_date and (has_income or has_expense):
                return r
        return None

    def _map_columns(self, headers: List[str]) -> Dict[str, int]:
        mapping: Dict[str, int] = {}
        for idx, h in enumerate(headers):
            if not h:
                continue
            if h == "дата" or "число" in h:
                mapping.setdefault("date", idx)
            elif "контрагент" in h:
                mapping.setdefault("contractor", idx)
            elif "клиент" in h or "плательщик" in h or "получатель" in h:
                mapping.setdefault("customer", idx)
            elif "приход" in h:
                mapping.setdefault("income", idx)
            elif "расход" in h:
                mapping.setdefault("expense", idx)
            elif "комисс" in h:
                mapping.setdefault("commission", idx)
            elif "итого" in h:
                mapping.setdefault("total", idx)
            elif "транзит" in h:
                mapping.setdefault("transit", idx)
            elif "куратор" in h:
                mapping.setdefault("curator", idx)
            elif "коммент" in h or "назначен" in h:
                mapping.setdefault("comment", idx)
        return mapping

    def _parse_row(
        self, row: List[Any], col_map: Dict[str, int], file_name: str, sheet_name: str
    ) -> Optional[Dict[str, Any]]:
        def get_val(key: str) -> Any:
            idx = col_map.get(key)
            if idx is not None and idx < len(row):
                return row[idx]
            return None

        date_val = get_val("date")
        if date_val is None:
            return None

        date_str = str(date_val).strip()
        date_obj = None
        import datetime

        if isinstance(date_val, (datetime.date, datetime.datetime)):
            date_obj = date_val if isinstance(date_val, datetime.date) else date_val.date()
            date_str = date_obj.strftime("%d.%m.%Y")
        elif isinstance(date_val, str):
            try:
                dt = datetime.datetime.strptime(date_val.strip(), "%d.%m.%Y")
                date_obj = dt.date()
            except ValueError:
                pass

        def parse_amt(col_name: str) -> Decimal:
            val = get_val(col_name)
            return to_decimal_soft(
                val,
                error_label=f"RSCH {col_name}",
                source=file_name,
                kind="rsch_ingestion",
                reason=f"unparseable_{col_name}",
                sheet=sheet_name,
                field=col_name,
            )

        income = parse_amt("income")
        expense = parse_amt("expense")
        commission = parse_amt("commission")
        total = parse_amt("total")
        transit = parse_amt("transit")

        customer_raw = str(get_val("customer") or "").strip()
        contractor_raw = str(get_val("contractor") or "").strip()
        curator_raw = str(get_val("curator") or "").strip()
        comment_raw = str(get_val("comment") or "").strip()

        return {
            "file_name": file_name,
            "sheet_name": sheet_name,
            "date": date_str,
            "date_obj": date_obj,
            "customer": customer_raw,
            "customer_norm": normalize_text(customer_raw),
            "contractor": contractor_raw,
            "contractor_norm": normalize_text(contractor_raw),
            "curator": curator_raw,
            "income": income,
            "expense": expense,
            "commission": commission,
            "total": total,
            "transit": transit,
            "comment": comment_raw,
        }

    def _save_to_staging(self, rows: List[Dict[str, Any]]) -> None:
        if not self.db_manager:
            return
        try:
            conn = self.db_manager.get_connection()
            try:
                with conn:
                    # Ensure session
                    conn.execute(
                        "INSERT OR IGNORE INTO sessions (session_id, status) VALUES ('rsch_ingestion', 'in_progress')"
                    )
                    # File ID map
                    file_id_map: Dict[str, int] = {}
                    for r in rows:
                        fn = r.get("file_name", "unknown")
                        if fn not in file_id_map:
                            cur = conn.execute(
                                "INSERT INTO source_files (session_id, file_path, status) VALUES ('rsch_ingestion', ?, 'processed')",
                                (fn,),
                            )
                            file_id_map[fn] = cur.lastrowid or 0

                        f_id = file_id_map[fn]
                        raw_json = json.dumps(
                            {
                                k: str(v) if isinstance(v, Decimal) else v
                                for k, v in r.items()
                                if k != "date_obj"
                            },
                            ensure_ascii=False,
                        )
                        conn.execute(
                            """
                            INSERT INTO staging_data (
                                file_id, row_index, raw_content_json,
                                date_val, amount, employee_name,
                                source_type, status
                            ) VALUES (
                                ?, ?, ?,
                                ?, ?, ?,
                                'RSCH', 'raw'
                            )
                            """,
                            (
                                f_id,
                                0,
                                raw_json,
                                r.get("date"),
                                str(r.get("income") or r.get("total") or "0.00"),
                                r.get("curator"),
                            ),
                        )
            finally:
                conn.close()
        except Exception as e:
            logger.error("Error saving RSCH rows to staging: %s", e, exc_info=True)
