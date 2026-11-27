"""Backward-compatible adapter for ConsolidationService (Ticket 04).

Delegates all multi-curator consolidation orchestration to deep ConsolidationEngine.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.domain.interfaces import IDataSource, IExporter, ILogicService, IPersistence, IValidator
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationRequest,
)

logger = logging.getLogger(__name__)


class ConsolidationRunError(RuntimeError):
    def __init__(self, message: str, code: str = "failed") -> None:
        super().__init__(message)
        self.code = code


class ConsolidationService:
    """Backward-compatible service adapter delegating to ConsolidationEngine."""

    def __init__(
        self,
        config_controller: Any = None,
        ingestion: Optional[IDataSource] = None,
        persistence: Optional[IPersistence] = None,
        validator: Optional[IValidator] = None,
        logic_service: Optional[ILogicService] = None,
        writer: Optional[IExporter] = None,
        resolve_employees_fn: Optional[Callable[[bool], Dict[str, List[Dict[str, Any]]]]] = None,
        build_no_files_msg_fn: Optional[Callable[[], str]] = None,
        start_thread_fn: Optional[Callable[[Callable[..., Any]], None]] = None,
        engine: Optional[ConsolidationEngine] = None,
    ) -> None:
        self.config_controller = config_controller
        self.ingestion = ingestion
        self.persistence = persistence
        self.validator = validator
        self.logic_service = logic_service
        self.writer = writer
        self._resolve_employees_for_run = resolve_employees_fn
        self._build_no_files_message = build_no_files_msg_fn or (lambda: "Нет файлов")
        self._start_thread = start_thread_fn or (
            lambda fn: threading.Thread(target=fn, daemon=True).start()
        )
        self.engine = engine or ConsolidationEngine(
            persistence=persistence,
            discovery=None,
            logic_service=logic_service,
            excel_writer=writer,
            config_controller=config_controller,
            ingestion=ingestion,
            validator=validator,
        )

    def execute_consolidation(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        target_date_str: Optional[str],
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
        session_type: str = "daily",
        use_fresh_employees: bool = False,
        curator: Optional[str] = None,
        on_failure_code: Optional[Callable[[str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        period_mode = "day"
        if session_type in ("monthly", "month") or (start_date_str and end_date_str):
            period_mode = "month"
        elif session_type in ("all_dates", "all"):
            period_mode = "all_dates"

        target = target_date_str or start_date_str or "all"
        req = ConsolidationRequest(
            target_date=target,
            curator=curator,
            period_mode=period_mode,
            start_date=start_date_str,
            end_date=end_date_str,
        )

        on_progress(10.0)
        res = self.engine.consolidate(
            req,
            cancel_event=cancel_event,
            on_progress=on_progress,
            on_current_file=on_current_file,
        )
        on_progress(100.0)

        if res.success:
            on_complete(
                True,
                f"Консолидация успешно завершена ({res.total_rows} строк)",
                res.output_path,
            )
        else:
            if callable(on_failure_code):
                code = "no_files" if "не найдены" in (res.error or "") else "failed"
                on_failure_code(code)
            on_complete(False, res.error or "Ошибка консолидации", res.output_path)

    def run_consolidation_core(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        target_date_str: Optional[str] = None,
        start_date_str: Optional[str] = None,
        end_date_str: Optional[str] = None,
        session_type: str = "daily",
        use_fresh_employees: bool = False,
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        def task() -> None:
            self.execute_consolidation(
                on_progress=on_progress,
                on_complete=on_complete,
                target_date_str=target_date_str,
                start_date_str=start_date_str,
                end_date_str=end_date_str,
                session_type=session_type,
                use_fresh_employees=use_fresh_employees,
                curator=curator,
                cancel_event=cancel_event,
                on_current_file=on_current_file,
            )

        self._start_thread(task)

    def run_consolidation(
        self,
        selected_date: Any,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        target_str = (
            selected_date.strftime("%d.%m.%Y")
            if hasattr(selected_date, "strftime")
            else str(selected_date)
        )
        self.run_consolidation_core(
            on_progress,
            on_complete,
            target_date_str=target_str,
            session_type="daily",
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def run_consolidation_all_dates(
        self,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        self.run_consolidation_core(
            on_progress,
            on_complete,
            session_type="all_dates",
            use_fresh_employees=True,
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def run_consolidation_month(
        self,
        start_date: Any,
        end_date: Any,
        on_progress: Callable[[float], None],
        on_complete: Callable[[bool, str, Optional[Path]], None],
        curator: Optional[str] = None,
        cancel_event: Optional[threading.Event] = None,
        on_current_file: Optional[Callable[[str, int, int], None]] = None,
    ) -> None:
        start_str = (
            start_date.strftime("%d.%m.%Y") if hasattr(start_date, "strftime") else str(start_date)
        )
        end_str = end_date.strftime("%d.%m.%Y") if hasattr(end_date, "strftime") else str(end_date)
        self.run_consolidation_core(
            on_progress,
            on_complete,
            start_date_str=start_str,
            end_date_str=end_str,
            session_type="monthly",
            curator=curator,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )

    def run_consolidation_blocking(
        self,
        *,
        target_date_str: Optional[str],
        start_date_str: Optional[str],
        end_date_str: Optional[str],
        session_type: str,
        curator: Optional[str],
    ) -> Path:
        period_mode = "day"
        if session_type in ("monthly", "month") or (start_date_str and end_date_str):
            period_mode = "month"
        elif session_type in ("all_dates", "all"):
            period_mode = "all_dates"

        target = target_date_str or start_date_str or "all"
        req = ConsolidationRequest(
            target_date=target,
            curator=curator,
            period_mode=period_mode,
            start_date=start_date_str,
            end_date=end_date_str,
        )
        res = self.engine.consolidate(req)
        if not res.success or res.output_path is None:
            raise ConsolidationRunError(
                res.error or "Не удалось собрать отчет",
                "failed",
            )
        return res.output_path


__all__ = [
    "ConsolidationRunError",
    "ConsolidationService",
]
