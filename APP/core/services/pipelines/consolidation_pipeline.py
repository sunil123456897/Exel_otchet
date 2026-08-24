"""Consolidation Pipeline orchestrating curator data processing (Ticket 09)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional

from core.domain.interfaces import ILogicService, IPersistence
from core.infra.event_queue import PipelineProgressEvent, WorkerEventQueue

logger = logging.getLogger("ConsolidationPipeline")


@dataclass
class ConsolidationRequest:
    target_date: date
    curator_files: Dict[str, Any]
    session_id: str = "consolidation"
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConsolidationResult:
    success: bool
    total_processed_rows: int = 0
    consolidated_rows: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)


class ConsolidationPipeline:
    """Orchestrates ingestion, validation, and domain logic processing for consolidation."""

    def __init__(
        self,
        persistence: Optional[IPersistence] = None,
        logic_service: Optional[ILogicService] = None,
        event_queue: Optional[WorkerEventQueue] = None,
    ) -> None:
        self.persistence = persistence
        self.logic_service = logic_service
        self.event_queue = event_queue

    def run(self, request: ConsolidationRequest) -> ConsolidationResult:
        if self.event_queue:
            self.event_queue.publish(
                PipelineProgressEvent(
                    percentage=0.1,
                    message=f"Запуск консолидации на дату {request.target_date.strftime('%d.%m.%Y')}",
                )
            )

        # 1. Fetch data from persistence if session provided
        raw_data: List[Dict[str, Any]] = []
        if self.persistence and hasattr(self.persistence, "get_consolidated_data"):
            try:
                raw_data = self.persistence.get_consolidated_data(request.session_id)
            except Exception as e:
                logger.warning("Could not fetch consolidated data from persistence: %s", e)

        # 2. Process through domain logic service
        processed_data: List[Dict[str, Any]] = raw_data
        if self.logic_service:
            try:
                processed_data = self.logic_service.apply_financial_rules(raw_data)
            except Exception as e:
                logger.error("Error processing data in logic service: %s", e, exc_info=True)
                return ConsolidationResult(
                    success=False,
                    errors=[str(e)],
                )

        if self.event_queue:
            self.event_queue.publish(
                PipelineProgressEvent(
                    percentage=1.0,
                    message=f"Консолидация завершена: {len(processed_data)} строк",
                )
            )

        return ConsolidationResult(
            success=True,
            total_processed_rows=len(raw_data),
            consolidated_rows=processed_data,
            stats={"rows_count": len(processed_data)},
        )
