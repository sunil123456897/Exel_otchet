"""End-to-end automated UI test for Master-Report Flet application with rich UX."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from unittest.mock import MagicMock
import flet as ft

from ui.state import AppState
from ui.bridge import BackendBridge
from ui.components.header import build_header
from ui.components.status_bar import build_status_bar
from ui.views.consolidation_view import build_consolidation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.universal_mapper_view import build_universal_mapper_view
from ui.views.employees_view import build_employees_view
from ui.views.aliases_view import build_aliases_view
from ui.views.settings_view import build_settings_view
from ui.views.diagnostics_view import build_diagnostics_view
from ui.app import main as app_main


class E2EPage:
    """Mock Flet Page for comprehensive UI lifecycle testing."""

    def __init__(self):
        self.overlay = []
        self.services = []
        self.controls = []
        self.theme_mode = None
        self.theme = None
        self.bgcolor = None
        self.title = ""
        self.padding = 0
        self.spacing = 0

        class _Window:
            def __init__(self):
                self.width = 0
                self.height = 0
                self.min_width = 0
                self.min_height = 0

        self.window = _Window()
        self.current_dialog = None
        self.update_count = 0
        self.on_close = None
        self.on_disconnect = None
        self.on_keyboard_event = None
        self.clipboard_data = ""

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        self.update_count += 1

    def run_task(self, coro_func, *args):
        pass

    def show_dialog(self, dialog):
        self.current_dialog = dialog
        if hasattr(dialog, "open"):
            dialog.open = True

    def set_clipboard(self, text: str):
        self.clipboard_data = text


def test_e2e_all_views_and_rich_ux_actions():
    """Simulate complete user interaction session covering all 7 views and UX tools."""
    page = E2EPage()
    app_main(page)

    # 1. Verify clean initialization
    assert len(page.controls) == 1  # Root column container
    assert len(page.overlay) == 0  # No misplaced services in overlay
    assert page.update_count > 0
    assert page.on_close is not None
    assert page.on_keyboard_event is not None

    state = AppState()
    bridge = BackendBridge(state)

    # Test Quick Date Helpers
    state.set_today()
    assert state.target_date == dt.date.today()
    state.set_yesterday()
    assert state.target_date == dt.date.today() - dt.timedelta(days=1)
    state.set_last_friday()
    assert state.target_date.weekday() == 4  # Friday
    state.step_target_date(1)
    assert state.target_date.weekday() == 5  # Saturday
    state.set_current_month()
    assert state.period_mode is True
    assert state.start_date.day == 1

    # 2. View 0: Consolidation View Interactions
    v_cons = build_consolidation_view(state, bridge, page)
    assert isinstance(v_cons, ft.Column)

    # Mode switch
    state.period_mode = True
    state.notify()
    assert state.period_mode is True

    # Curator selection
    state.selected_curator = "boris"
    state.notify()
    assert state.selected_curator == "boris"

    # Employee filtering
    state.employees_map = {
        "Иванов И.И.": [{"path": "Q:/files/ivanov.xlsx"}],
        "Петров П.П.": [],
    }
    state.employee_filter_query = "Иванов"
    v_cons_filtered = build_consolidation_view(state, bridge, page)
    assert isinstance(v_cons_filtered, ft.Column)

    state.filter_missing_files_only = True
    v_cons_missing = build_consolidation_view(state, bridge, page)
    assert isinstance(v_cons_missing, ft.Column)

    # 3. View 1: RSCH View Interactions
    v_rsch = build_rsch_view(state, bridge, page)
    assert isinstance(v_rsch, ft.Column)
    assert len(page.services) >= 2
    dummy_file = Path("tests/dummy_report.xlsx")
    state.rsch_sources.append(dummy_file)
    state.notify()
    assert dummy_file in state.rsch_sources
    state.rsch_sources.clear()
    state.notify()
    assert len(state.rsch_sources) == 0

    # 4. View 2: Reconciliation View Interactions & Suggestions
    sugg_m, sugg_r = bridge.get_suggested_reconciliation_files()
    v_reconcile = build_reconciliation_view(state, bridge, page)
    assert isinstance(v_reconcile, ft.Column)
    assert len(page.services) >= 2

    # 5. View 3: Universal Table Mapper & Reconciliation
    v_uni = build_universal_mapper_view(page, state, bridge)
    assert isinstance(v_uni, ft.Column)

    # 6. View 4: Employees View
    v_emp = build_employees_view(state, bridge, page)
    assert isinstance(v_emp, ft.Column)

    # 6. View 4: Aliases View CRUD
    v_alias = build_aliases_view(state, bridge, page)
    assert isinstance(v_alias, ft.Column)
    test_alias_name = f"Тест_{dt.datetime.now().timestamp()}"
    bridge.save_alias(test_alias_name, "ТЕСТ ООО", "Auto test")
    all_aliases = bridge.get_all_aliases()
    created = [a for a in all_aliases if a.get("master_customer") == test_alias_name]
    assert len(created) == 1
    # Delete test alias
    bridge.delete_alias(created[0]["id"])

    # 7. View 5: Settings View
    v_sett = build_settings_view(state, bridge, page)
    assert isinstance(v_sett, ft.Column)

    # 8. View 6: Diagnostics View & Clipboard
    state.recent_logs.append("Test diagnostic log line")
    v_diag = build_diagnostics_view(state, bridge, page)
    assert isinstance(v_diag, ft.Column)
    ok, msg = bridge.check_db_integrity()
    assert ok is True

    # 9. Test Header Theme Toggle
    header = build_header(state, lambda: None)
    assert isinstance(header, ft.Container)

    # 10. Test Status Bar operations & Recent Outputs
    status_bar = build_status_bar(
        state,
        on_cancel=lambda: None,
        on_open_file=lambda p: None,
        on_open_folder=lambda p: None,
    )
    assert isinstance(status_bar, ft.Container)
    state.start_operation("Тестовая операция")
    assert state.is_busy is True
    state.update_progress(50, "Файл 1/2")
    assert state.progress_value == 0.5
    test_out_path = Path("output/test_report.xlsx")
    state.end_operation(True, "Операция завершена", test_out_path)
    assert state.is_busy is False
    assert len(state.recent_outputs) >= 1
    assert state.recent_outputs[0]["filename"] == "test_report.xlsx"

    # 11. Test Global Keyboard Shortcuts Handler
    mock_kb_event = type(
        "MockKB", (), {"key": "F5", "ctrl": False, "shift": False, "alt": False, "meta": False}
    )()
    page.on_keyboard_event(mock_kb_event)

    mock_kb_tab = type(
        "MockKB", (), {"key": "3", "ctrl": True, "shift": False, "alt": False, "meta": False}
    )()
    page.on_keyboard_event(mock_kb_tab)

    mock_kb_theme = type(
        "MockKB", (), {"key": "t", "ctrl": True, "shift": False, "alt": False, "meta": False}
    )()
    page.on_keyboard_event(mock_kb_theme)

    # 12. Graceful shutdown
    bridge.shutdown()


def test_bridge_run_consolidation_and_rsch_dispatch():
    """Verify backend bridge dispatch for consolidation, rsch, and reconciliation."""
    state = AppState()
    bridge = BackendBridge(state)

    # Mock app_ctl methods
    bridge.app_ctl.run_consolidation = MagicMock(
        side_effect=lambda selected_date, on_progress, on_complete, **kwargs: (
            on_progress(50.0),
            on_complete(True, "Сводный отчет сформирован", Path("output/master.xlsx")),
        )
    )
    bridge.app_ctl.run_rsch_report = MagicMock(
        side_effect=lambda source_paths, output_path, selected_date, on_complete, **kwargs: (
            on_complete(True, "РСЧ сформирован", output_path)
        )
    )
    bridge.app_ctl.run_reconciliation_report = MagicMock(
        side_effect=lambda master_paths,
        rsch_path,
        output_path,
        selected_date,
        on_complete,
        **kwargs: (on_complete(True, "Сверка завершена", output_path))
    )

    # Test run_consolidation (single day)
    state.period_mode = False
    state.target_date = dt.date(2026, 8, 14)
    bridge.run_consolidation()

    # Wait briefly for daemon thread execution
    import time

    time.sleep(0.1)

    assert state.is_busy is False
    assert state.progress_value == 1.0
    assert state.last_output_path == Path("output/master.xlsx")
    assert "сформирован" in state.status_message

    # Test run_rsch
    src_file = Path("tests/sample.xlsx")
    bridge.run_rsch([src_file])
    time.sleep(0.1)

    assert state.is_busy is False
    assert "РСЧ" in state.status_message

    # Test run_reconciliation
    bridge.run_reconciliation(
        {"Общий": Path("output/master.xlsx")},
        Path("output/rsch.xlsx"),
        Path("output/reconciliation.xlsx"),
    )
    time.sleep(0.1)

    assert state.is_busy is False
    assert "Сверка" in state.status_message

    bridge.shutdown()
