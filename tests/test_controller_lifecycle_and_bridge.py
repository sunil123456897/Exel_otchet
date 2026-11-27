"""Lifecycle, concurrency, progress scaling, and event-guard tests for AppController & Bridge."""

from __future__ import annotations

import datetime
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from core.app.maintenance import (
    ensure_alias_repo,
    format_date_arg,
    purge_old_sessions_safe,
    resolve_cached_employees_override,
    resolve_period_mode,
    run_consolidation_background_task,
)
from core.app_controller import AppController
from core.domain import IDataSource, IExporter, ILogicService, IPersistence, IValidator
from core.infra.config_controller import ConfigController
from core.infra.event_queue import OperationCompletedEvent
from core.services.auto_reconciliation_service import (
    ConsolidationRunError,
    run_auto_master_report,
)
from core.services.consolidation_engine import (
    ConsolidationEngine,
    ConsolidationRequest,
    ConsolidationResult,
)
from core.services.consolidation_export import resolve_employee_map
from core.services.rsch_engine import RschEngine
from ui.bridge import BackendBridge
from ui.state import AppState


class _StubPersistence(IPersistence):
    def __init__(self) -> None:
        self.wait_called = False
        self.closed = False
        self.force_calls: list[Any] = []
        self.raise_on_force = False

        class _ConnMgr:
            def __init__(self, owner: _StubPersistence) -> None:
                self._owner = owner

            def check_integrity(self, *args: Any, **kwargs: Any) -> tuple[bool, str]:
                self._owner.force_calls.append((args, kwargs))
                if self._owner.raise_on_force and "force" in kwargs:
                    raise TypeError("unexpected keyword argument 'force'")
                return True, "ok"

        self.connection_manager = _ConnMgr(self)

    def init_db(self) -> None:
        pass

    def save_session(self, session_id: str, metadata: dict[str, Any]) -> None:
        pass

    def save_file_metadata(self, session_id: str, files: list[dict[str, Any]]) -> list[int]:
        return []

    def save_staging_data(self, file_id: int, rows: list[dict[str, Any]]) -> None:
        pass

    def save_template_error(self, session_id: str, error_info: dict[str, Any]) -> None:
        pass

    def get_session_status(self, session_id: str) -> dict[str, Any]:
        return {}

    def update_file_status(self, file_id: int, status: str, error_message: str | None = None) -> None:
        pass

    def create_session(self, *a: Any, **kw: Any) -> Any:
        return "s1"

    def update_session_status(self, *a: Any, **kw: Any) -> None:
        pass

    def save_staging_rows(self, *a: Any, **kw: Any) -> None:
        pass

    def get_staging_rows(self, *a: Any, **kw: Any) -> list[dict[str, Any]]:
        return []

    def add_template_errors(self, *a: Any, **kw: Any) -> None:
        pass

    def get_template_errors(self, *a: Any, **kw: Any) -> list[dict[str, Any]]:
        return []

    def get_consolidated_data(self, *a: Any, **kw: Any) -> list[dict[str, Any]]:
        return []

    def wait_for_writes(self, timeout: float = 5.0) -> None:
        self.wait_called = True

    def close(self) -> None:
        self.closed = True


class _StubDataSource(IDataSource):
    def scan_directory(self, root_path: Path) -> list[dict[str, Any]]:
        return []

    def read_file(self, file_path: Path, strict_io: bool = False) -> list[dict[str, Any]]:
        return []

    def get_available_dates(
        self,
        file_path: Path,
        remote_mtime: float | None = None,
        remote_size: int | None = None,
        strict_io: bool = False,
    ) -> list[str]:
        return []


class _StubValidator(IValidator):
    def validate_row(self, row: dict[str, Any]) -> bool:
        return True

    def get_errors(self) -> list[str]:
        return []


