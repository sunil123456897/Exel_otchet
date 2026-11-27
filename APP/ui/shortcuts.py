"""Global Keyboard Shortcuts, Help Dialog, and View Router."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.primitives import close_dialog
from ui.state import AppState
from ui.theme import AppTheme, hotkey_badge
from ui.views.aliases_view import build_aliases_view
from ui.views.consolidation_view import build_consolidation_view
from ui.views.diagnostics_view import build_diagnostics_view
from ui.views.employees_view import build_employees_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.settings_view import build_settings_view
from ui.views.universal_mapper_view import build_universal_mapper_view


def show_shortcuts_dialog(page: ft.Page) -> None:
    """Show the Swiss Terminal keyboard shortcut quick reference modal."""
    shortcuts_data = [
        ("Ctrl + K", "Палитра быстрых команд и переходов"),
        ("Ctrl + 1..8", "Быстрое переключение между вкладками"),
        ("Ctrl + Enter", "Запуск действия на текущей вкладке"),
        ("Alt + ← / →", "Сдвинуть выбранную дату на день назад / вперёд"),
        ("Esc", "Отмена текущей длительной операции"),
        ("F5 / Ctrl + R", "Обновление файлов сотрудников и сетевых дисков"),
        ("Ctrl + T", "Переключение цветовой темы (Тёмная / Светлая)"),
        ("F1", "Открыть данную справку по горячим клавишам"),
    ]
    rows = [
        ft.DataRow(
            cells=[
                ft.DataCell(hotkey_badge(key)),
                ft.DataCell(ft.Text(desc, size=13)),
            ]
        )
        for key, desc in shortcuts_data
    ]

    dialog: ft.AlertDialog = ft.AlertDialog(
        title=ft.Row(
            controls=[
                ft.Icon(ft.Icons.KEYBOARD, color=AppTheme.PRIMARY, size=20),
                ft.Text("Горячие клавиши Master-Report", weight=ft.FontWeight.BOLD, size=15),
            ],
            spacing=8,
        ),
        content=ft.Container(
            content=ft.DataTable(
                columns=[
                    ft.DataColumn(label=cast(Any, ft.Text("Сочетание", weight=ft.FontWeight.BOLD))),
                    ft.DataColumn(label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD))),
                ],
                rows=rows,
                heading_row_height=34,
                data_row_min_height=34,
                data_row_max_height=38,
            ),
            width=520,
        ),
        actions=[
            ft.Button(
                content="Закрыть",
                style=ft.ButtonStyle(
                    color=ft.Colors.WHITE,
                    bgcolor=AppTheme.PRIMARY,
                    shape=ft.RoundedRectangleBorder(radius=6),
                ),
                on_click=lambda _e: close_dialog(page, dialog),
            )
        ],
        actions_alignment=cast(Any, ft.MainAxisAlignment.END),
    )
    page.show_dialog(dialog)


def render_view_for_index(
    index: int,
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Instantiate the active workspace view directly without redundant outer scrolling."""
    builders: dict[int, Callable[[], ft.Control]] = {
        0: lambda: build_consolidation_view(state, bridge, page),
        1: lambda: build_rsch_view(state, bridge, page),
        2: lambda: build_reconciliation_view(state, bridge, page),
        3: lambda: build_universal_mapper_view(page, state, bridge),
        4: lambda: build_employees_view(state, bridge, page),
        5: lambda: build_aliases_view(state, bridge, page),
        6: lambda: build_settings_view(state, bridge, page),
        7: lambda: build_diagnostics_view(state, bridge, page),
    }
    builder = builders.get(index)
    if builder is None:
        return ft.Text("Страница не найдена")
    return builder()


def _trigger_reconciliation_shortcut(state: AppState, bridge: BackendBridge) -> None:
    sugg_m, sugg_r = bridge.get_suggested_reconciliation_files()
    cfg = bridge.cfg_ctl.config if hasattr(bridge, "cfg_ctl") else {}
    paths_cfg = cfg.get("paths", {})
    out_dir = bridge.app_root / "output"
    m_path = (
        state.reconciliation_master_path
        or sugg_m
        or Path(paths_cfg.get("master_file", "Master_Report.xlsx"))
    )
    r_path = state.reconciliation_rsch_path or sugg_r or (out_dir / "РСЧ.xlsx")
    if m_path.exists() and r_path.exists():
        out_p = out_dir / f"Сверка_{state.target_date.strftime('%d.%m.%Y')}.xlsx"
        bridge.run_reconciliation({"Общий": m_path}, r_path, out_p)
    else:
        state.show_toast("Укажите существующие файлы Master-Report и РСЧ для сверки", "warning")


