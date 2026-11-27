"""Tests for BackendBridge ViewModel Adapter and Unified Event Bus (Ticket 06)."""

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

from core.infra.event_queue import (
    LogMessageEvent,
    OperationCompletedEvent,
    PipelineProgressEvent,
    StatusChangedEvent,
    WorkerEventQueue,
)
from ui.bridge import BackendBridge
from ui.state import AppState


def _make_dummy_bridge() -> BackendBridge:
    state = AppState()
    with patch.object(BackendBridge, "_init_backend"):
        bridge = BackendBridge(state)

    mock_app_ctl = MagicMock()
    mock_app_ctl.event_queue = WorkerEventQueue()
    mock_app_ctl.cancel_event = threading.Event()
    mock_app_ctl.check_db_integrity.return_value = (True, "OK")
    mock_app_ctl.submit_task = MagicMock(
        side_effect=lambda fn, *args, **kwargs: fn(*args, **kwargs)
    )

    bridge.app_ctl = mock_app_ctl
    bridge.cfg_ctl = MagicMock()
    bridge.db = MagicMock()
    bridge.alias_repo = MagicMock()

    bridge.state.cancel_event = mock_app_ctl.cancel_event
    mock_app_ctl.event_queue.subscribe(bridge._handle_worker_event)
    return bridge


def test_bridge_uses_authoritative_controller_event_bus() -> None:
    bridge = _make_dummy_bridge()

    assert bridge.event_queue is bridge.app_ctl.event_queue
    assert bridge.controller is bridge.app_ctl


def test_bridge_progress_event_updates_state() -> None:
    bridge = _make_dummy_bridge()

    event = PipelineProgressEvent(
        percentage=0.45,
        message="Reading statement chunk",
        current_file="chunk1.xlsx",
    )
    bridge.event_queue.publish(event)

    assert abs(bridge.state.progress_value - 0.45) < 1e-4
    assert bridge.state.status_message == "Reading statement chunk"
    assert bridge.state.current_file_info == "chunk1.xlsx"


def test_bridge_log_message_event_updates_state() -> None:
    bridge = _make_dummy_bridge()

    event = LogMessageEvent(level="INFO", message="Started pipeline processing")
    bridge.event_queue.publish(event)

    assert any("Started pipeline processing" in log for log in bridge.state.recent_logs)


def test_bridge_status_changed_event_updates_state() -> None:
    bridge = _make_dummy_bridge()

    event = StatusChangedEvent(
        is_busy=True,
        operation_name="AutoRecon",
        status_message="Matching transactions",
    )
    bridge.event_queue.publish(event)

    assert bridge.state.is_busy is True
    assert bridge.state.current_operation_name == "AutoRecon"
    assert bridge.state.status_message == "Matching transactions"


def test_bridge_operation_completed_event_updates_state() -> None:
    bridge = _make_dummy_bridge()
    out = Path("output/reconciliation.xlsx")

    event = OperationCompletedEvent(
        success=True,
        message="Reconciliation finished successfully",
        output_path=out,
    )
    bridge.event_queue.publish(event)

    assert bridge.state.is_busy is False
    assert bridge.state.status_message == "Reconciliation finished successfully"
    assert bridge.state.last_output_path == out


def test_bridge_cancel_wires_to_controller() -> None:
    bridge = _make_dummy_bridge()

    assert not bridge.app_ctl.cancel_event.is_set()
    bridge.state.is_busy = True
    bridge.request_cancel()

    assert bridge.app_ctl.cancel_event.is_set()
    bridge.app_ctl.cancel.assert_called_once()


def test_bridge_vacuum_delegates_to_controller_without_direct_sql() -> None:
    bridge = _make_dummy_bridge()

    bridge.vacuum_db()

    bridge.app_ctl.submit_task.assert_called_once()
    bridge.app_ctl.execute_vacuum.assert_called_once()


def test_bridge_check_db_integrity_delegates_to_controller() -> None:
    bridge = _make_dummy_bridge()

    ok, msg = bridge.check_db_integrity()

    assert ok is True
    assert msg == "OK"
    bridge.app_ctl.check_db_integrity.assert_called_once()
