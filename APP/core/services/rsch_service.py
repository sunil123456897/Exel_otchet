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
                start = start_date.date() if hasattr(start_date, "date") else start_date
                end = end_date.date() if hasattr(end_date, "date") else end_date

                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_path)
                    return

                if isinstance(source_paths, (str, Path)):
                    normalized_sources = [Path(source_paths)]
                else:
                    normalized_sources = [Path(p) for p in source_paths]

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
                    req,
                    cancel_event=cancel_event,
                    on_progress=on_progress,
                    on_current_file=on_current_file,
                )
                if not res.success:
                    if _is_cancelled(cancel_event):
                        _cancel_message(on_complete, output_path)
                        return
                    raise ValueError(res.error or "РСЧ: нет строк за выбранный период")

                msg = (
                    f"РСЧ отчет за период собран: {res.total_rows} строк из "
                    f"{len(normalized_sources)} файлов"
                )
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
                start = start_date.date() if hasattr(start_date, "date") else start_date
                end = end_date.date() if hasattr(end_date, "date") else end_date

                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, output_dir)
                    return

                if isinstance(source_paths, (str, Path)):
                    normalized_sources = [Path(source_paths)]
                else:
                    normalized_sources = [Path(p) for p in source_paths]

                output_dir_path = Path(output_dir)
                output_dir_path.mkdir(parents=True, exist_ok=True)

                current = start
                total_rows = 0
                files_written = 0
                issues: List[str] = []
                written_outputs: List[Path] = []
                while current <= end:
                    if _is_cancelled(cancel_event):
                        # Только файлы ЭТОГО прогона: mark_partial(каталог)
                        # переименовал бы и успешные отчёты, и файлы прошлых
                        # запусков.
                        _cancel_message(on_complete, *written_outputs)
                        return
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

                if files_written == 0:
                    raise ValueError("РСЧ: нет строк за выбранный период")

                if issues:
                    msg = (
                        f"РСЧ отчеты за период собраны: {files_written} файлов, {total_rows} строк. "
                        f"Есть проблемы с листами: {build_issue_preview(issues)}"
                    )
                else:
                    msg = (
                        f"РСЧ отчеты за период собраны: {files_written} файлов, {total_rows} строк"
                    )

                on_complete(True, msg, output_dir_path)
            except Exception as e:
                logging.exception("RSC period batch build error: %s", e)
                on_complete(False, f"Ошибка пакетной сборки РСЧ за период: {e}", None)

        self._start_thread(task)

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
                target_date = selected_date
                if hasattr(selected_date, "date"):
                    target_date = selected_date.date()

                if _is_cancelled(cancel_event):
                    _cancel_message(on_complete, *output_paths)
                    return

                normalized_sources = [Path(p) for p in source_paths]
                normalized_outputs = [Path(p) for p in output_paths]
                if len(normalized_sources) != len(normalized_outputs):
                    raise ValueError("Sources and outputs count mismatch")
                if len({str(path) for path in normalized_outputs}) != len(normalized_outputs):
                    raise ValueError("Duplicate output paths")

                total_rows = 0
                issues: List[str] = []
                partial_files: List[Path] = []
                for src, out in zip(normalized_sources, normalized_outputs, strict=True):
                    if _is_cancelled(cancel_event):
                        _cancel_message(on_complete, *normalized_outputs)
                        return
                    written_rows = build_rsch_report(
                        src,
                        out,
                        target_date=target_date,
                        issues_sink=issues,
                        drive_letters=self._get_drive_letters(),
                    )
                    if written_rows:
                        total_rows += written_rows
                    elif path_exists_with_timeout(out):
                        # Ноль строк — почти всегда сеть «моргнула» или
                        # источник не дочитался, а не «строк больше нет».
                        # Удалять ранее сгенерированный отчёт нельзя — это
                        # тихая потеря данных. Паттерн .partial, как при
                        # отмене: пользователь сам решит, удалять ли файл.
                        _mark_partial(out)
                        partial_files.append(out)

                output_dir = normalized_outputs[0].parent if normalized_outputs else None
                if total_rows == 0:
                    raise ValueError("РСЧ: нет строк за выбранную дату")

                if issues:
                    msg = (
                        f"РСЧ отчеты собраны: {len(normalized_outputs)} файлов, {total_rows} строк. "
                        f"Есть проблемы с листами: {build_issue_preview(issues)}"
                    )
                else:
                    msg = (
                        f"РСЧ отчеты собраны: {len(normalized_outputs)} файлов, {total_rows} строк"
                    )
                if partial_files:
                    msg += (
                        f" {len(partial_files)} файл(ов) без строк помечены "
                        "как .partial (не перезаписаны)"
                    )

                on_complete(
                    True,
                    msg,
                    output_dir,
                )
            except Exception as e:
                logging.exception("RSC batch build error: %s", e)
                on_complete(False, f"Ошибка пакетной сборки РСЧ: {e}", None)

        self._start_thread(task)
