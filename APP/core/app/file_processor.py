import os
import logging
import time
import concurrent.futures
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Callable, Optional

from core.app.performance import DaemonThreadPoolExecutor, resolve_max_workers
from core.infra import is_file_writable
from core.infra.utils import (
    NETWORK_STAT_TIMEOUT_SECONDS,
    _run_io_with_timeout,
    path_exists_with_timeout,
)
from core.shared.path_scrub import safe_file_label, scrub_path


logger = logging.getLogger(__name__)

# Общий дедлайн на ожидание обработки файлов в run_engine: зависшая
# сетевая шара не должна держать консолидацию бесконечно. Файлы, не
# успевшие к дедлайну, помечаются ошибкой и пропускаются.
CONSOLIDATION_WORKER_DEADLINE_SECONDS = 300.0


from core.app.date_matcher import (
    date_matches_target as date_matches_target,
    resolve_row_date_for_filters as _resolve_row_date_for_filters,
)


def check_master_lock(config_controller: Any) -> bool:
    fallback = Path(config_controller.config_path).parent / "Master_Report.xlsx"
    paths_cfg = config_controller.config.setdefault("paths", {})
    master_cfg = paths_cfg.get("master_file")
    if master_cfg:
        master_path = config_controller.resolve_path(str(master_cfg))
    else:
        master_path = fallback
        paths_cfg["master_file"] = str(fallback)
        save_config = getattr(config_controller, "save_config", None)
        if callable(save_config):
            save_config()
    try:
        master_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        try:
            fallback.parent.mkdir(parents=True, exist_ok=True)
            master_path = fallback
            if Path(paths_cfg.get("master_file", "")) != fallback:
                paths_cfg["master_file"] = str(fallback)
                save_config = getattr(config_controller, "save_config", None)
                if callable(save_config):
                    save_config()
            logging.warning(
                "Master path unavailable (%s). Using fallback: %s",
                e,
                scrub_path(str(fallback)),
            )
        except OSError:
            return False
    writable: bool = is_file_writable(str(master_path))
    return writable


def process_file_task(
    persistence: Any,
    ingestion: Any,
    validator: Any,
    emp_name: str,
    meta: Any,
    session_id: Any,
    target_date_str: Optional[str],
    start_date_str: Optional[str] = None,
    end_date_str: Optional[str] = None,
    processed_file_ids: Optional[List[int]] = None,
    processed_file_ids_lock: Optional[Any] = None,
    cancel_event: Optional[threading.Event] = None,
    today: Optional[datetime] = None,
) -> int:
    if cancel_event is not None and cancel_event.is_set():
        return 0

    path_str = meta["path"] if isinstance(meta, dict) else meta
    if not path_exists_with_timeout(path_str):
        raise FileNotFoundError(f"Не найден файл отчета для сотрудника {emp_name}: {path_str}")

    logging.info("Processing file %s", safe_file_label(path_str))
    file_ids = persistence.save_file_metadata(session_id, [meta])
    file_id = file_ids[0]
    try:
        # Build cache key
        file_stat = _run_io_with_timeout(os.stat, path_str, timeout=NETWORK_STAT_TIMEOUT_SECONDS)
        file_mtime = file_stat.st_mtime
        file_size = file_stat.st_size
        date_key = target_date_str or "all"

        # Try row cache first
        cached_rows = persistence.get_row_cache(path_str, file_mtime, file_size, date_key)
        if cached_rows is not None:
            _t0 = time.monotonic()
            rows = cached_rows
            _elapsed = time.monotonic() - _t0
            logging.info(
                f"[PERF] Cache hit {safe_file_label(path_str)}: {_elapsed:.3f}s ({len(rows)} rows)"
            )
        else:
            _t0 = time.monotonic()
            rows = ingestion.read_file(
                Path(path_str),
                strict_io=True,
                target_date_str=target_date_str,
                start_date_str=start_date_str,
                end_date_str=end_date_str,
            )
            _elapsed = time.monotonic() - _t0
            logging.info(
                f"[PERF] Read {safe_file_label(path_str)}: {_elapsed:.1f}s ({len(rows)} rows)"
            )
            # Save to cache (async, non-blocking)
            persistence.save_row_cache(path_str, file_mtime, file_size, date_key, rows)
        valid_rows, template_errors, has_template_warnings = _filter_and_validate_file_rows(
            rows=rows,
            target_date_str=target_date_str,
            start_date_str=start_date_str,
            end_date_str=end_date_str,
            path_str=path_str,
            emp_name=emp_name,
            validator=validator,
            today=today,
        )

        if template_errors:
            persistence.save_template_errors_batch(session_id, template_errors)

        if valid_rows:
            persistence.save_staging_data(file_id, valid_rows)
        persistence.update_file_status(
            file_id,
            "processed_with_warnings" if has_template_warnings else "processed",
        )
        if processed_file_ids is not None:
            if processed_file_ids_lock is not None:
                with processed_file_ids_lock:
                    processed_file_ids.append(file_id)
            else:
                processed_file_ids.append(file_id)
        return len(valid_rows)
    except Exception as e:
        persistence.update_file_status(file_id, "error", str(e))
        raise