class _StubLogic(ILogicService):
    def apply_financial_rules(self, rows: Any, **kw: Any) -> list[dict[str, Any]]:
        return list(rows or [])

    def consolidate(
        self,
        session_id: str,
        curator: str | None = None,
        curator_config: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []


class _StubExporter(IExporter):
    def write_report(self, *a: Any, **kw: Any) -> bool:
        return True


def _make_controller(tmp_path: Path) -> tuple[AppController, _StubPersistence]:
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("paths:\n  master_file: Master_Report.xlsx\n", encoding="utf-8")
    cfg = ConfigController(str(cfg_path))
    pers = _StubPersistence()
    ctl = AppController(
        cfg,
        _StubDataSource(),
        pers,
        _StubValidator(),
        _StubLogic(),
        _StubExporter(),
    )
    return ctl, pers


def test_controller_future_tracking_and_graceful_shutdown(tmp_path: Path) -> None:
    ctl, pers = _make_controller(tmp_path)
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def _worker() -> str:
        started.set()
        release.wait(timeout=2.0)
        finished.set()
        return "ok"

    fut = ctl.submit_task(_worker)
    assert started.wait(timeout=2.0)
    with ctl._lock:
        assert fut in ctl._active_futures

    release.set()
    assert fut.result(timeout=2.0) == "ok"
    # Done callback discards completed future cleanly.
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        with ctl._lock:
            if fut not in ctl._active_futures:
                break
        time.sleep(0.01)
    with ctl._lock:
        assert fut not in ctl._active_futures

    ctl.shutdown()
    assert pers.wait_called is True
    assert pers.closed is True


def test_consolidation_worker_exception_reports_failure_instead_of_hanging(tmp_path: Path) -> None:
    completed: list[tuple[bool, str, Path | None]] = []

    class _ExplodingEngine(ConsolidationEngine):
        def consolidate(self, *a: Any, **kw: Any) -> Any:
            raise RuntimeError("boom in worker")

    req = ConsolidationRequest(target_date="01.03.2026", output_path=tmp_path / "m.xlsx")
    run_consolidation_background_task(
        _ExplodingEngine(),
        req,
        threading.Event(),
        lambda _p: None,
        lambda ok, msg, p: completed.append((ok, msg, p)),
    )
    assert len(completed) == 1
    assert completed[0][0] is False
    assert "boom in worker" in completed[0][1]
    assert completed[0][2] is None


def test_check_db_integrity_force_with_typeerror_fallback(tmp_path: Path) -> None:
    ctl, pers = _make_controller(tmp_path)
    try:
        ok, msg = ctl.check_db_integrity()
        assert (ok, msg) == (True, "ok")
        assert pers.force_calls[-1] == ((), {"force": True})

        pers.raise_on_force = True
        ok2, msg2 = ctl.check_db_integrity()
        assert (ok2, msg2) == (True, "ok")
        assert pers.force_calls[-1] == ((), {})
    finally:
        ctl.shutdown()


def test_bridge_single_completion_guard_suppresses_duplicates() -> None:
    bridge = object.__new__(BackendBridge)
    bridge._op_lock = threading.Lock()
    bridge._op_active = False
    bridge._op_completed = False
    bridge.state = AppState()

    end_calls: list[tuple[bool, str, Path | None]] = []

    def _spy_end(success: bool, message: str = "", output_path: Path | None = None) -> None:
        end_calls.append((success, message, output_path))
        bridge.state.is_busy = False

    bridge.state.end_operation = _spy_end  # type: ignore[method-assign]

    bridge.begin_ui_operation("Консолидация")
    assert bridge.state.is_busy is True
    bridge.finish_ui_operation(True, "Готово 1")
    bridge.finish_ui_operation(True, "Дубль 2")
    bridge._handle_worker_event(OperationCompletedEvent(success=True, message="Событие шины"))
    assert len(end_calls) == 1
    assert end_calls[0][1] == "Готово 1"

    # Standalone finish on a bridge without active UI operation is still forwarded.
    standalone_bridge = object.__new__(BackendBridge)
    standalone_bridge._op_lock = threading.Lock()
    standalone_bridge._op_active = False
    standalone_bridge._op_completed = False
    standalone_bridge.state = AppState()
    standalone_calls: list[tuple[bool, str, Path | None]] = []
    standalone_bridge.state.end_operation = (  # type: ignore[method-assign]
        lambda success, message="", output_path=None: standalone_calls.append(
            (success, message, output_path)
        )
    )
    standalone_bridge.finish_ui_operation(False, "Авто-уведомление")
    assert standalone_calls == [(False, "Авто-уведомление", None)]


def test_progress_scaling_and_maintenance_helpers() -> None:
    c_calls: list[float] = []
    r_calls: list[float] = []
    ConsolidationEngine()._publish_progress(0.5, "half", on_progress=c_calls.append)
    ConsolidationEngine()._publish_progress(75.0, "three_quarters", on_progress=c_calls.append)
    RschEngine()._publish_progress(0.5, "half", on_progress=r_calls.append)
    RschEngine()._publish_progress(75.0, "three_quarters", on_progress=r_calls.append)
    assert c_calls == [50.0, 75.0]
    assert r_calls == [50.0, 75.0]

    assert format_date_arg(datetime.date(2026, 3, 5)) == "05.03.2026"
    assert resolve_period_mode("monthly", None, None) == "month"
    assert resolve_period_mode("daily", "01.03.2026", "31.03.2026") == "month"
    assert resolve_period_mode("all_dates", None, None) == "all_dates"
    assert resolve_period_mode("daily", None, None) == "day"

    with pytest.raises(RuntimeError, match="Алиасы не настроены"):
        ensure_alias_repo(None)

    class _ExplodingPurge:
        def purge_old_sessions(self, _days: int) -> None:
            raise OSError("locked")

    # Best-effort startup purge must swallow non-fatal DB errors cleanly.
    purge_old_sessions_safe(_ExplodingPurge(), max_age_days=14)


def test_general_consolidation_excludes_enabled_curator_employees(tmp_path: Path) -> None:
    employees = {
        "Олег Р": [{"path": "oleg.xlsx"}],
        "Борис Ж": [{"path": "boris.xlsx"}],
    }
    cfg: dict[str, Any] = {
        "curators": {"boris": {"enabled": True, "employees_key": "борис"}}
    }

    class _FakeDiscovery:
        def get_employees_map(self, *, allow_network_scan: bool = True) -> dict[str, Any]:
            return dict(employees)

    class _FakeCfgCtl:
        config = cfg

    # General report (curator_config=None) must exclude enabled curator employees.
    general_map = resolve_employee_map(None, _FakeDiscovery(), None, cfg)
    assert list(general_map.keys()) == ["Олег Р"]

    boris_map = resolve_employee_map(None, _FakeDiscovery(), cfg["curators"]["boris"], cfg)
    assert list(boris_map.keys()) == ["Борис Ж"]

    lock = threading.Lock()
    cached_general = resolve_cached_employees_override(
        lock=lock,
        has_cached_fn=lambda: True,
        clear_cache_fn=lambda: None,
        resolve_employees_fn=lambda _fresh: dict(employees),
        config_controller=_FakeCfgCtl(),
        curator=None,
        use_fresh_employees=False,
    )
    assert cached_general is not None
    assert list(cached_general.keys()) == ["Олег Р"]


def test_auto_reconciliation_empty_day_triggers_empty_curator_report(tmp_path: Path) -> None:
    ctl, _ = _make_controller(tmp_path)
    try:
        ctl.config_controller.config = {
            "curators": {"boris": {"enabled": True, "output_path": str(tmp_path / "boris.xlsx")}}
        }

        class _EmptyConsEngine(ConsolidationEngine):
            def consolidate(self, *a: Any, **kw: Any) -> ConsolidationResult:
                return ConsolidationResult(
                    success=False,
                    output_path=None,
                    total_rows=0,
                    unmapped_rows=0,
                    error="Нет данных для формирования отчета",
                )

        ctl.consolidation_engine = _EmptyConsEngine()
        with pytest.raises(ConsolidationRunError) as err_info:
            ctl._run_consolidation_blocking(
                target_date_str="24.08.2026",
                start_date_str=None,
                end_date_str=None,
                session_type="daily",
                curator="boris",
            )
        assert err_info.value.code == "empty_data"

        empty_calls: list[str | None] = []

        class _EmptyWriter:
            def write_empty_daily_report(
                self, output_path: Path, target_date: Any, curator: str | None = None, **_kw: Any
            ) -> bool:
                empty_calls.append(curator)
                return True

        out = run_auto_master_report(
            ctl._run_consolidation_blocking,
            ctl.config_controller,
            _EmptyWriter(),
            label="boris",
            curator="boris",
            date_suffix="24.08.2026",
            target_date=datetime.date(2026, 8, 24),
        )
        assert empty_calls == ["boris"]
        assert out.name == "boris.xlsx"
    finally:
        ctl.shutdown()
