"""Integration and UI unit tests for Master-Report Flet modern GUI."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
import flet as ft

from ui.state import AppState
from ui.theme import AppTheme, card_container
from ui.components.header import build_header
from ui.components.sidebar import build_sidebar
from ui.components.status_bar import build_status_bar
from ui.views.consolidation_view import build_consolidation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.employees_view import build_employees_view
from ui.views.aliases_view import build_aliases_view
from ui.views.settings_view import build_settings_view
from ui.views.diagnostics_view import build_diagnostics_view
from ui.app import main as app_main


class DummyBridge:
    """Mock bridge for UI integration testing."""

    def __init__(self, state: AppState):
        self.state = state
        self._aliases = [
            {
                "id": 1,
                "master_customer": "ООО Ромашка",
                "rsch_customer": "РОМАШКА ООО",
                "notes": "Тест",
            },
            {
                "id": 2,
                "master_customer": "ИП Иванов",
                "rsch_customer": "ИВАНОВ ИП",
                "notes": "Иван",
            },
        ]
        self.consolidation_called = False
        self.rsch_called = False
        self.reconciliation_called = False

    def refresh_network_and_employees(self) -> None:
        self.state.network_drive_status = {"Q": True, "Z": False}
        self.state.employees_map = {
            "Иванов Иван": [{"path": "Q:/Reports/ivan.xlsx", "size": 1024}],
            "Петров Петр": [],
        }
        self.state.notify()

    def run_consolidation(self) -> None:
        self.consolidation_called = True
        self.state.is_busy = True
        self.state.status_message = "Тестовая сборка..."
        self.state.notify()

    def run_rsch(self, sources: list[Path]) -> None:
        self.rsch_called = True
        self.state.is_busy = True
        self.state.status_message = "Сборка РСЧ..."
        self.state.notify()

    def run_reconciliation(
        self, master_paths: dict[str, Path], rsch_path: Path, out_path: Path
    ) -> None:
        self.reconciliation_called = True
        self.state.is_busy = True
        self.state.status_message = "Сверка..."
        self.state.notify()

    def get_all_aliases(self) -> list[dict]:
        return list(self._aliases)

    def save_alias(self, master: str, rsch: str, notes: str) -> bool:
        self._aliases.append(
            {
                "id": len(self._aliases) + 1,
                "master_customer": master,
                "rsch_customer": rsch,
                "notes": notes,
            }
        )
        self.state.show_toast(f"Синоним сохранен: {master} -> {rsch}", "success")
        return True

    def delete_alias(self, alias_id: int) -> bool:
        self._aliases = [a for a in self._aliases if a.get("id") != alias_id]
        self.state.show_toast(f"Синоним #{alias_id} удален", "info")
        return True

    def check_db_integrity(self) -> tuple[bool, str]:
        return True, "ok"

    def vacuum_db(self) -> None:
        self.state.show_toast("База оптимизирована", "success")

    def open_file(self, path: Path) -> None:
        pass

    def open_folder(self, path: Path | str) -> None:
        pass

    def get_suggested_reconciliation_files(self) -> tuple[Path | None, Path | None]:
        return Path("output/master.xlsx"), Path("output/rsch.xlsx")

    def get_paths_config(self) -> dict:
        return {"master_file": "Master_Report.xlsx", "output_dir": "output"}

    def get_network_config(self) -> dict:
        return {"drive_letters": ["Q", "Z"]}

    def get_backup_config(self) -> dict:
        return {"excel_keep": 10}

    def save_app_settings(
        self,
        master_file: str | None = None,
        output_dir: str | None = None,
        backup_keep: int | None = None,
        drive_letters: list[str] | None = None,
    ) -> bool:
        return True


class MockPage:
    """Mock Flet Page for comprehensive headless testing."""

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
        self.updated = False
        self.snack_bar = None

    def add(self, *controls):
        self.controls.extend(controls)

    def update(self):
        self.updated = True

    def run_task(self, coro_func, *args):
        pass


def test_flet_state_lifecycle():
    """Verify AppState properties, notifications and mutations."""
    state = AppState()
    assert state.is_busy is False
    assert state.progress_value == 0.0
    assert state.period_mode is False
    assert state.selected_curator == "all"

    notified = [False]

    def on_change():
        notified[0] = True

    state.add_listener(on_change)

    # 1. Date mutations
    state.target_date = dt.date(2026, 8, 1)
    state.notify()
    assert notified[0] is True
    assert state.target_date == dt.date(2026, 8, 1)

    # 2. Busy & Progress
    state.is_busy = True
    state.progress_value = 0.5
    state.status_message = "Обработка..."
    state.current_file_info = "file1.xlsx"
    state.notify()

    assert state.is_busy is True
    assert state.progress_value == 0.5
    assert state.status_message == "Обработка..."

    # 3. Completion
    state.end_operation(True, "Отчет успешно собран", output_path=Path("output/result.xlsx"))
    assert state.is_busy is False
    assert state.progress_value == 1.0
    assert state.last_output_path == Path("output/result.xlsx")

    # 4. Logs appending
    state.append_log("Log message 1")
    assert "Log message 1" in state.recent_logs


def test_theme_and_card_container():
    """Verify AppTheme colors, theme application and card wrapper."""
    assert AppTheme.PRIMARY == "#3b82f6"
    assert AppTheme.SUCCESS == "#10b981"
    assert AppTheme.ERROR == "#f43f5e"

    page = MockPage()
    AppTheme.apply_to_page(page, dark_mode=True)
    assert page.theme_mode == ft.ThemeMode.DARK
    assert page.theme is not None
    assert page.theme.color_scheme.surface_container == AppTheme.DARK_SURFACE_VARIANT

    AppTheme.apply_to_page(page, dark_mode=False)
    assert page.theme_mode == ft.ThemeMode.LIGHT
    assert page.theme is not None

    card = card_container(
        content=ft.Text("Hello"),
        title="Заголовок",
        subtitle="Подзаголовок",
        icon=ft.Icons.INFO_OUTLINE,
    )
    assert isinstance(card, ft.Container)
    assert isinstance(card.content, ft.Column)


def test_flet_views_rendering_and_interaction():
    """Verify all Flet views render and interact without errors."""
    state = AppState()
    bridge = DummyBridge(state)
    bridge.refresh_network_and_employees()
    page = MockPage()

    # 1. Header
    header = build_header(state, lambda: None)
    assert isinstance(header, ft.Container)

    # 2. Sidebar
    sidebar = build_sidebar(state, lambda idx: None)
    assert isinstance(sidebar, ft.NavigationRail)
    assert len(sidebar.destinations) == 8

    # 3. Status bar
    status_bar = build_status_bar(state, lambda: None, lambda p: None)
    assert isinstance(status_bar, ft.Container)

    # 4. Consolidation View
    v_cons = build_consolidation_view(state, bridge, page)
    assert isinstance(v_cons, ft.Column)
    assert len(v_cons.controls) >= 2

    # 5. RSCH View (Verifying FilePicker registered in services, not overlay)
    v_rsch = build_rsch_view(state, bridge, page)
    assert isinstance(v_rsch, ft.Column)
    assert len(page.overlay) == 0  # No Unknown control: FilePicker in overlay
    assert len(page.services) >= 2  # Services contains file_picker & folder_picker
    for svc in page.services:
        assert isinstance(svc, ft.FilePicker)

    # 6. Reconciliation View
    v_reconcile = build_reconciliation_view(state, bridge, page)
    assert isinstance(v_reconcile, ft.Column)

    # 7. Employees View
    v_emp = build_employees_view(state, bridge, page)
    assert isinstance(v_emp, ft.Column)

    # 8. Aliases View & CRUD
    v_alias = build_aliases_view(state, bridge, page)
    assert isinstance(v_alias, ft.Column)

    # Test saving alias
    assert bridge.save_alias("Новый Заказчик", "НОВЫЙ ЗАКАЗЧИК ООО", "Примечание") is True
    assert len(bridge.get_all_aliases()) == 3
    assert bridge.delete_alias(3) is True
    assert len(bridge.get_all_aliases()) == 2

    # 9. Settings View
    v_sett = build_settings_view(state, bridge, page)
    assert isinstance(v_sett, ft.Column)

    # 10. Diagnostics View
    v_diag = build_diagnostics_view(state, bridge, page)
    assert isinstance(v_diag, ft.Column)


def test_full_app_main_lifecycle():
    """Verify that main.py full lifecycle mounts and navigates through all views."""
    page = MockPage()

    # Run the full application entrypoint with mock page
    app_main(page)

    assert len(page.controls) > 0
    assert "Master-Report" in page.title
    assert page.updated is True
    assert len(page.overlay) == 0  # Zero unknown controls in overlay
