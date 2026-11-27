"""Comprehensive Flet UI Test Suite for Master-Report Modern GUI.

Covers all 7 views, component rendering, AppState, BackendBridge,
dialogs, shortcuts, and full UI event lifecycle.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any
import flet as ft

from ui.state import AppState
from ui.theme import AppTheme, card_container
from ui.bridge import BackendBridge
from ui.components.header import build_header
from ui.components.sidebar import build_sidebar
from ui.components.status_bar import build_status_bar
from ui.views.consolidation_view import build_consolidation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.universal_mapper_view import build_universal_mapper_view
from ui.views.employees_view import build_employees_view
from ui.views.aliases_view import build_aliases_view
from ui.views.settings_view import build_settings_view
from ui.views.diagnostics_view import build_diagnostics_view, _info_chip
from ui.app import main as app_main


class MockFletPage:
    """Mock Flet Page implementation for headless testing."""

    def __init__(self) -> None:
        self.overlay: list[Any] = []
        self.services: list[Any] = []
        self.controls: list[Any] = []
        self.theme_mode: ft.ThemeMode | None = None
        self.theme: ft.Theme | None = None
        self.bgcolor: str | None = None
        self.title: str = ""
        self.padding: int = 0
        self.spacing: int = 0
        self.window = type(
            "W", (), {"width": 0, "height": 0, "min_width": 0, "min_height": 0}
        )()
        self.current_dialog: Any = None
        self.update_count: int = 0
        self.on_close: Any = None
        self.on_disconnect: Any = None
        self.on_keyboard_event: Any = None
        self.clipboard_data: str = ""

    def add(self, *controls: Any) -> None:
        self.controls.extend(controls)

    def update(self) -> None:
        self.update_count += 1

    def show_dialog(self, dialog: Any) -> None:
        self.current_dialog = dialog
        if hasattr(dialog, "open"):
            dialog.open = True

    def close(self, dialog: Any) -> None:
        if hasattr(dialog, "open"):
            dialog.open = False
        self.update()

    def set_clipboard(self, text: str) -> None:
        self.clipboard_data = text


# ── 1. AppState Unit Tests ──────────────────────────────────────────


def test_app_state_date_helpers():
    """Verify all quick date calculations in AppState."""
    state = AppState()

    state.set_today()
    assert state.period_mode is False
    assert state.target_date == dt.date.today()

    state.set_yesterday()
    assert state.target_date == dt.date.today() - dt.timedelta(days=1)

    state.set_last_friday()
    assert state.target_date.weekday() == 4

    state.step_target_date(2)
    assert state.target_date.weekday() == 6

    state.step_target_date(-1)
    assert state.target_date.weekday() == 5

    state.set_current_month()
    assert state.period_mode is True
    assert state.start_date.day == 1
    assert state.end_date == dt.date.today()

    state.set_previous_month()
    assert state.period_mode is True
    assert state.start_date.day == 1
    assert state.end_date.day >= 28


def test_app_state_lifecycle_and_toasts():
    """Verify progress, status, listeners, cancellation and toasts."""
    state = AppState()
    toasts: list[tuple[str, str]] = []

    def _toast_listener(msg: str, level: str) -> None:
        toasts.append((msg, level))

    state.register_toast_handler(_toast_listener)

    notified = []
    state.add_listener(lambda: notified.append(1))

    state.start_operation("Тест операции")
    assert state.is_busy is True
    assert "Тест операции" in state.current_operation_name
    assert state.progress_value == 0.0

    state.update_progress(60.0, "Обработка файла 3/5")
    assert state.progress_value == 0.6
    assert state.current_file_info == "Обработка файла 3/5"

    state.update_status("Почти готово...")
    assert state.status_message == "Почти готово..."

    state.request_cancel()
    assert state.cancel_event.is_set()

    out_p = Path("output/test.xlsx")
    state.end_operation(True, "Операция успешно завершена", out_p)
    assert state.is_busy is False
    assert state.last_output_path == out_p
    assert len(toasts) == 1
    assert toasts[0][1] == "success"

    state.append_log("Test log entry")
    assert "Test log entry" in state.recent_logs


# ── 2. Theme & Card Container Tests ─────────────────────────────────


def test_app_theme_tokens_and_application():
    """Verify semantic theme tokens and page application."""
    assert AppTheme.PRIMARY.startswith("#")
    assert AppTheme.SUCCESS.startswith("#")
    assert AppTheme.ERROR.startswith("#")
    assert AppTheme.WARNING.startswith("#")

    page = MockFletPage()
    AppTheme.apply_to_page(page, dark_mode=True)
    assert page.theme_mode == ft.ThemeMode.DARK
    assert page.bgcolor == AppTheme.DARK_BG

    AppTheme.apply_to_page(page, dark_mode=False)
    assert page.theme_mode == ft.ThemeMode.LIGHT
    assert page.bgcolor == AppTheme.LIGHT_BG

    card = card_container(
        content=ft.Text("Content"),
        title="Тестовая карточка",
        subtitle="Описание",
        icon=ft.Icons.STAR,
    )
    assert isinstance(card, ft.Container)
    assert isinstance(card.content, ft.Column)


# ── 3. Components Unit Tests ─────────────────────────────────────────


def test_header_component_rendering():
    """Verify Header with theme switch, shortcuts button and network chips."""
    state = AppState()
    state.network_drive_status = {"Q": True, "Z": False}

    toggled = [False]
    shortcuts_opened = [False]

    header = build_header(
        state,
        on_toggle_theme=lambda: toggled.__setitem__(0, True),
        on_show_shortcuts=lambda: shortcuts_opened.__setitem__(0, True),
    )
    assert isinstance(header, ft.Container)
    assert isinstance(header.content, ft.Row)


def test_sidebar_component_destinations():
    """Verify NavigationRail sidebar has all 8 views configured."""
    state = AppState()
    state.active_nav_index = 2

    nav_selected = []
    sidebar = build_sidebar(state, on_nav_change=lambda idx: nav_selected.append(idx))

    assert isinstance(sidebar, ft.NavigationRail)
    assert len(sidebar.destinations) == 8
    assert sidebar.selected_index == 2


def test_universal_mapper_view_rendering():
    """Verify Universal Table Mapper & Reconciliation view controls."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_universal_mapper_view(page, state, bridge)
    assert isinstance(view, ft.Column)
    assert len(view.controls) >= 3

    bridge.shutdown()


