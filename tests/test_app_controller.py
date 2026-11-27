"""Tests for AppController Facade, Worker Pool, and Maintenance (Ticket 06)."""

import sqlite3
from pathlib import Path
from unittest.mock import MagicMock

from core.app_controller import AppController
from core.infra.config_controller import ConfigController
from core.infra.event_queue import WorkerEventQueue
from core.services.pipelines import (
    TableSourceSpec,
    UniversalReconciliationRequest,
    UniversalReconciliationResult,
)


def _make_dummy_controller(tmp_path: Path) -> AppController:
    db_file = tmp_path / "test.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE dummy (id INTEGER PRIMARY KEY, val TEXT)")
    conn.commit()
    conn.close()

    cfg_mock = MagicMock(spec=ConfigController)
    cfg_mock.config = {"performance": {"max_workers": 2}}

    ingestion_mock = MagicMock()
    persistence_mock = MagicMock()
    persistence_mock.connection_manager = MagicMock()
    persistence_mock.connection_manager.check_integrity.return_value = (True, "OK")
    persistence_mock.get_connection = lambda: sqlite3.connect(db_file)
    persistence_mock.purge_old_sessions = MagicMock(return_value=0)
    persistence_mock.wait_for_writes = MagicMock()

    validator_mock = MagicMock()
    logic_mock = MagicMock()
    writer_mock = MagicMock()
    alias_mock = MagicMock()
    alias_mock.get_all_aliases.return_value = []

    event_queue = WorkerEventQueue()

    return AppController(
        config_controller=cfg_mock,
        ingestion=ingestion_mock,
        persistence=persistence_mock,
        validator=validator_mock,
        logic_service=logic_mock,
        writer=writer_mock,
        alias_repo=alias_mock,
        event_queue=event_queue,
    )


def test_app_controller_event_bus_injection(tmp_path: Path) -> None:
    custom_bus = WorkerEventQueue()
    received = []
    custom_bus.subscribe(lambda ev: received.append(ev))

    ctl = _make_dummy_controller(tmp_path)
    ctl.event_queue = custom_bus

    assert ctl.event_queue is custom_bus
    assert ctl.consolidation_engine.event_queue is not None


def test_app_controller_submit_task_and_thread_pool(tmp_path: Path) -> None:
    ctl = _make_dummy_controller(tmp_path)
    executed = []

    def task(val: int) -> int:
        executed.append(val)
        return val * 2

    future = ctl.submit_task(task, 42)
    result = future.result(timeout=5.0)

    assert result == 84
    assert executed == [42]


def test_app_controller_cooperative_cancellation(tmp_path: Path) -> None:
    ctl = _make_dummy_controller(tmp_path)

    assert not ctl.is_cancelled()
    ctl.cancel()
    assert ctl.is_cancelled()
    ctl.reset_cancel()
    assert not ctl.is_cancelled()


def test_app_controller_execute_vacuum(tmp_path: Path) -> None:
    ctl = _make_dummy_controller(tmp_path)
    ctl.execute_vacuum()

    ctl.persistence.purge_old_sessions.assert_called_with(max_age_days=14)
    ctl.persistence.wait_for_writes.assert_called_once_with(timeout=5.0)


def test_app_controller_check_db_integrity(tmp_path: Path) -> None:
    ctl = _make_dummy_controller(tmp_path)
    ok, msg = ctl.check_db_integrity()

    assert ok is True
    assert msg == "OK"


def test_app_controller_run_universal_reconciliation(tmp_path: Path) -> None:
    ctl = _make_dummy_controller(tmp_path)
    ctl.universal_mapper_pipeline = MagicMock()
    expected_result = UniversalReconciliationResult(success=True)
    ctl.universal_mapper_pipeline.execute.return_value = expected_result

    req = UniversalReconciliationRequest(
        source_a=TableSourceSpec(file_path=Path("a.xlsx")),
        source_b=TableSourceSpec(file_path=Path("b.xlsx")),
    )
    res = ctl.run_universal_reconciliation(request=req)

    assert res is expected_result
    ctl.universal_mapper_pipeline.execute.assert_called_once()
