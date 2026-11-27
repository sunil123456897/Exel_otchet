"""RSЧ (bank account control) report service.

Extracted from AppController to reduce its size. All four run_rsch_*
variants live here; AppController delegates, keeping its public API
unchanged so the GUI layer needs no changes.
"""

import logging
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence

# Прогресс-колбэчи для статус-бара (как в Consolidation). Optional, чтобы
# не ломать существующих вызовов; GUI пробрасывает set_progress/set_current_file.
ProgressCb = Optional[Callable[[float], None]]
CurrentFileCb = Optional[Callable[[str, int, int], None]]

from core.app.cancellation import cancel_message as _cancel_message
from core.app.cancellation import is_cancelled as _is_cancelled
from core.app.message_formatting import build_issue_preview
from core.app.partial import mark_partial as _mark_partial
from core.infra.rsch import build_rsch_report
from core.infra.utils import path_exists_with_timeout


from core.services.rsch_engine import RschEngine, RschRequest


class RschService:
    """Builds RSЧ control workbooks from source Excel files.

    Each method starts a background thread (via the injected
    ``start_thread_fn``) so the GUI stays responsive. Cancellation is
    cooperative: pass a ``threading.Event`` and the worker checks it
    at every checkpoint.
    """

    def __init__(
        self,
        start_thread_fn: Callable[[Callable[[], None]], None],
        get_drive_letters_fn: Callable[[], tuple[str, ...]],
        engine: Optional[RschEngine] = None,
    ) -> None:
        self._start_thread = start_thread_fn
        self._get_drive_letters = get_drive_letters_fn
        self._engine = engine or RschEngine()

    def run_rsch_report(
        self,
        source_paths: Path | Sequence[Path],
        output_path: Path,
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[ProgressCb] = None,
        on_current_file: Optional[CurrentFileCb] = None,
    ) -> None:
        """Build an RSC control report from selected workbooks."""

        def task() -> None:
            try:
                target_date = selected_date
                if hasattr(selected_date, "date"):
                    target_date = selected_date.date()

                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_path)
                    return

                if isinstance(source_paths, (str, Path)):
                    normalized_sources = [Path(source_paths)]
                else:
                    normalized_sources = [Path(p) for p in source_paths]

                target_str = (
                    target_date.strftime("%d.%m.%Y")
                    if hasattr(target_date, "strftime")
                    else str(target_date)
                )
                req = RschRequest(
                    target_date=target_str,
                    period_mode="day",
                    output_path=output_path,
                    source_paths=normalized_sources,
                )
                res = self._engine.process_statements(
                    req,
                    cancel_event=cancel_event,
                    on_progress=on_progress,
                    on_current_file=on_current_file,
                )
                if not res.success:
                    if _is_cancelled(cancel_event):
                        _cancel_message(on_complete, output_path)
                        return
                    raise ValueError(res.error or "РСЧ: нет строк за выбранную дату")

                msg = (
                    f"РСЧ отчет собран: {res.total_rows} строк из {len(normalized_sources)} файлов"
                )
                on_complete(True, msg, res.output_path or output_path)
            except Exception as e:
                logging.exception("RSC build error: %s", e)
                on_complete(False, f"Ошибка сборки РСЧ: {e}", None)

        self._start_thread(task)

    @staticmethod
    def _coerce_date(value: Any) -> Any:
        return value.date() if hasattr(value, "date") else value

    @staticmethod
    def _normalize_sources(source_paths: Path | Sequence[Path]) -> List[Path]:
        if isinstance(source_paths, (str, Path)):
            return [Path(source_paths)]
        return [Path(p) for p in source_paths]

    @staticmethod
    def _format_batch_summary(prefix: str, file_count: int, total_rows: int, issues: List[str]) -> str:
        msg = f"{prefix}: {file_count} файлов, {total_rows} строк"
        if issues:
            msg += f". Есть проблемы с листами: {build_issue_preview(issues)}"
        return msg

    def _run_period_batch_loop(
        self,
        normalized_sources: Sequence[Path],
        output_dir_path: Path,
        start: Any,
        end: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event],
    ) -> Optional[tuple[int, int]]:
        current = start
        total_rows = 0
        files_written = 0
        written_outputs: List[Path] = []
        while current <= end:
            if _is_cancelled(cancel_event):
                _cancel_message(on_complete, *written_outputs)
                return None
            output_path = output_dir_path / f"РСЧ_отчет_{current.strftime('%d.%m.%Y')}.xlsx"
            res = self._engine.process_statements(
                RschRequest(
                    target_date=current.strftime("%d.%m.%Y"),
                    period_mode="day",
                    output_path=output_path,
                    source_paths=normalized_sources,
                ),
                cancel_event=cancel_event,
            )
            if res.success and res.total_rows:
                total_rows += res.total_rows
                files_written += 1
                written_outputs.append(output_path)
            current += timedelta(days=1)
        return files_written, total_rows

    def run_rsch_report_period(
        self,
        source_paths: Path | Sequence[Path],
        output_path: Path,
        start_date: Any,
        end_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
        on_progress: Optional[ProgressCb] = None,
        on_current_file: Optional[CurrentFileCb] = None,
    ) -> None:
        """Build one RSC control workbook with one sheet per row date in range."""

        def task() -> None:
            try:
                start = self._coerce_date(start_date)
                end = self._coerce_date(end_date)
                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_path)
                    return

                normalized_sources = self._normalize_sources(source_paths)
                start_str = start.strftime("%d.%m.%Y") if hasattr(start, "strftime") else str(start)
                end_str = end.strftime("%d.%m.%Y") if hasattr(end, "strftime") else str(end)
                req = RschRequest(
                    target_date=start_str,
                    period_mode="period",
                    start_date=start_str,
                    end_date=end_str,
                    output_path=output_path,
                    source_paths=normalized_sources,
                )
                res = self._engine.process_statements(
                    req, cancel_event=cancel_event, on_progress=on_progress, on_current_file=on_current_file
                )
                if not res.success:
                    if _is_cancelled(cancel_event):
                        _cancel_message(on_complete, output_path)
                        return
                    raise ValueError(res.error or "РСЧ: нет строк за выбранный период")

                msg = f"РСЧ отчет за период собран: {res.total_rows} строк из {len(normalized_sources)} файлов"
                on_complete(True, msg, res.output_path or output_path)
            except Exception as e:
                logging.exception("RSC period build error: %s", e)
                on_complete(False, f"Ошибка сборки РСЧ за период: {e}", None)

        self._start_thread(task)

    def run_rsch_report_period_batch(
        self,
        source_paths: Path | Sequence[Path],
        output_dir: Path,
        start_date: Any,
        end_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC workbooks for each date in the selected range."""

        def task() -> None:
            try:
                start = self._coerce_date(start_date)
                end = self._coerce_date(end_date)
                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_dir)
                    return

                normalized_sources = self._normalize_sources(source_paths)
                output_dir_path = Path(output_dir)
                output_dir_path.mkdir(parents=True, exist_ok=True)
                loop_res = self._run_period_batch_loop(
                    normalized_sources, output_dir_path, start, end, on_complete, cancel_event
                )
                if loop_res is None:
                    return
                files_written, total_rows = loop_res
                if files_written == 0:
                    raise ValueError("РСЧ: нет строк за выбранный период")
                msg = self._format_batch_summary("РСЧ отчеты за период собраны", files_written, total_rows, [])
                on_complete(True, msg, output_dir_path)
            except Exception as e:
                logging.exception("RSC period batch build error: %s", e)
                on_complete(False, f"Ошибка пакетной сборки РСЧ за период: {e}", None)

        self._start_thread(task)

    def _execute_single_source_batch(
        self,
        normalized_sources: Sequence[Path],
        normalized_outputs: Sequence[Path],
        target_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event],
    ) -> Optional[tuple[int, List[str], List[Path]]]:
        total_rows = 0
        issues: List[str] = []
        partial_files: List[Path] = []
        drive_letters = self._get_drive_letters()
        for src, out in zip(normalized_sources, normalized_outputs, strict=True):
            if _is_cancelled(cancel_event):
                _cancel_message(on_complete, *normalized_outputs)
                return None
            written_rows = build_rsch_report(
                src, out, target_date=target_date, issues_sink=issues, drive_letters=drive_letters
            )
            if written_rows:
                total_rows += written_rows
            elif path_exists_with_timeout(out):
                _mark_partial(out)
                partial_files.append(out)
        return total_rows, issues, partial_files

    def run_rsch_report_batch(
        self,
        source_paths: Sequence[Path],
        output_paths: Sequence[Path],
        selected_date: Any,
        on_complete: Callable[[bool, str, Optional[Path]], None],
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Build separate RSC reports per source workbook."""

        def task() -> None:
            try:
                target_date = self._coerce_date(selected_date)
                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, *output_paths)
                    return

                normalized_sources = [Path(p) for p in source_paths]
                normalized_outputs = [Path(p) for p in output_paths]
                if len(normalized_sources) != len(normalized_outputs):
                    raise ValueError("Sources and outputs count mismatch")
                if len({str(path) for path in normalized_outputs}) != len(normalized_outputs):
                    raise ValueError("Duplicate output paths")

                batch_res = self._execute_single_source_batch(
                    normalized_sources, normalized_outputs, target_date, on_complete, cancel_event
                )
                if batch_res is None:
                    return
                total_rows, issues, partial_files = batch_res
                if total_rows == 0:
                    raise ValueError("РСЧ: нет строк за выбранную дату")

                msg = self._format_batch_summary("РСЧ отчеты собраны", len(normalized_outputs), total_rows, issues)
                if partial_files:
                    msg += f" {len(partial_files)} файл(ов) без строк помечены как .partial (не перезаписаны)"
                on_complete(True, msg, normalized_outputs[0].parent if normalized_outputs else None)
            except Exception as e:
                logging.exception("RSC batch build error: %s", e)
                on_complete(False, f"Ошибка пакетной сборки РСЧ: {e}", None)

        self._start_thread(task)
