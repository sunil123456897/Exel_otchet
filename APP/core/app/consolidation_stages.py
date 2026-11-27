from __future__ import annotations

import logging
import time as _time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.app.curator_paths import (
    filter_employees_for_curator,
    get_curator_config,
    get_enabled_curator_employee_keys,
    resolve_report_path,
)
from core.app.message_formatting import (
    build_empty_data_message,
    build_success_message,
    format_file_error_note,
    normalize_consolidation_dates,
)
from core.shared.path_scrub import scrub_path

logger = logging.getLogger(__name__)


def prepare_consolidation_context(
    config: Any,
    resolve_employees_fn: Callable[[bool], Dict[str, List[Dict[str, Any]]]],
    target_date_str: Optional[str],
    start_date_str: Optional[str],
    end_date_str: Optional[str],
    session_type: str,
    use_fresh_employees: bool,
    curator: Optional[str],
) -> tuple[
    Optional[Dict[str, Any]],
    Optional[Dict[str, List[Dict[str, Any]]]],
    Optional[str],
    Optional[str],
]:
    curator_config = get_curator_config(config, curator)
    (
        effective_target_date,
        effective_start_date,
        effective_end_date,
        date_error,
        range_note,
    ) = normalize_consolidation_dates(
        target_date_str,
        start_date_str,
        end_date_str,
    )
    if date_error:
        return None, None, date_error, None

    meta = {
        "session_type": session_type,
        "target_date": effective_target_date,
        "start_date": effective_start_date,
        "end_date": effective_end_date,
        "range_note": range_note,
        "curator_config": curator_config,
    }

    employees_map = resolve_employees_fn(use_fresh_employees)
    employees_map = filter_employees_for_curator(
        employees_map,
        curator_config,
        get_enabled_curator_employee_keys(config),
    )
    return meta, employees_map, None, range_note


def write_and_finalize_consolidation(
    writer: Any,
    persistence: Any,
    config_controller: Any,
    session_id: str,
    session_type: str,
    consolidated_data: List[Dict[str, Any]],
    curator: Optional[str],
    curator_config: Optional[Dict[str, Any]],
    file_errors: List[Dict[str, str]],
    effective_target_date: Optional[str],
    effective_start_date: Optional[str],
    effective_end_date: Optional[str],
    range_note: Optional[str],
    t0: float,
    on_progress: Callable[[float], None],
    on_complete: Callable[[bool, str, Optional[Path]], None],
    on_failure_code: Optional[Callable[[str], None]],
) -> None:
    errors = persistence.get_template_errors(session_id)
    file_error_note = format_file_error_note(file_errors)

    if not consolidated_data:
        persistence.update_session_status(session_id, "failed")
        if callable(on_failure_code):
            on_failure_code("empty_data")
        on_complete(
            False,
            build_empty_data_message(
                effective_target_date,
                effective_start_date,
                effective_end_date,
                range_note,
                file_error_note,
            ),
            None,
        )
        return

    master_path = resolve_report_path(config_controller, curator_config)
    write_kwargs: Dict[str, Any] = {}
    if errors:
        write_kwargs["template_errors"] = errors
    if curator_config:
        write_kwargs["curator"] = curator
        write_kwargs["curator_config"] = curator_config

    if not writer.write_report(consolidated_data, master_path, **write_kwargs):
        persistence.update_session_status(session_id, "failed")
        if callable(on_failure_code):
            on_failure_code("write_error")
        on_complete(False, "Ошибка записи основного отчёта", None)
        return

    logger.info("[MAIN] Основной отчёт собран: %s", scrub_path(str(master_path)))
    elapsed = _time.monotonic() - t0
    logger.info(f"[PERF] Consolidation ({session_type}): {elapsed:.1f}s")
    on_progress(95)

    has_actionable_warnings = any(
        error.get("error_type") not in {"soft_structure"} for error in errors
    )
    has_runtime_warnings = bool(range_note or file_error_note)
    persistence.update_session_status(
        session_id,
        "completed_with_warnings"
        if has_actionable_warnings or has_runtime_warnings
        else "completed",
    )

    on_complete(
        True,
        build_success_message(
            session_type,
            effective_start_date,
            effective_end_date,
            range_note,
            file_error_note,
        ),
        master_path,
    )
