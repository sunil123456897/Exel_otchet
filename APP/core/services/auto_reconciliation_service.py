from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence

from core.app.cancellation import cancel_message as _cancel_message, is_cancelled as _is_cancelled
from core.app.curator_paths import (
    get_curator_config,
    get_network_drive_letters,
    is_report_writable,
    resolve_report_path,
)
from core.app.message_formatting import build_issue_preview
from core.infra.reconciliation import build_combined_reconciliation_report
from core.infra.rsch import build_rsch_report

logger = logging.getLogger(__name__)


class ConsolidationRunError(RuntimeError):
    def __init__(self, message: str, code: str = "failed") -> None:
        super().__init__(message)
        self.code = code


def write_empty_auto_reconciliation_report(
    config_controller: Any,
    writer: Any,
    curator: str,
    target_date: Any,
) -> Path:
    curator_config = get_curator_config(config_controller.config, curator)
    if not curator_config:
        raise RuntimeError(f"Не настроен отчет куратора {curator}")
    if not is_report_writable(config_controller, curator_config):
        raise RuntimeError(f"Файл отчета {curator} занят в Excel! Закройте его и повторите.")

    output_path = resolve_report_path(config_controller, curator_config)
    write_empty_report = getattr(writer, "write_empty_daily_report", None)
    if not callable(write_empty_report):
        raise RuntimeError("Экспортер не поддерживает пустой отчет для автосверки")

    if not write_empty_report(
        output_path,
        target_date,
        curator=curator,
        curator_config=curator_config,
    ):
        raise RuntimeError(f"Ошибка записи пустого отчета куратора {curator}")
    return output_path


def run_auto_master_report(
    run_blocking_fn: Callable[..., Path],
    config_controller: Any,
    writer: Any,
    *,
    label: str,
    curator: Optional[str],
    date_suffix: str,
    target_date: Any,
) -> Path:
    try:
        return run_blocking_fn(
            target_date_str=date_suffix,
            start_date_str=None,
            end_date_str=None,
            session_type="daily",
            curator=curator,
        )
    except ConsolidationRunError as exc:
        if exc.code == "empty_data":
            if curator:
                return write_empty_auto_reconciliation_report(
                    config_controller, writer, curator, target_date
                )
            raise RuntimeError(f"{label}: Нет данных за {date_suffix}") from exc
        raise RuntimeError(f"{label}: {exc}") from exc
    except RuntimeError as exc:
        raise RuntimeError(f"{label}: {exc}") from exc


from core.services.reconciliation_engine import (
    ReconciliationEngine,
    ReconciliationRequest,
)
from core.services.rsch_engine import RschEngine, RschRequest


def execute_auto_reconciliation_day_task(
    run_auto_master_fn: Callable[..., Path],
    config_controller: Any,
    alias_repo: Optional[Any],
    source_paths: Path | Sequence[Path],
    output_path: Path,
    selected_date: Any,
    on_complete: Callable[[bool, str, Optional[Path]], None],
    cancel_event: Optional[threading.Event] = None,
    rsch_engine: Optional[RschEngine] = None,
    recon_engine: Optional[ReconciliationEngine] = None,
) -> None:
    try:
        target_date = selected_date.date() if hasattr(selected_date, "date") else selected_date
        date_suffix = target_date.strftime("%d.%m.%Y")
        output_path_resolved = Path(output_path)
        rsch_output = output_path_resolved.parent / f"РСЧ_отчет_{date_suffix}.xlsx"

        if _is_cancelled(cancel_event):
            _cancel_message(on_complete, output_path_resolved, rsch_output)
            return

        master_paths = {
            "Общий": run_auto_master_fn(
                label="Общий",
                curator=None,
                date_suffix=date_suffix,
                target_date=target_date,
            ),
            "Борис": run_auto_master_fn(
                label="Борис",
                curator="boris",
                date_suffix=date_suffix,
                target_date=target_date,
            ),
            "Иван": run_auto_master_fn(
                label="Иван",
                curator="ivan",
                date_suffix=date_suffix,
                target_date=target_date,
            ),
        }

        if _is_cancelled(cancel_event):
            _cancel_message(on_complete, output_path_resolved, rsch_output)
            return

        if isinstance(source_paths, (str, Path)):
            normalized_sources = [Path(source_paths)]
        else:
            normalized_sources = [Path(p) for p in source_paths]

        issues: List[str] = []
        if rsch_engine is not None:
            req = RschRequest(
                target_date=date_suffix,
                period_mode="day",
                output_path=rsch_output,
                source_paths=normalized_sources,
            )
            res = rsch_engine.process_statements(req, cancel_event=cancel_event)
            if not res.success or res.total_rows == 0:
                on_complete(
                    True,
                    f"Нет данных РСЧ за {date_suffix}. Автосверка пропущена.",
                    None,
                )
                return
            rsch_rows = res.total_rows
        else:
            rsch_rows = build_rsch_report(
                normalized_sources,
                rsch_output,
                target_date=target_date,
                issues_sink=issues,
                drive_letters=get_network_drive_letters(config_controller.config),
            )
            if rsch_rows == 0:
                on_complete(
                    True,
                    f"Нет данных РСЧ за {date_suffix}. Автосверка пропущена.",
                    None,
                )
                return

        if _is_cancelled(cancel_event):
            _cancel_message(on_complete, output_path_resolved, rsch_output)
            return

        if recon_engine is not None:
            r_req = ReconciliationRequest(
                master_files=master_paths,
                rsch_file=rsch_output,
                output_path=output_path_resolved,
                start_date=date_suffix,
                end_date=date_suffix,
            )
            r_res = recon_engine.reconcile(r_req, cancel_event=cancel_event)
            if not r_res.success:
                on_complete(
                    False,
                    f"Автосверка за {date_suffix} не собрана: {r_res.error}",
                    None,
                )
                return
            msg = (
                "Автосверка собрана: "
                f"{r_res.matched_count} совпадений, "
                f"{r_res.discrepancy_count} расхождений. "
                f"РСЧ: {rsch_rows} строк."
            )
            on_complete(True, msg, output_path_resolved)
            return

        try:
            counts = build_combined_reconciliation_report(
                master_paths,
                rsch_output,
                output_path_resolved,
                target_date=target_date,
                drive_letters=get_network_drive_letters(config_controller.config),
                alias_repo=alias_repo,
            )
        except ValueError as e:
            on_complete(
                False,
                f"Автосверка за {date_suffix} не собрана: {e}",
                None,
            )
            return
        issue_note = (
            f" Есть проблемы с листами РСЧ: {build_issue_preview(issues)}" if issues else ""
        )
        msg = (
            "Автосверка собрана: "
            f"Общий {counts.get('Общий', 0)}, "
            f"Борис {counts.get('Борис', 0)}, "
            f"Иван {counts.get('Иван', 0)} строк. "
            f"РСЧ: {rsch_rows} строк."
            f"{issue_note}"
        )
        on_complete(True, msg, output_path_resolved)
    except Exception as e:
        logger.exception("Auto reconciliation error: %s", e)
        on_complete(False, f"Ошибка автоматической сверки: {e}", None)
