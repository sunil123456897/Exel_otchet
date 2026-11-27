"""Unit tests for backward-compatible ConsolidationService adapter (Ticket 04)."""

from __future__ import annotations

import datetime
import threading
from pathlib import Path
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationResult,
)
from core.services.consolidation_service import (
    ConsolidationRunError,
    ConsolidationService,
)


def test_consolidation_service_init_legacy_args() -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    resolve_fn = MagicMock(return_value={})
    no_files_fn = MagicMock(return_value="No files")
    start_th = MagicMock()

    service = ConsolidationService(
        resolve_employees_fn=resolve_fn,
        build_no_files_msg_fn=no_files_fn,
        start_thread_fn=start_th,
        engine=mock_engine,
    )

    assert service.engine is mock_engine
    assert service._build_no_files_message() == "No files"


def test_execute_consolidation_success(tmp_path: Path) -> None:
    out_file = tmp_path / "Report.xlsx"
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=out_file,
        total_rows=15,
        unmapped_rows=0,
    )

    service = ConsolidationService(engine=mock_engine)

    progress_calls: list[float] = []
    complete_calls: list[tuple[bool, str, Optional[Path]]] = []

    service.execute_consolidation(
        on_progress=progress_calls.append,
        on_complete=lambda ok, msg, p: complete_calls.append((ok, msg, p)),
        target_date_str="24.08.2026",
    )

    assert len(progress_calls) >= 2
    assert len(complete_calls) == 1
    ok, msg, path = complete_calls[0]
    assert ok is True
    assert path == out_file
    assert "15" in msg


def test_execute_consolidation_failure() -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=False,
        output_path=None,
        total_rows=0,
        unmapped_rows=0,
        error="Файлы кураторов не найдены",
    )

    service = ConsolidationService(engine=mock_engine)

    fail_codes: list[str] = []
    complete_calls: list[tuple[bool, str, Optional[Path]]] = []

    service.execute_consolidation(
        on_progress=lambda _: None,
        on_complete=lambda ok, msg, p: complete_calls.append((ok, msg, p)),
        target_date_str="24.08.2026",
        on_failure_code=fail_codes.append,
    )

    assert len(complete_calls) == 1
    assert complete_calls[0][0] is False
    assert fail_codes == ["no_files"]


def test_run_consolidation_and_thread_dispatch(tmp_path: Path) -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=tmp_path / "out.xlsx",
        total_rows=5,
        unmapped_rows=0,
    )

    threads_launched: list[threading.Thread] = []

    def synchronous_start_thread(fn: Any) -> None:
        t = threading.Thread(target=fn)
        threads_launched.append(t)
        t.run()  # run synchronously for predictable test assertions

    service = ConsolidationService(
        engine=mock_engine,
        start_thread_fn=synchronous_start_thread,
    )

    completed: list[bool] = []
    service.run_consolidation(
        selected_date=datetime.date(2026, 8, 24),
        on_progress=lambda _: None,
        on_complete=lambda ok, _m, _p: completed.append(ok),
    )

    assert len(threads_launched) == 1
    assert completed == [True]


def test_run_consolidation_month(tmp_path: Path) -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=tmp_path / "month.xlsx",
        total_rows=10,
        unmapped_rows=0,
    )

    service = ConsolidationService(
        engine=mock_engine,
        start_thread_fn=lambda fn: fn(),  # run in-thread
    )

    completed: list[bool] = []
    service.run_consolidation_month(
        start_date=datetime.date(2026, 8, 1),
        end_date=datetime.date(2026, 8, 31),
        on_progress=lambda _: None,
        on_complete=lambda ok, _m, _p: completed.append(ok),
    )

    assert completed == [True]
    req = mock_engine.consolidate.call_args[0][0]
    assert req.period_mode == "month"
    assert req.start_date == "01.08.2026"
    assert req.end_date == "31.08.2026"


def test_run_consolidation_all_dates(tmp_path: Path) -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=tmp_path / "all.xlsx",
        total_rows=50,
        unmapped_rows=0,
    )

    service = ConsolidationService(
        engine=mock_engine,
        start_thread_fn=lambda fn: fn(),
    )

    completed: list[bool] = []
    service.run_consolidation_all_dates(
        on_progress=lambda _: None,
        on_complete=lambda ok, _m, _p: completed.append(ok),
    )

    assert completed == [True]
    req = mock_engine.consolidate.call_args[0][0]
    assert req.period_mode == "all_dates"


def test_run_consolidation_blocking_success_and_error(tmp_path: Path) -> None:
    out_file = tmp_path / "Blocking.xlsx"
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=out_file,
        total_rows=5,
        unmapped_rows=0,
    )

    service = ConsolidationService(engine=mock_engine)

    # Success case
    path = service.run_consolidation_blocking(
        target_date_str="24.08.2026",
        start_date_str=None,
        end_date_str=None,
        session_type="daily",
        curator="boris",
    )
    assert path == out_file

    # Error case
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=False,
        output_path=None,
        total_rows=0,
        unmapped_rows=0,
        error="Blocked",
    )
    with pytest.raises(ConsolidationRunError) as exc_info:
        service.run_consolidation_blocking(
            target_date_str="24.08.2026",
            start_date_str=None,
            end_date_str=None,
            session_type="daily",
            curator="boris",
        )
    assert "Blocked" in str(exc_info.value)
    assert exc_info.value.code == "failed"
