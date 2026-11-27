"""Tests for AppController consolidation wiring and ConsolidationPipeline routing (Ticket 04)."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock

import pytest

from core.app_controller import AppController
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationResult,
)
from core.services.pipelines.consolidation_pipeline import (
    ConsolidationPipeline,
    ConsolidationRequest as PipelineRequest,
)


@pytest.fixture
def mock_app_controller() -> AppController:
    mock_cfg_ctl = MagicMock()
    mock_cfg_ctl.config = {}
    mock_cfg_ctl.employees = {}
    mock_ingestion = MagicMock()
    mock_persistence = MagicMock()
    mock_validator = MagicMock()
    mock_logic = MagicMock()
    mock_writer = MagicMock()

    ctl = AppController(
        config_controller=mock_cfg_ctl,
        ingestion=mock_ingestion,
        persistence=mock_persistence,
        validator=mock_validator,
        logic_service=mock_logic,
        writer=mock_writer,
    )
    return ctl


def test_app_controller_has_consolidation_engine(mock_app_controller: AppController) -> None:
    assert hasattr(mock_app_controller, "consolidation_engine")
    assert isinstance(mock_app_controller.consolidation_engine, ConsolidationEngine)
    assert hasattr(mock_app_controller, "consolidation_pipeline")
    assert isinstance(mock_app_controller.consolidation_pipeline, ConsolidationPipeline)


def test_app_controller_run_consolidation(
    mock_app_controller: AppController, tmp_path: Path
) -> None:
    out_file = tmp_path / "Master.xlsx"
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=out_file,
        total_rows=12,
        unmapped_rows=0,
    )
    mock_app_controller.consolidation_engine = mock_engine

    # Intercept _start_thread to run task synchronously
    mock_app_controller._start_thread = lambda task: task()

    completed: list[tuple[bool, str, Optional[Path]]] = []
    mock_app_controller.run_consolidation(
        selected_date=datetime.date(2026, 8, 24),
        on_progress=lambda _: None,
        on_complete=lambda ok, msg, p: completed.append((ok, msg, p)),
        curator="boris",
    )

    assert len(completed) == 1
    ok, msg, path = completed[0]
    assert ok is True
    assert path == out_file
    assert "12" in msg

    mock_engine.consolidate.assert_called_once()
    req = mock_engine.consolidate.call_args[0][0]
    assert req.target_date == "24.08.2026"
    assert req.curator == "boris"
    assert req.period_mode == "day"


def test_app_controller_run_consolidation_month(
    mock_app_controller: AppController, tmp_path: Path
) -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=tmp_path / "Month.xlsx",
        total_rows=40,
        unmapped_rows=0,
    )
    mock_app_controller.consolidation_engine = mock_engine
    mock_app_controller._start_thread = lambda task: task()

    completed: list[bool] = []
    mock_app_controller.run_consolidation_month(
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


def test_app_controller_run_consolidation_all_dates(
    mock_app_controller: AppController, tmp_path: Path
) -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=tmp_path / "All.xlsx",
        total_rows=100,
        unmapped_rows=0,
    )
    mock_app_controller.consolidation_engine = mock_engine
    mock_app_controller._start_thread = lambda task: task()

    completed: list[bool] = []
    mock_app_controller.run_consolidation_all_dates(
        on_progress=lambda _: None,
        on_complete=lambda ok, _m, _p: completed.append(ok),
    )

    assert completed == [True]
    req = mock_engine.consolidate.call_args[0][0]
    assert req.period_mode == "all_dates"


def test_app_controller_run_consolidation_blocking(
    mock_app_controller: AppController, tmp_path: Path
) -> None:
    out_file = tmp_path / "Consolidated.xlsx"
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=out_file,
        total_rows=25,
        unmapped_rows=0,
    )
    mock_app_controller.consolidation_engine = mock_engine

    path = mock_app_controller._run_consolidation_blocking(
        target_date_str="24.08.2026",
        start_date_str=None,
        end_date_str=None,
        session_type="daily",
        curator="boris",
    )
    assert path == out_file

    mock_engine.consolidate.return_value = ConsolidationResult(
        success=False,
        output_path=None,
        total_rows=0,
        unmapped_rows=0,
        error="Blocked",
    )
    with pytest.raises(RuntimeError) as exc_info:
        mock_app_controller._run_consolidation_blocking(
            target_date_str="24.08.2026",
            start_date_str=None,
            end_date_str=None,
            session_type="daily",
            curator="boris",
        )
    assert "Blocked" in str(exc_info.value)


def test_consolidation_pipeline_delegates_to_engine() -> None:
    mock_engine = MagicMock(spec=ConsolidationEngine)
    mock_engine.consolidate.return_value = ConsolidationResult(
        success=True,
        output_path=Path("out.xlsx"),
        total_rows=8,
        unmapped_rows=1,
        execution_time_seconds=0.15,
    )

    pipeline = ConsolidationPipeline(engine=mock_engine)
    req = PipelineRequest(
        target_date=datetime.date(2026, 8, 24),
        curator_files={"Иванов": ["file.xlsx"]},
    )

    result = pipeline.run(req)

    assert result.success is True
    assert result.total_processed_rows == 8
    assert result.errors == []
    assert result.stats["unmapped_rows"] == 1
    assert result.stats["execution_time_seconds"] == 0.15

    mock_engine.consolidate.assert_called_once()
    engine_req = mock_engine.consolidate.call_args[0][0]
    assert engine_req.target_date == "24.08.2026"
    assert engine_req.employee_map == {"Иванов": ["file.xlsx"]}
