"""Fast RSCH Ingestion Pipeline (Ticket 03)."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


from core.infra.db_connection import SQLiteConnectionManager
from core.infra.event_queue import WorkerEventQueue
from core.infra.staging_repo import StagingDataRepository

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


from core.services.rsch_engine import RschEngine, RschRequest


class RschIngestionPipeline:
    """Isolated, fast pipeline for reading, normalizing, and storing RSCH bank statements."""

    def __init__(
        self,
        db_manager: Optional[SQLiteConnectionManager] = None,
        event_queue: Optional[WorkerEventQueue] = None,
        staging_repo: Optional[StagingDataRepository] = None,
        engine: Optional[RschEngine] = None,
    ) -> None:
        self.db_manager = db_manager
        self.event_queue = event_queue
        self.staging_repo: Optional[StagingDataRepository]
        if staging_repo:
            self.staging_repo = staging_repo
        elif db_manager:
            self.staging_repo = StagingDataRepository(db_manager)
        else:
            self.staging_repo = None
        self.engine = engine or RschEngine(event_queue=event_queue)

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

        if config.start_date or config.end_date:
            mode = "period"
            start_str = config.start_date.strftime("%d.%m.%Y") if config.start_date else None
            end_str = config.end_date.strftime("%d.%m.%Y") if config.end_date else None
            target_str = start_str or end_str or "all"
        elif config.target_date:
            mode = "day"
            start_str = None
            end_str = None
            target_str = config.target_date.strftime("%d.%m.%Y")
        else:
            mode = "all"
            start_str = None
            end_str = None
            target_str = "all"

        req = RschRequest(
            target_date=target_str,
            period_mode=mode,
            start_date=start_str,
            end_date=end_str,
            source_paths=source_paths,
            export_excel=False,
        )
        res = self.engine.process_statements(req, cancel_event=config.cancel_event)
        all_rows: List[Dict[str, Any]] = [dict(r) for r in res.rows]

        if not res.success:
            return RschIngestionResult(
                success=False,
                total_files=total_files,
                processed_files=0,
                total_rows=len(all_rows),
                rows=all_rows,
                elapsed_seconds=time.time() - start_time,
                error_message=res.error or "Failed to ingest RSCH statements",
            )

        if self.staging_repo and all_rows:
            self._save_to_staging(all_rows)

        return RschIngestionResult(
            success=True,
            total_files=total_files,
            processed_files=total_files,
            total_rows=len(all_rows),
            rows=all_rows,
            elapsed_seconds=time.time() - start_time,
        )

    def _save_to_staging(self, rows: List[Dict[str, Any]]) -> None:
        if not self.staging_repo:
            return
        try:
            self.staging_repo.save_parsed_rsch_rows("rsch_ingestion", rows)
        except Exception as e:
            logger.error("Error saving RSCH rows to staging: %s", e, exc_info=True)