def _make_template_error(
    path_str: str, row: Dict[str, Any], error_type: str, details: Any
) -> Dict[str, Any]:
    return {
        "file_path": path_str,
        "sheet_name": row.get("_sheet_name"),
        "row_index": row.get("_row_index"),
        "error_type": error_type,
        "details": details,
        "raw_data": row,
    }


def _collect_template_warnings(
    valid_rows: List[Dict[str, Any]], path_str: str, template_errors: List[Dict[str, Any]]
) -> bool:
    has_template_warnings = False
    for row in valid_rows:
        warning_kind = row.get("_template_warning_kind")
        if not (row.get("is_template_warning") or warning_kind):
            continue
        if row.get("is_template_warning"):
            has_template_warnings = True
        template_errors.append(
            _make_template_error(
                path_str,
                row,
                warning_kind or "template_warning",
                row.get("_template_warning_reason", row.get("_source_info", "Template warning")),
            )
        )
    return has_template_warnings


def _filter_and_validate_file_rows(
    rows: List[Dict[str, Any]],
    target_date_str: Optional[str],
    start_date_str: Optional[str],
    end_date_str: Optional[str],
    path_str: str,
    emp_name: str,
    validator: Any,
    today: Optional[datetime],
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool]:
    valid_rows: List[Dict[str, Any]] = []
    template_errors: List[Dict[str, Any]] = []
    target_date = datetime.strptime(target_date_str, "%d.%m.%Y") if target_date_str else None
    start_date = datetime.strptime(start_date_str, "%d.%m.%Y") if start_date_str else None
    end_date = datetime.strptime(end_date_str, "%d.%m.%Y") if end_date_str else None
    eff_today = today or datetime.now()
    reason_labels = {
        "future_date": "future date skipped",
        "missing_year": "missing year in sheet date skipped",
        "invalid_date": "invalid date skipped",
    }

    for row in rows:
        row_date = row.get("date")
        if not row_date:
            template_errors.append(
                _make_template_error(path_str, row, "missing_date", "missing date skipped")
            )
            continue
        resolved_date, skip_reason = _resolve_row_date_for_filters(
            row_date, target_date, start_date, end_date, eff_today,
            fallback_year=row.get("_sheet_year_hint"),
        )
        if skip_reason in reason_labels:
            template_errors.append(
                _make_template_error(path_str, row, str(skip_reason), f"{reason_labels[skip_reason]}: {row_date}")
            )
            continue
        if skip_reason == "out_of_scope" or resolved_date is None:
            continue

        row["date"] = resolved_date.strftime("%d.%m.%Y")
        if validator.validate_row(row):
            row["employee_name"] = emp_name
            valid_rows.append(row)

    has_template_warnings = _collect_template_warnings(valid_rows, path_str, template_errors)
    return valid_rows, template_errors, has_template_warnings


def _extract_future_file_path(meta: Any) -> str:
    return str(meta.get("path") or "") if isinstance(meta, dict) else str(meta)


def _extract_future_file_label(meta: Any) -> str:
    return (meta.get("path") or meta.get("name") or "") if isinstance(meta, dict) else str(meta)


def _consume_single_future(
    future: Any,
    future_to_file: Dict[Any, Any],
    file_errors: List[Dict[str, str]],
) -> int:
    try:
        return int(future.result())
    except concurrent.futures.CancelledError:
        return 0
    except Exception as e:
        file_path = _extract_future_file_path(future_to_file.get(future))
        file_errors.append({"path": file_path, "error": str(e)})
        logging.error("Failed to process file %s: %s", safe_file_label(file_path), e)
        return 0


