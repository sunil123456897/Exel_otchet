"""Main Application Layout and Lifecycle for Master-Report Modern UI."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path
import flet as ft

_APP_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _APP_DIR.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from ui.bridge import BackendBridge
from ui.components.header import build_header
from ui.components.sidebar import build_sidebar
from ui.components.status_bar import build_status_bar
from ui.shortcuts import (
    handle_global_keyboard,
    render_view_for_index,
    show_shortcuts_dialog,
)
from ui.state import AppState
from ui.theme import AppTheme


class _LogStreamHandler(logging.Handler):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        self.state.append_log(msg)


def _setup_page(page: ft.Page) -> None:
    from core import __version__

    page.title = f"Master-Report v{__version__} | Financial Consolidator"
    page.window.width = 1180
    page.window.height = 860
    page.window.min_width = 800
    page.window.min_height = 600
    page.padding = 0
    page.spacing = 0


def _setup_logging_and_toasts(page: ft.Page, state: AppState) -> logging.Handler:
    log_handler = _LogStreamHandler(state)
    log_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    )
    logging.getLogger().addHandler(log_handler)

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
    return log_handler


def main(page: ft.Page) -> None:
    """Main Flet application layout and event loop."""
    _setup_page(page)

    state = AppState()
    AppTheme.apply_to_page(page, dark_mode=state.dark_mode)
    log_handler = _setup_logging_and_toasts(page, state)

    bridge = BackendBridge(state)
    shutdown_lock = threading.Lock()
    shutdown_done = False

    def _on_shutdown(_e: object = None) -> None:
        nonlocal shutdown_done
        with shutdown_lock:
            if shutdown_done:
                return
            shutdown_done = True
        logging.getLogger().removeHandler(log_handler)
        state.set_log_listener(None)
        bridge.shutdown()

    page.on_close = _on_shutdown
    page.on_disconnect = _on_shutdown

    integrity_warn = bridge.get_integrity_warning()
    if integrity_warn:
        state.show_toast(f"Предупреждение БД: {integrity_warn}", "warning")

    content_area = ft.Container(padding=16, expand=True)
    header_container = ft.Container()
    sidebar_container = ft.Container()
    status_bar_container = ft.Container()
    refresh_lock = threading.RLock()

    def _on_toggle_theme() -> None:
        state.dark_mode = not state.dark_mode
        AppTheme.apply_to_page(page, dark_mode=state.dark_mode)
        state.notify()

    def _on_nav_change(index: int) -> None:
        state.active_nav_index = index
        state.notify()

    def _refresh_ui() -> None:
        with refresh_lock:
            if state.active_nav_index != 7:
                state.set_log_listener(None)
            header_container.content = build_header(
                state, _on_toggle_theme, on_show_shortcuts=lambda: show_shortcuts_dialog(page)
            )
            sidebar_container.content = build_sidebar(state, _on_nav_change)
            content_area.content = render_view_for_index(state.active_nav_index, state, bridge, page)
            status_bar_container.content = build_status_bar(
                state,
                on_cancel=lambda: bridge.request_cancel(),
                on_open_file=lambda p: bridge.open_file(p),
                on_open_folder=lambda p: bridge.open_folder(p),
            )
            page.update()

    state.add_listener(_refresh_ui)

    page.on_keyboard_event = lambda e: handle_global_keyboard(
        e,
        state,
        bridge,
        _on_toggle_theme,
        _on_nav_change,
        lambda: show_shortcuts_dialog(page),
    )

    _refresh_ui()

    page.add(
        ft.Column(
            controls=[
                header_container,
                ft.Row(
                    controls=[
                        sidebar_container,
                        ft.VerticalDivider(width=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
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