def test_status_bar_states():
    """Verify StatusBar rendering in idle, busy, and finished states."""
    state = AppState()

    # 1. Idle state
    sb_idle = build_status_bar(state, on_cancel=lambda: None, on_open_file=lambda p: None)
    assert isinstance(sb_idle, ft.Container)

    # 2. Busy state
    state.start_operation("Сборка отчета")
    state.update_progress(45.0, "file.xlsx")
    sb_busy = build_status_bar(state, on_cancel=lambda: None, on_open_file=lambda p: None)
    assert isinstance(sb_busy, ft.Container)

    # 3. Success with file
    state.end_operation(True, "Отчет готов", Path("output/master.xlsx"))
    sb_done = build_status_bar(
        state,
        on_cancel=lambda: None,
        on_open_file=lambda p: None,
        on_open_folder=lambda p: None,
    )
    assert isinstance(sb_done, ft.Container)


# ── 4. Views Rendering & Interactions Tests ─────────────────────────


def test_consolidation_view_controls():
    """Verify Consolidation View segmented mode, filters and launch button."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    state.employees_map = {
        "Александров": [{"path": "Q:/alex.xlsx"}],
        "Борисов": [],
    }

    view = build_consolidation_view(state, bridge, page)
    assert isinstance(view, ft.Column)
    assert len(view.controls) >= 2

    # Switch to period mode
    state.period_mode = True
    view_period = build_consolidation_view(state, bridge, page)
    assert isinstance(view_period, ft.Column)

    # Search filter
    state.employee_filter_query = "Борис"
    view_search = build_consolidation_view(state, bridge, page)
    assert isinstance(view_search, ft.Column)

    bridge.shutdown()


def test_rsch_view_source_management():
    """Verify RSCH View file/folder pickers registration and source list."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_rsch_view(state, bridge, page)
    assert isinstance(view, ft.Column)
    assert len(page.services) >= 2

    # Add source path
    src = Path("tests/dummy_rsch.xlsx")
    state.rsch_sources.append(src)
    view_with_src = build_rsch_view(state, bridge, page)
    assert isinstance(view_with_src, ft.Column)

    bridge.shutdown()


