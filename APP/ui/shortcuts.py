"""Global Keyboard Shortcuts, Help Dialog and View Router."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, cast
import flet as ft
from ui.bridge import BackendBridge
from ui.state import AppState
from ui.theme import AppTheme
from ui.views.aliases_view import build_aliases_view
from ui.views.consolidation_view import build_consolidation_view
from ui.views.diagnostics_view import build_diagnostics_view
from ui.views.employees_view import build_employees_view
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.rsch_view import build_rsch_view
from ui.views.settings_view import build_settings_view
from ui.views.universal_mapper_view import build_universal_mapper_view


def show_shortcuts_dialog(page: ft.Page) -> None:
    shortcuts_data = [
        ("Ctrl + 1..8", "Быстрое переключение между вкладками"),
        ("Ctrl + Enter", "Запуск формирования отчета на текущей вкладке"),
        ("Esc", "Отмена текущей длительной операции"),
        ("F5 / Ctrl + R", "Обновление файлов сотрудников и сетевых дисков"),
        ("Ctrl + T", "Переключение цветовой темы (Темная / Светлая)"),
        ("F1", "Открыть данную справку по горячим клавишам"),
    ]
    rows = [
        ft.DataRow(
            cells=[
                ft.DataCell(
                    ft.Container(
                        content=ft.Text(key, weight=ft.FontWeight.BOLD, color=AppTheme.PRIMARY),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                        border_radius=4,
                        bgcolor=ft.Colors.with_opacity(0.08, AppTheme.PRIMARY),
                    )
                ),
                ft.DataCell(ft.Text(desc, size=13)),
            ]
        )
        for key, desc in shortcuts_data
    ]

    def _close_dialog() -> None:
        page_close = getattr(page, "close", None)
        if hasattr(page, "pop_dialog"):
            page.pop_dialog()
        elif callable(page_close):
            page_close(dialog)
        else:
            dialog.open = False
            page.update()

    dialog: ft.AlertDialog = ft.AlertDialog(
        title=ft.Row(
            controls=[
                ft.Icon(ft.Icons.KEYBOARD, color=AppTheme.PRIMARY, size=22),
                ft.Text("Горячие клавиши Master-Report", weight=ft.FontWeight.BOLD),
            ],
            spacing=8,
        ),
        content=ft.Container(
            content=ft.DataTable(
                columns=[
                    ft.DataColumn(label=cast(Any, ft.Text("Сочетание клавиш", weight=ft.FontWeight.BOLD))),
                    ft.DataColumn(label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD))),
                ],
                rows=rows,
            ),
            width=520,
        ),
        actions=[
            ft.Button(
                content="Понятно",
                style=ft.ButtonStyle(color=ft.Colors.WHITE, bgcolor=AppTheme.PRIMARY),
                on_click=lambda e: _close_dialog(),
            )
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dialog)


def render_view_for_index(
    index: int,
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    builders = {
        0: lambda: build_consolidation_view(state, bridge, page),
        1: lambda: build_rsch_view(state, bridge, page),
        2: lambda: build_reconciliation_view(state, bridge, page),
        3: lambda: build_universal_mapper_view(page, state, bridge),
        4: lambda: build_employees_view(state, bridge, page),
        5: lambda: build_aliases_view(state, bridge, page),
        6: lambda: build_settings_view(state, bridge, page),
        7: lambda: build_diagnostics_view(state, bridge, page),
    }
    view = builders.get(index, lambda: ft.Text("Страница не найдена"))()
    return ft.Column(controls=[view], scroll=ft.ScrollMode.AUTO, expand=True)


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


def _trigger_universal_shortcut(state: AppState, bridge: BackendBridge) -> None:
    if not (
        state.universal_file_a
        and state.universal_file_b
        and state.universal_map_amount_a
        and state.universal_map_amount_b
    ):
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


def _trigger_enter_action(state: AppState, bridge: BackendBridge) -> None:
    idx = state.active_nav_index
    if idx == 0:
        bridge.run_consolidation()
    elif idx == 1:
        bridge.run_rsch(state.rsch_sources)
    elif idx == 2:
        _trigger_reconciliation_shortcut(state, bridge)
    elif idx == 3:
        _trigger_universal_shortcut(state, bridge)


def handle_global_keyboard(
    e: ft.KeyboardEvent,
    state: AppState,
    bridge: BackendBridge,
    on_toggle_theme: Callable[[], None],
    on_nav_change: Callable[[int], None],
    show_shortcuts_dialog_fn: Callable[[], None],
) -> None:
    key = getattr(e, "key", "")
    ctrl = getattr(e, "ctrl", False)

    if key == "Escape" and state.is_busy:
        bridge.request_cancel()
        return
    if key == "F1":
        show_shortcuts_dialog_fn()
        return
    if key == "F5" or (ctrl and key.lower() == "r"):
        bridge.refresh_network_and_employees()
        state.show_toast("Обновление файлов сотрудников и дисков...", "info")
        return
    if ctrl and key.lower() == "t":
        on_toggle_theme()
        return
    if ctrl and key in "12345678":
        on_nav_change(int(key) - 1)
        return
    if ctrl and key in ("Enter", "Numpad Enter") and not state.is_busy:
        _trigger_enter_action(state, bridge)
