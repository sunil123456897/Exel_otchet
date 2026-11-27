"""Background worker operations for BackendBridge."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from core.infra.preflight_diagnostics import HealthStatus, PreFlightHealthChecker
from ui.state import AppState

logger = logging.getLogger("UIBridge.Operations")


def execute_network_refresh(
    bridge: Any,
    state: AppState,
    app_root: Path,
) -> None:
    try:
        drive_letters = bridge.cfg_ctl.config.get("network", {}).get("drive_letters", ["Q", "Z"])
        template_path = Path(
            bridge.cfg_ctl.config.get("paths", {}).get("master_file", "Master_Report.xlsx")
        )
        if not template_path.is_absolute():
            template_path = app_root.parent / template_path

        checker = PreFlightHealthChecker(
            db_manager=bridge.db,
            template_path=template_path,
            network_drives=drive_letters,
            timeout_seconds=2.5,
        )
        report = checker.run_diagnostics()
        state.preflight_report = report

        drive_status = {}
        for d, comp in report.network_drives.items():
            drive_status[d] = comp.status == HealthStatus.OK
        state.network_drive_status = drive_status

        emp_map = bridge.app_ctl._get_employees_map(allow_network_scan=False)
        state.employees_map = emp_map
        state.notify()
    except Exception as e:
        logger.error("Error refreshing employees/drives/diagnostics: %s", e)


def _finish(
    bridge: Any,
    state: AppState,
    success: bool,
    message: str,
    output_path: Optional[Path] = None,
) -> None:
    if hasattr(bridge, "finish_ui_operation"):
        bridge.finish_ui_operation(success, message, output_path)
    else:
        state.end_operation(success, message, output_path)


def execute_consolidation(
    bridge: Any,
    state: AppState,
    curator: Optional[str],
) -> None:
    def _on_progress(pct: float) -> None:
        state.update_progress(pct)

    def _on_current_file(filename: str, idx: int, total: int) -> None:
        state.update_progress(
            state.progress_value * 100,
            file_info=f"Файл {idx}/{total}: {filename}",
        )

    def _on_complete(success: bool, msg: str, output_path: Optional[Path]) -> None:
        _finish(bridge, state, success, msg, output_path)

    try:
        if state.period_mode:
            bridge.app_ctl.run_consolidation_month(
                start_date=state.start_date,
                end_date=state.end_date,
                on_progress=_on_progress,
                on_complete=_on_complete,
                curator=curator,
                cancel_event=state.cancel_event,
                on_current_file=_on_current_file,
            )
        else:
            bridge.app_ctl.run_consolidation(
                selected_date=state.target_date,
                on_progress=_on_progress,
                on_complete=_on_complete,
                curator=curator,
                cancel_event=state.cancel_event,
                on_current_file=_on_current_file,
            )
    except Exception as e:
        logger.exception("Consolidation worker error: %s", e)
        _finish(bridge, state, False, f"Ошибка консолидации: {e}")


def execute_rsch(
    bridge: Any,
    state: AppState,
    sources: List[Path],
    out_path: Path,
) -> None:
    def _on_progress(pct: float) -> None:
        state.update_progress(pct)

    def _on_complete(success: bool, msg: str, output_path: Optional[Path]) -> None:
        _finish(bridge, state, success, msg, output_path)

    try:
        bridge.app_ctl.run_rsch_report(
            source_paths=sources,
            output_path=out_path,
            selected_date=state.target_date,
            on_complete=_on_complete,
            cancel_event=state.cancel_event,
            on_progress=_on_progress,
        )
    except Exception as e:
        logger.exception("RSCH worker error: %s", e)
        _finish(bridge, state, False, f"Ошибка РСЧ: {e}")


def execute_reconciliation(
    bridge: Any,
    state: AppState,
    master_paths: Dict[str, Path],
    rsch_path: Path,
    output_path: Path,
) -> None:
    def _on_complete(success: bool, msg: str, out_p: Optional[Path]) -> None:
        _finish(bridge, state, success, msg, out_p)

    def _on_results(items: Sequence[Mapping[str, Any]]) -> None:
        state.reconciliation_results = [dict(x) for x in items]

    try:
        bridge.app_ctl.run_reconciliation_report(
            master_paths=master_paths,
            rsch_path=rsch_path,
            output_path=output_path,
            selected_date=state.target_date,
            on_complete=_on_complete,
            cancel_event=state.cancel_event,
            on_results=_on_results,
        )
    except Exception as e:
        logger.exception("Reconciliation worker error: %s", e)
        _finish(bridge, state, False, f"Ошибка сверки: {e}")


def execute_universal_reconciliation(
    bridge: Any,
    state: AppState,
    source_a: Any,
    source_b: Any,
    tolerance: str | float,
    out_path: Path,
) -> None:
    try:
        res = bridge.app_ctl.run_universal_reconciliation(
            source_a=source_a,
            source_b=source_b,
            tolerance=tolerance,
            output_path=out_path,
        )

        if res.success and res.summary:
            state.universal_last_result = res.summary
            msg = (
                f"Сверка завершена! Сопоставлено: {res.summary.total_matched} из "
                f"{res.summary.total_rows_a + res.summary.total_rows_b} ({res.summary.match_rate_percent}%)"
            )
            _finish(bridge, state, True, msg, out_path)
        else:
            _finish(bridge, state, False, f"Ошибка сверки: {res.error_message}")
    except Exception as err:
        logger.error("Universal reconciliation failed: %s", err, exc_info=True)
        _finish(bridge, state, False, f"Ошибка универсальной сверки: {err}")


def execute_vacuum(bridge: Any, state: AppState) -> None:
    if hasattr(bridge, "begin_ui_operation"):
        bridge.begin_ui_operation("Оптимизация базы данных")
    else:
        state.start_operation("Оптимизация базы данных")
    try:
        bridge.app_ctl.execute_vacuum()
        _finish(bridge, state, True, "База данных успешно оптимизирована")
    except Exception as e:
        _finish(bridge, state, False, f"Ошибка оптимизации: {e}")
