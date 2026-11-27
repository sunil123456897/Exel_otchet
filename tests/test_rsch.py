"""End-to-end and integration tests for RschService & RschEngine delegation (Ticket 05)."""

from __future__ import annotations

import threading
import time
from datetime import date
from pathlib import Path
from typing import Any

import openpyxl

from core.services.rsch_service import RschService


def _create_sample_rsch_workbook(path: Path, rows_data: list[list[Any]]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Выписка"
    headers = [
        "Дата",
        "Контрагент",
        "Клиент",
        "Приход",
        "Расход",
        "Комиссия",
        "Итого",
        "Транзит",
        "Исполнитель",
        "Комментарий",
        "Р/С",
    ]
    ws.append(headers)
    for r in rows_data:
        ws.append(r)
    wb.save(path)
    wb.close()


def _make_service() -> RschService:
    def start_thread(target: Any) -> None:
        t = threading.Thread(target=target, daemon=True)
        t.start()

    return RschService(
        start_thread_fn=start_thread,
        get_drive_letters_fn=lambda: ("Q", "Z"),
    )


def test_rsch_service_run_rsch_report_success(tmp_path: Path) -> None:
    """Verify RschService.run_rsch_report successfully delegates to RschEngine."""
    target_d = date(2026, 8, 24)
    src_file = tmp_path / "bank_stmt.xlsx"
    out_file = tmp_path / "rsch_out.xlsx"

    rows = [
        [
            "24.08.2026",
            "ООО Альфа",
            "ООО Альфа",
            50000.00,
            0,
            500.00,
            49500.00,
            0,
            "Иванов",
            "Оплата счета 1",
            "407028101",
        ],
        [
            "24.08.2026",
            "ИП Бета",
            "ИП Бета",
            0,
            15000.00,
            150.00,
            -15150.00,
            0,
            "Петров",
            "Возврат",
            "407028102",
        ],
    ]
    _create_sample_rsch_workbook(src_file, rows)

    service = _make_service()
    completed: dict[str, Any] = {}

    def on_complete(ok: bool, msg: str, path: Path | None) -> None:
        completed["ok"] = ok
        completed["msg"] = msg
        completed["path"] = path

    service.run_rsch_report(
        source_paths=[src_file],
        output_path=out_file,
        selected_date=target_d,
        on_complete=on_complete,
    )

    deadline = time.monotonic() + 5.0
    while "ok" not in completed and time.monotonic() < deadline:
        time.sleep(0.05)

    assert completed.get("ok") is True
    assert out_file.exists()
    assert "собран" in completed.get("msg", "")


def test_rsch_service_run_rsch_report_period_success(tmp_path: Path) -> None:
    """Verify RschService.run_rsch_report_period generates multi-day sheet report."""
    src_file = tmp_path / "bank_multi.xlsx"
    out_file = tmp_path / "rsch_period_out.xlsx"

    rows = [
        [
            "10.08.2026",
            "ООО Гамма",
            "ООО Гамма",
            20000.00,
            0,
            200.00,
            19800.00,
            0,
            "Иванов",
            "Пополнение",
            "407028101",
        ],
        [
            "15.08.2026",
            "ООО Дельта",
            "ООО Дельта",
            30000.00,
            0,
            300.00,
            29700.00,
            0,
            "Сидоров",
            "Контракт 42",
            "407028103",
        ],
    ]
    _create_sample_rsch_workbook(src_file, rows)

    service = _make_service()
    completed: dict[str, Any] = {}

    service.run_rsch_report_period(
        source_paths=[src_file],
        output_path=out_file,
        start_date=date(2026, 8, 1),
        end_date=date(2026, 8, 20),
        on_complete=lambda ok, msg, path: completed.update({"ok": ok, "msg": msg, "path": path}),
    )

    deadline = time.monotonic() + 5.0
    while "ok" not in completed and time.monotonic() < deadline:
        time.sleep(0.05)

    assert completed.get("ok") is True
    assert out_file.exists()

    wb = openpyxl.load_workbook(out_file, data_only=True)
    assert "10.08.2026" in wb.sheetnames
    assert "15.08.2026" in wb.sheetnames
    wb.close()


def test_rsch_service_cancellation(tmp_path: Path) -> None:
    """Verify cooperative cancellation in RschService."""
    src_file = tmp_path / "bank_stmt.xlsx"
    out_file = tmp_path / "rsch_cancelled.xlsx"
    _create_sample_rsch_workbook(src_file, [])

    service = _make_service()
    cancel_evt = threading.Event()
    cancel_evt.set()

    completed: dict[str, Any] = {}
    service.run_rsch_report(
        source_paths=[src_file],
        output_path=out_file,
        selected_date=date(2026, 8, 24),
        on_complete=lambda ok, msg, path: completed.update({"ok": ok, "msg": msg, "path": path}),
        cancel_event=cancel_evt,
    )

    deadline = time.monotonic() + 5.0
    while "ok" not in completed and time.monotonic() < deadline:
        time.sleep(0.05)

    assert completed.get("ok") is False
    assert "отменена" in completed.get("msg", "")


def test_rsch_service_empty_rows_error(tmp_path: Path) -> None:
    """Verify error reporting when statement has no matching rows."""
    src_file = tmp_path / "bank_empty.xlsx"
    out_file = tmp_path / "rsch_empty.xlsx"
    _create_sample_rsch_workbook(src_file, [])

    service = _make_service()
    completed: dict[str, Any] = {}
    service.run_rsch_report(
        source_paths=[src_file],
        output_path=out_file,
        selected_date=date(2026, 8, 24),
        on_complete=lambda ok, msg, path: completed.update({"ok": ok, "msg": msg, "path": path}),
    )

    deadline = time.monotonic() + 5.0
    while "ok" not in completed and time.monotonic() < deadline:
        time.sleep(0.05)

    assert completed.get("ok") is False
    assert "нет строк" in completed.get("msg", "")
