"""Consolidation Pipeline orchestrating curator data processing.

Deprecated: Cleanly routes to deep ConsolidationEngine (Ticket 04).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional

from core.domain.interfaces import ILogicService, IPersistence
from core.infra.event_queue import WorkerEventQueue
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationRequest as EngineConsolidationRequest,
)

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
    """Orchestrates consolidation by delegating to deep ConsolidationEngine."""

    def __init__(
        self,
        persistence: Optional[IPersistence] = None,
        logic_service: Optional[ILogicService] = None,
        event_queue: Optional[WorkerEventQueue] = None,
        engine: Optional[ConsolidationEngine] = None,
    ) -> None:
        self.persistence = persistence
        self.logic_service = logic_service
        self.event_queue = event_queue
        self.engine = engine or ConsolidationEngine(
            persistence=persistence,
            logic_service=logic_service,
            event_queue=event_queue,
        )

    def run(self, request: ConsolidationRequest) -> ConsolidationResult:
        """Route pipeline execution directly to deep ConsolidationEngine."""
        target_str = (
            request.target_date.strftime("%d.%m.%Y")
            if hasattr(request.target_date, "strftime")
            else str(request.target_date)
        )
        engine_req = EngineConsolidationRequest(
            target_date=target_str,
            employee_map=request.curator_files,
        )
        res = self.engine.consolidate(engine_req)

        consolidated: List[Dict[str, Any]] = []
        if self.persistence and hasattr(self.persistence, "get_consolidated_data"):
            try:
                consolidated = self.persistence.get_consolidated_data(request.session_id)
            except Exception:
                consolidated = []

        return ConsolidationResult(
            success=res.success,
            total_processed_rows=res.total_rows,
            consolidated_rows=consolidated,
            errors=[res.error] if res.error else [],
            stats={
                "unmapped_rows": res.unmapped_rows,
                "execution_time_seconds": res.execution_time_seconds,
            },
        )


__all__ = [
    "ConsolidationPipeline",
    "ConsolidationRequest",
    "ConsolidationResult",
]
