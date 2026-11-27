"""Main Application Layout and Lifecycle for Master-Report Modern UI."""

from __future__ import annotations

import logging
import sys
import threading
from pathlib import Path
import flet as ft

_APP_DIR = Path(__file__).resolve().parents[1]
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from ui.bridge import BackendBridge
from ui.components.command_palette import show_command_palette
from ui.components.header import build_header
from ui.components.sidebar import build_sidebar
from ui.components.status_bar import build_status_bar
from ui.shortcuts import (
    handle_global_keyboard,
    render_view_for_index,
    show_shortcuts_dialog,
)
from ui.state import AppState
from ui.theme import AppTheme, _as_icon


class _LogStreamHandler(logging.Handler):
    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        self.state.append_log(msg)


def _setup_page(page: ft.Page) -> None:
    from core import __version__

    page.title = f"Master-Report v{__version__} | Финансовый терминал"
    page.window.width = 1260
    page.window.height = 880
    page.window.min_width = 860
    page.window.min_height = 620
    page.padding = 0
    page.spacing = 0


def _setup_logging_and_toasts(page: ft.Page, state: AppState) -> logging.Handler:
    log_handler = _LogStreamHandler(state)
    log_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    )
    logging.getLogger().addHandler(log_handler)

    toast_styles = {
        "success": (AppTheme.SUCCESS, ft.Icons.CHECK_CIRCLE_OUTLINE),
        "error": (AppTheme.ERROR, ft.Icons.ERROR_OUTLINE),
        "warning": (AppTheme.WARNING, ft.Icons.WARNING_AMBER_ROUNDED),
        "info": (AppTheme.PRIMARY, ft.Icons.INFO_OUTLINE),
    }

    def _show_toast(message: str, level: str) -> None:
        bg, icon_name = toast_styles.get(level, toast_styles["info"])
        snack = ft.SnackBar(
            content=ft.Row(
                controls=[
                    ft.Icon(_as_icon(icon_name), color=ft.Colors.WHITE, size=18),
                    ft.Text(
                        message,
                        color=ft.Colors.WHITE,
                        weight=ft.FontWeight.W_500,
                        size=13,
                        expand=True,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=bg,
            behavior=ft.SnackBarBehavior.FLOATING,
            duration=3200,
            shape=ft.RoundedRectangleBorder(radius=8),
            open=True,
        )
        page.show_dialog(snack)

    state.register_toast_handler(_show_toast)
    return log_handler


def _is_rail_extended(page: ft.Page, event: object = None) -> bool:
    ev_w = getattr(event, "width", None)
    page_w = getattr(page, "width", None)
    win_w = getattr(getattr(page, "window", None), "width", None)
    effective_w = ev_w or page_w or win_w or 1260
    return float(effective_w) >= 980


def _with_scrollbar_gutter(view: ft.Control) -> ft.Control:
    """Keep the vertical scrollbar in a dedicated 14px right gutter clear of card borders."""
    if isinstance(view, ft.Column) and view.scroll is not None:
        inner = ft.Column(
            controls=list(view.controls),
            spacing=view.spacing,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        view.controls = [ft.Container(content=inner, padding=ft.Padding.only(right=14))]
    return view


def main(page: ft.Page) -> None:
    """Main Flet application layout and event loop."""
    _setup_page(page)

    state = AppState()
    AppTheme.apply_to_page(page, dark_mode=state.dark_mode)
    page.update()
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

    content_area = ft.Container(
        padding=ft.Padding.only(left=28, right=14, top=20, bottom=20),
        expand=True,
    )
    header_container = ft.Container()
    sidebar_container = ft.Container()
    divider_bar = ft.VerticalDivider(width=1, color=AppTheme.divider(state.dark_mode))
    status_bar_container = ft.Container()
    refresh_lock = threading.RLock()

    def _on_toggle_theme() -> None:
        state.dark_mode = not state.dark_mode
        AppTheme.apply_to_page(page, dark_mode=state.dark_mode)
        divider_bar.color = AppTheme.divider(state.dark_mode)
        page.update()
        state.notify()

    def _on_nav_change(index: int) -> None:
        state.active_nav_index = index
        state.notify()

    def _on_open_palette() -> None:
        show_command_palette(
            page,
            state,
            bridge,
            _on_nav_change,
            _on_toggle_theme,
            lambda: show_shortcuts_dialog(page),
        )

    def _refresh_ui() -> None:
        with refresh_lock:
            if state.active_nav_index != 7:
                state.set_log_listener(None)
            header_container.content = build_header(
                state,
                _on_toggle_theme,
                on_show_shortcuts=lambda: show_shortcuts_dialog(page),
                on_open_palette=_on_open_palette,
            )
            sidebar_container.content = build_sidebar(
                state, _on_nav_change, extended=_is_rail_extended(page)
            )
            content_area.content = _with_scrollbar_gutter(
                render_view_for_index(state.active_nav_index, state, bridge, page)
            )
            status_bar_container.content = build_status_bar(
                state,
                on_cancel=bridge.request_cancel,
                on_open_file=bridge.open_file,
                on_open_folder=bridge.open_folder,
            )
            page.update()

    def _on_resize(e: object = None) -> None:
        sidebar_container.content = build_sidebar(
            state, _on_nav_change, extended=_is_rail_extended(page, e)
        )
        page.update()

    state.add_listener(_refresh_ui)
    page.on_resize = _on_resize

    page.on_keyboard_event = lambda e: handle_global_keyboard(
        e,
        state,
        bridge,
        _on_toggle_theme,
        _on_nav_change,
        lambda: show_shortcuts_dialog(page),
        _on_open_palette,
    )

    page.add(
        ft.Column(
            controls=[
                header_container,
                ft.Row(
                    controls=[sidebar_container, divider_bar, content_area],
                    spacing=0,
                    expand=True,
                ),
                status_bar_container,
            ],
            spacing=0,
            expand=True,
        )
    )
    _refresh_ui()


if __name__ == "__main__":
    ft.run(main)