def _drain_file_futures(
    future_to_file: Dict[Any, Any],
    total_files: int,
    file_errors: List[Dict[str, str]],
    on_progress: Callable[[float], None],
    cancel_event: Optional[threading.Event],
    on_current_file: Optional[Callable[[str, int, int], None]],
) -> int:
    total_rows_processed = 0
    processed_files = 0
    done: set[Any] = set()

    try:
        pending = iter(
            concurrent.futures.as_completed(
                future_to_file,
                timeout=CONSOLIDATION_WORKER_DEADLINE_SECONDS,
            )
        )
        for future in pending:
            if cancel_event is not None and cancel_event.is_set():
                break
            done.add(future)
            total_rows_processed += _consume_single_future(future, future_to_file, file_errors)
            processed_files += 1
            on_progress((processed_files / total_files) * 50)
            if on_current_file is not None:
                label = _extract_future_file_label(future_to_file.get(future))
                try:
                    on_current_file(safe_file_label(label), processed_files, total_files)
                except Exception:
                    logging.debug("on_current_file callback failed", exc_info=True)
    except concurrent.futures.TimeoutError:
        logging.error(
            "Consolidation deadline (%ss) exceeded; %s file(s) left unprocessed",
            CONSOLIDATION_WORKER_DEADLINE_SECONDS,
            len(future_to_file) - len(done),
        )
        for future in set(future_to_file) - done:
            file_errors.append(
                {
                    "path": _extract_future_file_path(future_to_file.get(future)),
                    "error": "Не обработан: превышен таймаут ожидания сетевого файла",
                }
            )
            future.cancel()

    if cancel_event is not None and cancel_event.is_set():
        for future in set(future_to_file) - done:
            future.cancel()

    return total_rows_processed


def _submit_engine_futures(
    executor: DaemonThreadPoolExecutor,
    employees_map: Any,
    persistence: Any,
    ingestion: Any,
    validator: Any,
    session_id: Any,
    target_date_str: Optional[str],
    start_date_str: Optional[str],
    end_date_str: Optional[str],
    processed_file_ids: List[int],
    processed_file_ids_lock: threading.Lock,
    cancel_event: Optional[threading.Event],
    today: datetime,
) -> Dict[Any, Any]:
    future_to_file: Dict[Any, Any] = {}
    for emp_name, metas in employees_map.items():
        if cancel_event is not None and cancel_event.is_set():
            break
        for meta in metas:
            if cancel_event is not None and cancel_event.is_set():
                break
            future = executor.submit(
                process_file_task,
                persistence,
                ingestion,
                validator,
                emp_name,
                meta,
                session_id,
                target_date_str,
                start_date_str,
                end_date_str,
                processed_file_ids,
                processed_file_ids_lock,
                cancel_event,
                today,
            )
            future_to_file[future] = meta
    return future_to_file


def _flush_persistence_writes(persistence: Any, processed_file_ids: List[int]) -> None:
    try:
        persistence.wait_for_writes()
    except Exception as e:
        for file_id in processed_file_ids:
            try:
                persistence.update_file_status(file_id, "error", str(e))
            except Exception as update_err:
                logging.error(f"Failed to update file status for {file_id}: {update_err}")
        raise


def run_engine(
    persistence: Any,
    ingestion: Any,
    validator: Any,
    employees_map: Any,
    session_id: Any,
    target_date_str: Optional[str],
    on_progress: Callable[[float], None],
    start_date_str: Optional[str] = None,
    end_date_str: Optional[str] = None,
    on_file_error: Optional[Callable[[List[Dict[str, str]]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    on_current_file: Optional[Callable[[str, int, int], None]] = None,
) -> bool:
    total_files = sum(len(paths) for paths in employees_map.values())
    if total_files == 0:
        return False

    file_errors: List[Dict[str, str]] = []
    processed_file_ids: List[int] = []
    processed_file_ids_lock = threading.Lock()
    executor = DaemonThreadPoolExecutor(
        max_workers=resolve_max_workers(getattr(ingestion, "config", None))
    )
    try:
        future_to_file = _submit_engine_futures(
            executor,
            employees_map,
            persistence,
            ingestion,
            validator,
            session_id,
            target_date_str,
            start_date_str,
            end_date_str,
            processed_file_ids,
            processed_file_ids_lock,
            cancel_event,
            datetime.now(),
        )
        total_rows_processed = _drain_file_futures(
            future_to_file=future_to_file,
            total_files=total_files,
            file_errors=file_errors,
            on_progress=on_progress,
            cancel_event=cancel_event,
            on_current_file=on_current_file,
        )
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    _flush_persistence_writes(persistence, processed_file_ids)
    logging.info(f"Ingestion complete. Total valid rows processed: {total_rows_processed}")
    if file_errors and callable(on_file_error):
        try:
            on_file_error(file_errors)
        except Exception as callback_error:
            logging.error(f"Failed to report file errors: {callback_error}")
    return True


def get_master_path(config_controller: Any) -> Path:
    master_str = config_controller.config.get("paths", {}).get("master_file", "Master_Report.xlsx")
    resolved: Path = config_controller.resolve_path(master_str)
    return resolved
