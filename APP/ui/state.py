"""Reactive Application State for Master-Report Modern UI."""

from __future__ import annotations

import datetime as _dt
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


class AppState:
    """Central observable state manager for Master-Report Modern UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

        # Navigation
        self.active_nav_index: int = 0
        self.dark_mode: bool = True

        # Consolidation Filters
        self.period_mode: bool = False  # False = single day, True = period
        self.target_date: _dt.date = _dt.date.today()
        self.start_date: _dt.date = _dt.date.today().replace(day=1)
        self.end_date: _dt.date = _dt.date.today()
        self.selected_curator: str = "all"  # "all", "boris", "ivan"
        self.employee_filter_query: str = ""
        self.filter_missing_files_only: bool = False

        # Operation Tracking
        self.is_busy: bool = False
        self.current_operation_name: str = ""
        self.progress_value: float = 0.0  # 0.0 to 1.0 (or None for indeterminate)
        self.status_message: str = "Готов к работе"
        self.current_file_info: str = ""
        self.last_output_path: Optional[Path] = None
        self.operation_start_time: Optional[float] = None
        self.cancel_event: threading.Event = threading.Event()

        # Cached Data
        self.employees_map: Dict[str, List[Dict[str, Any]]] = {}
        self.selected_employee_keys: set[str] = set()
        self.network_drive_status: Dict[str, bool] = {"Q": False, "Z": False}
        self.preflight_report: Optional[Any] = None
        self.recent_logs: List[str] = []
        self.recent_outputs: List[Dict[str, Any]] = []

        # RSCH & Reconciliation
        self.rsch_sources: List[Path] = []
        self.reconciliation_master_path: Optional[Path] = None
        self.reconciliation_rsch_path: Optional[Path] = None
        self.reconciliation_results: List[Dict[str, Any]] = []
        self.pending_alias_master: str = ""
        self.pending_alias_rsch: str = ""

        # Universal Mapper & Reconciler
        self.universal_file_a: Optional[Path] = None
        self.universal_file_b: Optional[Path] = None
        self.universal_sheet_a: Optional[str] = None
        self.universal_sheet_b: Optional[str] = None
        self.universal_sheets_a: List[str] = ["Лист 1"]
        self.universal_sheets_b: List[str] = ["Лист 1"]
        self.universal_cols_a: List[str] = []
        self.universal_cols_b: List[str] = []
        self.universal_map_name_a: Optional[str] = None
        self.universal_map_name_b: Optional[str] = None
        self.universal_map_amount_a: Optional[str] = None
        self.universal_map_amount_b: Optional[str] = None
        self.universal_map_id_a: Optional[str] = None
        self.universal_map_id_b: Optional[str] = None
        self.universal_map_date_a: Optional[str] = None
        self.universal_map_date_b: Optional[str] = None
        self.universal_tolerance: str = "0.00"
        self.universal_last_result: Optional[Any] = None

        # Persisted View Filters
        self.employees_search_query: str = ""
        self.employees_only_missing: bool = False
        self.recon_status_filter: str = "all"
        self.recon_search_query: str = ""
        self.recon_page: int = 1
        self.diag_log_filter: str = "all"
        self.diag_log_query: str = ""
        self.universal_only_diffs: bool = False

        # Callbacks for UI updates
        self._listeners: List[Callable[[], None]] = []
        self._log_listeners: List[Callable[[], None]] = []
        self._toast_handlers: List[Callable[[str, str], None]] = []

    @property
    def elapsed_seconds(self) -> float:
        """Return elapsed seconds for active operation or 0.0 when idle."""
        if not self.is_busy or self.operation_start_time is None:
            return 0.0
        return max(0.0, time.monotonic() - self.operation_start_time)

    def add_listener(self, listener: Callable[[], None]) -> None:
        """Register a callback that fires whenever state changes."""
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def notify(self) -> None:
        """Notify all UI components to re-render."""
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener()
            except Exception as e:
                logging.debug("Error in state listener: %s", e)

    def add_log_listener(self, listener: Callable[[], None]) -> None:
        """Register a lightweight callback fired only when logs change."""
        with self._lock:
            if listener not in self._log_listeners:
                self._log_listeners.append(listener)

    def remove_log_listener(self, listener: Callable[[], None]) -> None:
        with self._lock:
            if listener in self._log_listeners:
                self._log_listeners.remove(listener)

    def set_log_listener(self, listener: Optional[Callable[[], None]]) -> None:
        """Replace active log viewer listener cleanly without leaking old closures."""
        with self._lock:
            self._log_listeners = [listener] if listener is not None else []

    def register_toast_handler(self, handler: Callable[[str, str], None]) -> None:
        with self._lock:
            self._toast_handlers.append(handler)

    def show_toast(self, message: str, level: str = "info") -> None:
        """Emit a user-visible toast/snackbar notification."""
        with self._lock:
            handlers = list(self._toast_handlers)
        for handler in handlers:
            try:
                handler(message, level)
            except Exception:
                logging.debug("Toast handler failed", exc_info=True)

    # ── Quick Date Helpers ─────────────────────────────────────

    def set_today(self) -> None:
        """Set target date to today."""
        self.period_mode = False
        self.target_date = _dt.date.today()
        self.notify()

    def set_yesterday(self) -> None:
        """Set target date to yesterday."""
        self.period_mode = False
        self.target_date = _dt.date.today() - _dt.timedelta(days=1)
        self.notify()

    def set_last_friday(self) -> None:
        """Set target date to the most recent Friday (useful on Monday mornings)."""
        today = _dt.date.today()
        offset = (today.weekday() - 4) % 7
        if offset == 0:
            offset = 7
        self.period_mode = False
        self.target_date = today - _dt.timedelta(days=offset)
        self.notify()

    def set_current_month(self) -> None:
        """Set period to current full month."""
        today = _dt.date.today()
        self.period_mode = True
        self.start_date = today.replace(day=1)
        self.end_date = today
        self.notify()

    def set_previous_month(self) -> None:
        """Set period to previous full month."""
        today = _dt.date.today()
        first_of_this_month = today.replace(day=1)
        last_of_prev_month = first_of_this_month - _dt.timedelta(days=1)
        first_of_prev_month = last_of_prev_month.replace(day=1)
        self.period_mode = True
        self.start_date = first_of_prev_month
        self.end_date = last_of_prev_month
        self.notify()

    def step_target_date(self, days: int) -> None:
        """Shift target date by specified number of days (+1 for next, -1 for prev)."""
        self.target_date = self.target_date + _dt.timedelta(days=days)
        self.notify()

    # ── Operation Lifecycle ────────────────────────────────────

    def start_operation(self, operation_name: str) -> None:
        """Mark app as busy and reset progress."""
        with self._lock:
            self.is_busy = True
            self.current_operation_name = operation_name
            self.progress_value = 0.0
            self.status_message = f"Выполняется: {operation_name}..."
            self.current_file_info = ""
            self.operation_start_time = time.monotonic()
            self.cancel_event.clear()
        self.notify()

    def update_progress(self, percent: float, file_info: str = "") -> None:
        """Update progress bar (percent 0-100)."""
        with self._lock:
            self.progress_value = max(0.0, min(1.0, percent / 100.0))
            if file_info:
                self.current_file_info = file_info
        self.notify()

    def update_status(self, message: str) -> None:
        with self._lock:
            self.status_message = message
        self.notify()

    def end_operation(
        self,
        success: bool,
        message: str,
        output_path: Optional[Path] = None,
    ) -> None:
        """Finish active operation and record history."""
        with self._lock:
            self.is_busy = False
            self.current_operation_name = ""
            self.progress_value = 1.0 if success else 0.0
            self.status_message = message
            self.current_file_info = ""
            self.operation_start_time = None
            if output_path:
                self.last_output_path = output_path
                # Add to recent outputs history
                try:
                    file_size_kb = (
                        round(output_path.stat().st_size / 1024, 1) if output_path.exists() else 0
                    )
                except Exception:
                    file_size_kb = 0
                self.recent_outputs.insert(
                    0,
                    {
                        "path": output_path,
                        "filename": output_path.name,
                        "time": _dt.datetime.now().strftime("%H:%M:%S"),
                        "size_kb": file_size_kb,
                        "success": success,
                    },
                )
                if len(self.recent_outputs) > 20:
                    self.recent_outputs = self.recent_outputs[:20]

        self.show_toast(message, "success" if success else "error")
        self.notify()

    def request_cancel(self) -> None:
        """Signal cooperative cancellation to running workers."""
        with self._lock:
            if self.is_busy:
                self.cancel_event.set()
                self.status_message = "Отмена операции..."
        self.notify()

    def append_log(self, text: str) -> None:
        with self._lock:
            self.recent_logs.append(text)
            if len(self.recent_logs) > 500:
                self.recent_logs = self.recent_logs[-500:]
            log_listeners = list(self._log_listeners)
        for listener in log_listeners:
            try:
                listener()
            except Exception as e:
                logging.debug("Error in log listener: %s", e)
