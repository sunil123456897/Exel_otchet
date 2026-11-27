"""Edge-case regression tests for reconciliation, RSCH ingestion, and temp cleanup."""

from __future__ import annotations

import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
import zipfile

import openpyxl
import pytest

import core.services.reconciliation_formatter as rf
import core.services.rsch_parser as rp
from core.services.pipelines.rsch_ingestion_pipeline import (
    RschIngestionConfig,
    RschIngestionPipeline,
)
from core.services.reconciliation_engine import (
    ReconciliationEngine,
    ReconciliationRequest,
)
from core.services.reconciliation_service import ReconciliationService
from core.services.rsch_engine import RschEngine, RschRequest, RschResult


def _create_rsch_sample_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    try:
        ws = wb.active
        ws.title = "Выписка"
        ws.append(
            ["Дата", "Исполнитель", "Заказчик", "Контрагент", "Комментарий", "Приход", "Расход", "Счет"]
        )
        ws.append(["01.03.2026", "Исп1", "ООО Альфа", "Банк 1", "оплата 1", 100.0, 0.0, "40702"])
        ws.append(["15.03.2026", "Исп2", "ООО Бета", "Банк 1", "оплата 2", 200.0, 0.0, "40702"])
        ws.append(["25.03.2026", "Исп3", "ООО Гамма", "Банк 1", "оплата 3", 300.0, 0.0, "40702"])
        wb.save(path)
    finally:
        wb.close()


def test_get_cell_bounds_safe_returns_none() -> None:
    row = ["01.03.2026", "ООО Альфа"]
    col_map = {"date": 0, "customer": 1, "income": 7}
    assert rf._get_cell(row, col_map, "date") == "01.03.2026"
    assert rf._get_cell(row, col_map, "income") is None
    assert rf._get_cell(row, col_map, "missing_key") is None


def test_collect_rsch_candidates_single_sided_date_filters(tmp_path: Path) -> None:
    rsch_path = tmp_path / "rsch_dates.xlsx"
    _create_rsch_sample_workbook(rsch_path)

    only_start = rf.collect_rsch_candidates_from_file(
        rsch_path, start_d=datetime.date(2026, 3, 15), end_d=None
    )
    assert [c.extra_info["customer"] for c in only_start] == ["ООО Бета", "ООО Гамма"]

    only_end = rf.collect_rsch_candidates_from_file(
        rsch_path, start_d=None, end_d=datetime.date(2026, 3, 15)
    )
    assert [c.extra_info["customer"] for c in only_end] == ["ООО Альфа", "ООО Бета"]

    bounded = rf.collect_rsch_candidates_from_file(
        rsch_path,
        start_d=datetime.date(2026, 3, 15),
        end_d=datetime.date(2026, 3, 15),
    )
    assert [c.extra_info["customer"] for c in bounded] == ["ООО Бета"]


def test_reconciliation_in_memory_populates_items_and_service_sets_both_dates(
    tmp_path: Path,
) -> None:
    engine = ReconciliationEngine()
    res = engine.reconcile(
        ReconciliationRequest(
            master_records=[{"customer": "ООО Альфа", "amount": Decimal("500.00")}],
            rsch_records=[{"customer": "ООО Альфа", "amount": Decimal("500.00")}],
        )
    )
    assert res.success is True
    assert len(res.items) == 1
    assert res.items[0]["customer"] == "ООО Альфа"
    assert res.items[0]["status"] == "EXACT"

    captured_requests: list[ReconciliationRequest] = []
    captured_items: list[Any] = []
    completed: list[tuple[bool, str, Path | None]] = []

    class _FakeEngine(ReconciliationEngine):
        def reconcile(self, request: ReconciliationRequest, cancel_event: Any = None):
            captured_requests.append(request)
            return super().reconcile(
                ReconciliationRequest(
                    master_records=[{"customer": "ООО Бета", "amount": Decimal("120.00")}],
                    rsch_records=[{"customer": "ООО Бета", "amount": Decimal("120.00")}],
                    output_path=request.output_path,
                ),
                cancel_event=cancel_event,
            )

    svc = ReconciliationService(
        start_thread_fn=lambda fn: fn(),
        get_drive_letters_fn=lambda: ("Q", "Z"),
        engine=_FakeEngine(),
    )
    svc.run_reconciliation_report(
        master_paths={"Борис": tmp_path / "m.xlsx"},
        rsch_path=tmp_path / "r.xlsx",
        output_path=tmp_path / "out.xlsx",
        selected_date=datetime.date(2026, 3, 14),
        on_complete=lambda ok, msg, path: completed.append((ok, msg, path)),
        on_results=captured_items.extend,
    )

    assert len(captured_requests) == 1
    assert captured_requests[0].start_date == "14.03.2026"
    assert captured_requests[0].end_date == "14.03.2026"
    assert len(captured_items) == 1
    assert captured_items[0]["customer"] == "ООО Бета"
    assert completed and completed[0][0] is True