def _trigger_universal_shortcut(state: AppState, bridge: BackendBridge) -> None:
    if not (
        state.universal_file_a
        and state.universal_file_b
        and state.universal_map_amount_a
        and state.universal_map_amount_b
    ):
        state.show_toast("Выберите Файл А, Файл Б и колонки сумм для запуска", "warning")
        return
    from core.services.pipelines import TableSourceSpec

    source_a = TableSourceSpec(
        file_path=state.universal_file_a,
        sheet_name=state.universal_sheet_a,
        name_col=state.universal_map_name_a,
        amt_col=state.universal_map_amount_a,
        id_col=state.universal_map_id_a,
        date_col=state.universal_map_date_a,
    )
    source_b = TableSourceSpec(
        file_path=state.universal_file_b,
        sheet_name=state.universal_sheet_b,
        name_col=state.universal_map_name_b,
        amt_col=state.universal_map_amount_b,
        id_col=state.universal_map_id_b,
        date_col=state.universal_map_date_b,
    )
    bridge.run_universal_reconciliation_task(
        source_a=source_a,
        source_b=source_b,
        tolerance=state.universal_tolerance,
    )


def trigger_active_tab_action(state: AppState, bridge: BackendBridge) -> None:
    """Execute the primary report/reconciliation action for the current tab safely."""
    if state.is_busy:
        return
    idx = state.active_nav_index
    if idx == 0:
        if state.period_mode and state.start_date > state.end_date:
            state.show_toast("Дата начала периода позже даты окончания", "warning")
            return
        bridge.run_consolidation()
    elif idx == 1:
        if not state.rsch_sources:
            state.show_toast("Добавьте хотя бы один файл выписки РСЧ", "warning")
            return
        bridge.run_rsch(state.rsch_sources)
    elif idx == 2:
        _trigger_reconciliation_shortcut(state, bridge)
    elif idx == 3:
        _trigger_universal_shortcut(state, bridge)


def _trigger_enter_action(state: AppState, bridge: BackendBridge) -> None:
    trigger_active_tab_action(state, bridge)


def _handle_ctrl_shortcut(
    key: str,
    state: AppState,
    bridge: BackendBridge,
    on_toggle_theme: Callable[[], None],
    on_nav_change: Callable[[int], None],
    on_open_palette: Optional[Callable[[], None]],
) -> bool:
    low = key.lower()
    if low == "r":
        bridge.refresh_network_and_employees()
        state.show_toast("Обновление файлов сотрудников и дисков...", "info")
        return True
    if low == "k" and on_open_palette is not None:
        on_open_palette()
        return True
    if low == "t":
        on_toggle_theme()
        return True
    if key in "12345678":
        on_nav_change(int(key) - 1)
        return True
    if key in ("Enter", "Numpad Enter") and not state.is_busy:
        _trigger_enter_action(state, bridge)
        return True
    return False


def handle_global_keyboard(
    e: ft.KeyboardEvent,
    state: AppState,
    bridge: BackendBridge,
    on_toggle_theme: Callable[[], None],
    on_nav_change: Callable[[int], None],
    show_shortcuts_dialog_fn: Callable[[], None],
    on_open_palette: Optional[Callable[[], None]] = None,
) -> None:
    """Process application-wide hotkeys without stealing normal input focus."""
    key = getattr(e, "key", "")
    ctrl = bool(getattr(e, "ctrl", False))
    alt = bool(getattr(e, "alt", False))

    if key == "Escape" and state.is_busy:
        bridge.request_cancel()
        return
    if key == "F1":
        show_shortcuts_dialog_fn()
        return
    if key == "F5":
        bridge.refresh_network_and_employees()
        state.show_toast("Обновление файлов сотрудников и дисков...", "info")
        return
    if ctrl:
        _handle_ctrl_shortcut(key, state, bridge, on_toggle_theme, on_nav_change, on_open_palette)
        return
    if alt and state.active_nav_index in (0, 1, 2):
        step_map = {"ArrowLeft": -1, "Arrow Left": -1, "Left": -1, "ArrowRight": 1, "Arrow Right": 1, "Right": 1}
        delta = step_map.get(key)
        if delta is not None:
            state.step_target_date(delta)
