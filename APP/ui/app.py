"""Main Application Layout and Lifecycle for Master-Report Modern UI."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, cast
import flet as ft

_APP_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _APP_DIR.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from ui.state import AppState
from ui.theme import AppTheme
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
from ui.views.diagnostics_view import build_diagnostics_view


class _LogStreamHandler(logging.Handler):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        self.state.append_log(msg)


def main(page: ft.Page) -> None:
    """Main Flet application layout and event loop."""
    from core import __version__

    page.title = f"Master-Report v{__version__} | Financial Consolidator"
    page.window.width = 1180
    page.window.height = 860
    page.window.min_width = 800
    page.window.min_height = 600
    page.padding = 0
    page.spacing = 0

    # Initialize State & Bridge
    state = AppState()
    AppTheme.apply_to_page(page, dark_mode=state.dark_mode)

    # Attach log handler to forward logs to live viewer
    log_handler = _LogStreamHandler(state)
    log_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    )
    logging.getLogger().addHandler(log_handler)

    # Toast notification callback (registered before bridge init to catch startup warnings)
    def _show_toast(message: str, level: str) -> None:
        bg = {
            "success": AppTheme.SUCCESS,
            "error": AppTheme.ERROR,
            "warning": AppTheme.WARNING,
        }.get(level, AppTheme.PRIMARY)
        snack = ft.SnackBar(
            content=ft.Text(message, color=ft.Colors.WHITE, weight=ft.FontWeight.W_500),
            bgcolor=bg,
            open=True,
        )
        page.show_dialog(snack)

    state.register_toast_handler(_show_toast)

    bridge = BackendBridge(state)
    page.on_close = lambda e: bridge.shutdown()
    page.on_disconnect = lambda e: bridge.shutdown()

    # Check for bootstrap integrity warnings
    integrity_warn = bridge.get_integrity_warning()
    if integrity_warn:
        state.show_toast(f"Предупреждение БД: {integrity_warn}", "warning")

    # Shortcuts Dialog
    def _show_shortcuts_dialog() -> None:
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
            if hasattr(page, "close"):
                page.close(dialog)
            else:
                setattr(dialog, "open", False)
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
                        ft.DataColumn(
                            label=cast(Any, ft.Text("Сочетание клавиш", weight=ft.FontWeight.BOLD))
                        ),
                        ft.DataColumn(
                            label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD))
                        ),
                    ],
                    rows=rows,
                ),
                width=520,
            ),
            actions=[
                ft.Button(
                    content="Понятно",
                    style=ft.ButtonStyle(color=ft.Colors.WHITE, bgcolor=AppTheme.PRIMARY),
                    on_click=_close_dialog,
                )
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.show_dialog(dialog)

    # Views Router
    content_area = ft.Container(padding=16, expand=True)

    def _render_active_view() -> ft.Control:
        idx = state.active_nav_index
        if idx == 0:
            view = build_consolidation_view(state, bridge, page)
        elif idx == 1:
            view = build_rsch_view(state, bridge, page)
        elif idx == 2:
            view = build_reconciliation_view(state, bridge, page)
        elif idx == 3:
            view = build_universal_mapper_view(page, state, bridge)
        elif idx == 4:
            view = build_employees_view(state, bridge, page)
        elif idx == 5:
            view = build_aliases_view(state, bridge, page)
        elif idx == 6:
            view = build_settings_view(state, bridge, page)
        elif idx == 7:
            view = build_diagnostics_view(state, bridge, page)
        else:
            view = ft.Text("Страница не найдена")

        return ft.Column(
            controls=[view],
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # Main Layout Containers
    header_container = ft.Container()
    sidebar_container = ft.Container()
    status_bar_container = ft.Container()

    def _on_toggle_theme() -> None:
        state.dark_mode = not state.dark_mode
        AppTheme.apply_to_page(page, dark_mode=state.dark_mode)
        state.notify()

    def _on_nav_change(index: int) -> None:
        state.active_nav_index = index
        state.notify()

    def _refresh_ui() -> None:
        header_container.content = build_header(
            state, _on_toggle_theme, on_show_shortcuts=_show_shortcuts_dialog
        )
        sidebar_container.content = build_sidebar(state, _on_nav_change)
        content_area.content = _render_active_view()
        status_bar_container.content = build_status_bar(
            state,
            on_cancel=lambda: state.request_cancel(),
            on_open_file=lambda p: bridge.open_file(p),
            on_open_folder=lambda p: bridge.open_folder(p),
        )
        page.update()

    state.add_listener(_refresh_ui)

    # Global Keyboard Shortcuts
    def _on_keyboard(e: ft.KeyboardEvent) -> None:
        key = getattr(e, "key", "")
        ctrl = getattr(e, "ctrl", False)

        if key == "Escape" and state.is_busy:
            state.request_cancel()
            return
        if key == "F1":
            _show_shortcuts_dialog()
            return
        if key == "F5" or (ctrl and key.lower() == "r"):
            bridge.refresh_network_and_employees()
            state.show_toast("Обновление файлов сотрудников и дисков...", "info")
            return
        if ctrl and key.lower() == "t":
            _on_toggle_theme()
            return
        if ctrl and key in "12345678":
            _on_nav_change(int(key) - 1)
            return
        if ctrl and key in ("Enter", "Numpad Enter") and not state.is_busy:
            if state.active_nav_index == 0:
                bridge.run_consolidation()
            elif state.active_nav_index == 1:
                bridge.run_rsch(state.rsch_sources)
            elif state.active_nav_index == 2:
                sugg_m, sugg_r = bridge.get_suggested_reconciliation_files()
                cfg = bridge.cfg_ctl.config if hasattr(bridge, "cfg_ctl") else {}
                paths_cfg = cfg.get("paths", {})
                m_path = sugg_m or Path(paths_cfg.get("master_file", "Master_Report.xlsx"))
                r_path = sugg_r or Path("output/РСЧ.xlsx")
                if m_path.exists() and r_path.exists():
                    out_p = Path("output") / f"Сверка_{state.target_date.strftime('%d.%m.%Y')}.xlsx"
                    bridge.run_reconciliation({"Общий": m_path}, r_path, out_p)
            elif state.active_nav_index == 3:
                if (
                    state.universal_file_a
                    and state.universal_file_b
                    and state.universal_map_amount_a
                    and state.universal_map_amount_b
                ):
                    from core.services.pipelines import TableSourceSpec

                    source_a = TableSourceSpec(
                        file_path=state.universal_file_a,
                        sheet_name=state.universal_sheet_a,
                        name_col=state.universal_map_name_a,
                        amt_col=state.universal_map_amount_a,
                        id_col=state.universal_map_id_a,
                        date_col=None,
                    )
                    source_b = TableSourceSpec(
                        file_path=state.universal_file_b,
                        sheet_name=state.universal_sheet_b,
                        name_col=state.universal_map_name_b,
                        amt_col=state.universal_map_amount_b,
                        id_col=state.universal_map_id_b,
                        date_col=None,
                    )
                    bridge.run_universal_reconciliation_task(
                        source_a=source_a,
                        source_b=source_b,
                        tolerance=state.universal_tolerance,
                    )

    page.on_keyboard_event = _on_keyboard

    # Initial Render
    _refresh_ui()

    page.add(
        ft.Column(
            controls=[
                header_container,
                ft.Row(
                    controls=[
                        sidebar_container,
                        ft.VerticalDivider(
                            width=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
                        ),
                        content_area,
                    ],
                    spacing=0,
                    expand=True,
                ),
                status_bar_container,
            ],
            spacing=0,
            expand=True,
        )
    )


if __name__ == "__main__":
    ft.run(main)