def test_rsch_ingestion_pipeline_period_does_not_create_cwd_excel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    src = tmp_path / "bank.xlsx"
    _create_rsch_sample_workbook(src)

    seen_requests: list[RschRequest] = []

    class _SpyRschEngine(RschEngine):
        def process_statements(self, request: RschRequest, cancel_event: Any = None) -> RschResult:
            seen_requests.append(request)
            return super().process_statements(request, cancel_event=cancel_event)

    pipeline = RschIngestionPipeline(engine=_SpyRschEngine())
    result = pipeline.execute(
        RschIngestionConfig(
            source_paths=[src],
            start_date=datetime.date(2026, 3, 10),
            end_date=datetime.date(2026, 3, 20),
        )
    )

    assert result.success is True
    assert len(seen_requests) == 1
    assert seen_requests[0].period_mode == "period"
    assert seen_requests[0].start_date == "10.03.2026"
    assert seen_requests[0].end_date == "20.03.2026"
    assert seen_requests[0].export_excel is False
    assert list(tmp_path.glob("РСЧ_отчет_*.xlsx")) == []


def test_temp_copy_cleanup_runs_when_reader_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dummy_src = tmp_path / "source.xlsx"
    dummy_src.write_bytes(b"placeholder")

    def _boom(_path: str) -> Any:
        raise RuntimeError("corrupt workbook")

    # 1. rsch_parser.read_workbook_statements (falls back to openpyxl and raises BadZipFile, still deleting temp)
    tmp_rsch_copy = tmp_path / "tmp_rsch_copy.xlsx"
    tmp_rsch_copy.write_bytes(b"temp")
    monkeypatch.setattr(rp, "get_local_copy", lambda *_a, **_kw: (str(tmp_rsch_copy), str(tmp_rsch_copy)))
    monkeypatch.setattr(rp.CalamineWorkbook, "from_path", _boom)
    with pytest.raises(zipfile.BadZipFile):
        rp.read_workbook_statements(dummy_src, "all", None, None)
    assert not tmp_rsch_copy.exists()

    # 2. reconciliation_formatter.collect_rsch_candidates_from_file
    tmp_rf_copy = tmp_path / "tmp_rf_copy.xlsx"
    tmp_rf_copy.write_bytes(b"temp")
    monkeypatch.setattr(rf, "get_local_copy", lambda *_a, **_kw: (str(tmp_rf_copy), str(tmp_rf_copy)))
    monkeypatch.setattr(rf.CalamineWorkbook, "from_path", _boom)
    assert rf.collect_rsch_candidates_from_file(dummy_src) == []
    assert not tmp_rf_copy.exists()

    # 3. reconciliation_formatter.collect_master_candidates_from_file
    tmp_master_copy = tmp_path / "tmp_master_copy.xlsx"
    tmp_master_copy.write_bytes(b"temp")
    monkeypatch.setattr(
        rf, "get_local_copy", lambda *_a, **_kw: (str(tmp_master_copy), str(tmp_master_copy))
    )
    assert rf.collect_master_candidates_from_file(dummy_src, "Борис") == []
    assert not tmp_master_copy.exists()


def test_rsch_ingestion_pipeline_returns_failure_on_cancelled_partial_rows(
    tmp_path: Path,
) -> None:
    src = tmp_path / "bank.xlsx"
    _create_rsch_sample_workbook(src)

    class _PartialCancelledRschEngine(RschEngine):
        def process_statements(self, request: RschRequest, cancel_event: Any = None) -> RschResult:
            return RschResult(
                success=False,
                output_path=None,
                total_statements=1,
                total_rows=1,
                unmapped_rows=0,
                error="Операция отменена",
                rows=[{"date": "01.03.2026", "customer": "ООО Альфа", "income": 100.0}],
            )

    staged_calls: list[Any] = []

    class _SpyStaging:
        def save_parsed_rsch_rows(self, key: str, rows: list[dict[str, Any]]) -> None:
            staged_calls.append((key, rows))

    pipeline = RschIngestionPipeline(
        staging_repo=_SpyStaging(),  # type: ignore[arg-type]
        engine=_PartialCancelledRschEngine(),
    )
    res = pipeline.execute(
        RschIngestionConfig(source_paths=[src], target_date=datetime.date(2026, 3, 1))
    )
    assert res.success is False
    assert res.error_message == "Операция отменена"
    assert len(res.rows) == 1
    assert staged_calls == []
