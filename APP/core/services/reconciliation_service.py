"""Reconciliation report service.

Extracted from AppController. ``run_reconciliation_report`` builds a
discrepancy report from already-generated master and RSЧ files — it does
not depend on the consolidation pipeline, so it is safe to isolate here.

``run_auto_reconciliation_day`` stays in AppController because it calls
``_run_auto_master_report`` → ``_run_consolidation_blocking``, which
couples it to the consolidation core.
"""

import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional, Sequence

from core.app.cancellation import cancel_message as _cancel_message
from core.app.cancellation import is_cancelled as _is_cancelled


from core.services.reconciliation_engine import (
    ReconciliationEngine,
    ReconciliationRequest,
)


class ReconciliationService:
    """Builds discrepancy reports comparing master reports against RSЧ."""

    def __init__(
        self,
        start_thread_fn: Callable[[Callable[[], None]], None],
        get_drive_letters_fn: Callable[[], tuple[str, ...]],
        alias_repo: Optional[Any] = None,
        engine: Optional[ReconciliationEngine] = None,
    ) -> None:
        self._start_thread = start_thread_fn
        self._get_drive_letters = get_drive_letters_fn
        self._alias_repo = alias_repo
        self._engine = engine or ReconciliationEngine(alias_resolver=alias_repo)

    def run_reconciliation_report(
        self,
        master_paths: Dict[str, Path],
        rsch_path: Path,
        output_path: Path,
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
        on_results: Optional[Callable[[Sequence[Mapping[str, Any]]], None]] = None,
    ) -> None:
        """Build a reconciliation report from already selected report and RSC files."""

        def task() -> None:
            try:
                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_path)
                    return
                target_date = (
                    selected_date.date() if hasattr(selected_date, "date") else selected_date
                )
                date_str = (
                    target_date.strftime("%d.%m.%Y")
                    if hasattr(target_date, "strftime")
                    else str(target_date)
                )
                req = ReconciliationRequest(
                    master_files={label: Path(path) for label, path in master_paths.items()},
                    rsch_file=Path(rsch_path),
                    output_path=Path(output_path),
                    start_date=date_str,
                    end_date=date_str,
                )
                res = self._engine.reconcile(req, cancel_event=cancel_event)
                if not res.success:
                    if _is_cancelled(cancel_event):
                        _cancel_message(on_complete, output_path)
                        return
                    raise ValueError(res.error or "Ошибка сверки отчетов")
                if on_results is not None:
                    on_results(res.items)
                msg = (
                    f"Отчет расхождений собран: "
                    f"{res.matched_count} совпадений, "
                    f"{res.discrepancy_count} расхождений."
                )
                on_complete(True, msg, res.output_path or Path(output_path))
            except Exception as e:
                logging.exception("Reconciliation report error: %s", e)
                on_complete(False, f"Ошибка сверки отчетов: {e}", None)

        self._start_thread(task)