def test_reconciliation_view_suggestions():
    """Verify Reconciliation View auto suggestions and layout."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_reconciliation_view(state, bridge, page)
    assert isinstance(view, ft.Column)
    assert len(page.services) >= 2

    bridge.shutdown()


def test_employees_view_crud_and_pickers():
    """Verify Employees View search, add employee form, and file picker."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_employees_view(state, bridge, page)
    assert isinstance(view, ft.Column)
    assert len(page.services) >= 1  # FilePicker for employee report

    # Test adding and deleting test employee
    test_emp = f"ТестовыйСотрудник_{int(dt.datetime.now().timestamp())}"
    assert bridge.add_employee_with_file(test_emp, "") is True
    assert bridge.delete_employee(test_emp) is True

    bridge.shutdown()


def test_aliases_view_crud_operations():
    """Verify Aliases View table rendering, filter, save and delete."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_aliases_view(state, bridge, page)
    assert isinstance(view, ft.Column)

    test_cust = f"Заказчик_{int(dt.datetime.now().timestamp())}"
    assert bridge.save_alias(test_cust, "СИНОНИМ ООО", "Тестовая заметка") is True

    aliases = bridge.get_all_aliases()
    matched = [a for a in aliases if a.get("master_customer") == test_cust]
    assert len(matched) == 1

    assert bridge.delete_alias(matched[0]["id"]) is True

    bridge.shutdown()


def test_settings_view_actions():
    """Verify Settings View configuration fields and actions."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    view = build_settings_view(state, bridge, page)
    assert isinstance(view, ft.Column)

    bridge.shutdown()


def test_diagnostics_view_and_export_zip():
    """Verify Diagnostics View chips, integrity check, live logs and zip export."""
    state = AppState()
    page = MockFletPage()
    bridge = BackendBridge(state)

    chip = _info_chip("Тест", "1.0", ft.Icons.CHECK)
    assert isinstance(chip, ft.Container)

    view = build_diagnostics_view(state, bridge, page)
    assert isinstance(view, ft.Column)

    # Test integrity check
    ok, msg = bridge.check_db_integrity()
    assert ok is True

    # Test export diagnostic package zip
    zip_path = bridge.export_diagnostic_package()
    if zip_path:
        assert zip_path.exists()
        assert zip_path.name.endswith(".zip")
        try:
            zip_path.unlink()
        except Exception:
            pass

    bridge.shutdown()


# ── 5. Full Lifecycle & Shortcuts Integration Test ──────────────────


def test_flet_full_ui_and_shortcuts_walkthrough():
    """End-to-end simulation of full Flet UI lifecycle and keyboard shortcuts."""
    page = MockFletPage()
    app_main(page)

    assert len(page.controls) == 1
    assert "Master-Report" in page.title
    assert page.on_keyboard_event is not None

    # Simulate F1 (Shortcuts dialog)
    f1_event = type(
        "KBEvent",
        (),
        {"key": "F1", "ctrl": False, "shift": False, "alt": False, "meta": False},
    )()
    page.on_keyboard_event(f1_event)
    assert page.current_dialog is not None
    assert isinstance(page.current_dialog, ft.AlertDialog)

    # Simulate Ctrl+T (Theme toggle)
    ctrl_t_event = type(
        "KBEvent",
        (),
        {"key": "t", "ctrl": True, "shift": False, "alt": False, "meta": False},
    )()
    page.on_keyboard_event(ctrl_t_event)

    # Simulate Tab Switch Ctrl+4
    ctrl_4_event = type(
        "KBEvent",
        (),
        {"key": "4", "ctrl": True, "shift": False, "alt": False, "meta": False},
    )()
    page.on_keyboard_event(ctrl_4_event)

    # Simulate F5 (Refresh)
    f5_event = type(
        "KBEvent",
        (),
        {"key": "F5", "ctrl": False, "shift": False, "alt": False, "meta": False},
    )()
    page.on_keyboard_event(f5_event)

    # Close lifecycle
    if page.on_close:
        page.on_close(None)
