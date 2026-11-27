"""Tests for Fast RSCH Ingestion Pipeline & Hybrid Storage (Ticket 03)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl

from core.infra.db_connection import SQLiteConnectionManager
from core.infra.event_queue import WorkerEventQueue, PipelineProgressEvent
from core.services.pipelines.rsch_ingestion_pipeline import (
    RschIngestionPipeline,
    RschIngestionConfig,
    RschIngestionResult,
)


def _create_sample_rsch_workbook(path: Path, target_date: date) -> None:
    """Helper creating a sample valid RSCH Excel workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "РСЧ"

    # Header at row 1
    headers = [
        "Дата",
        "Контрагент",
        "Клиент",
        "Приход РСЧ",
        "Расход РСЧ",
        "Комиссия",
        "Итого",
        "Транзит",
        "Куратор",
        "Комментарий",
    ]
    ws.append(headers)

    # Sample rows
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "ООО Ромашка",
            "ООО Ромашка",
            150000.50,
            0,
            1500.00,
            148500.50,
            0,
            "Иван Иванов",
            "Оплата по счету 123",
        ]
    )
    ws.append(
        [
            target_date.strftime("%d.%m.%Y"),
            "ИП Сидоров",
            "ИП Сидоров",
            0,
            50000.00,
            500.00,
            -50500.00,
            0,
            "Борис Борисов",
            "Возврат средств",
        ]
    )
    wb.save(path)


def test_rsch_ingestion_pipeline_extracts_and_stores_in_staging(tmp_path: Path) -> None:
    """Verify RSCH pipeline extracts rows with exact Decimals and emits progress events."""
    db_path = tmp_path / "cache.db"
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"

    db_manager = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    db_manager.init_db(schema_path)

    sample_date = date(2026, 8, 24)
    rsch_file = tmp_path / "RSCH_sample.xlsx"
    _create_sample_rsch_workbook(rsch_file, sample_date)

    event_queue = WorkerEventQueue()
    progress_events = []
    event_queue.subscribe(
        lambda ev: progress_events.append(ev) if isinstance(ev, PipelineProgressEvent) else None
    )

    pipeline = RschIngestionPipeline(
        db_manager=db_manager,
        event_queue=event_queue,
    )

    config = RschIngestionConfig(
        source_paths=[rsch_file],
        target_date=sample_date,
    )

    result: RschIngestionResult = pipeline.execute(config)

    assert result.success is True
    assert result.total_files == 1
    assert result.total_rows == 2
    assert len(result.rows) == 2

    # Assert exact Decimal precision
    row1 = result.rows[0]
    assert row1["customer"] == "ООО Ромашка"
    assert isinstance(row1["income"], Decimal)
    assert row1["income"] == Decimal("150000.50")

    # Assert progress events were dispatched
    assert len(progress_events) >= 1
    assert any(ev.percentage == 1.0 for ev in progress_events)
