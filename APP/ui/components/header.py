"""Top Application Header Component - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Callable, Optional
import flet as ft
from ui.components.sidebar import NAV_SECTIONS
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, hotkey_badge


def _build_drive_chip(drive: str, is_online: bool, dark_mode: bool) -> ft.Container:
    dot_color = AppTheme.SUCCESS if is_online else AppTheme.muted(dark_mode)
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Container(
                    width=6,
                    height=6,
                    border_radius=3,
                    bgcolor=dot_color,
                ),
                ft.Text(
                    f"{drive}:",
                    size=12,
                    font_family=MONO_FONT,
                    weight=ft.FontWeight.W_600 if is_online else ft.FontWeight.W_400,
                    color=AppTheme.text(dark_mode) if is_online else AppTheme.muted(dark_mode),
                ),
            ],
            spacing=5,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=4, vertical=2),
        tooltip=f"Сетевой диск {drive}: {'Доступен' if is_online else 'Не подключен'}",
    )


def build_header(
    state: AppState,
    on_toggle_theme: Callable[[], None],
    on_show_shortcuts: Optional[Callable[[], None]] = None,
    version: Optional[str] = None,
    on_open_palette: Optional[Callable[[], None]] = None,
) -> ft.Container:
    """Build the calm 52px Swiss Financial Terminal top bar."""
    if version is None:
        from core import __version__

        version = __version__

    section_name = (
        NAV_SECTIONS[state.active_nav_index]
        if 0 <= state.active_nav_index < len(NAV_SECTIONS)
        else ""
    )

    network_chips: list[ft.Control] = [
        _build_drive_chip(drive, is_online, state.dark_mode)
        for drive, is_online in state.network_drive_status.items()
    ]

    right_controls: list[ft.Control] = []
    if state.is_busy:
        right_controls.append(
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.ProgressRing(width=12, height=12, stroke_width=2, color=AppTheme.PRIMARY),
                        ft.Text(
                            "Выполняется...",
                            size=11,
                            weight=ft.FontWeight.W_600,
                            color=AppTheme.PRIMARY,
                        ),
                    ],
                    spacing=6,
                    tight=True,
                ),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                border_radius=6,
                bgcolor=ft.Colors.with_opacity(0.10, AppTheme.PRIMARY),
            )
        )

    if on_open_palette is not None:
        right_controls.append(
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.SEARCH, size=14, color=AppTheme.muted(state.dark_mode)),
                        ft.Text("Команды", size=11, color=AppTheme.muted(state.dark_mode)),
                        hotkey_badge("Ctrl+K"),
                    ],
                    spacing=6,
                    tight=True,
                ),
                padding=ft.Padding.symmetric(horizontal=9, vertical=4),
                border_radius=6,
                border=ft.Border.all(1, AppTheme.input_border(state.dark_mode)),
                bgcolor=AppTheme.surface_alt(state.dark_mode),
                tooltip="Открыть палитру команд и быстрых переходов (Ctrl+K)",
                on_click=lambda _e: on_open_palette(),
            )
        )

    right_controls.extend(
        [
            ft.Row(controls=network_chips, spacing=6),
            ft.Container(width=1, height=18, bgcolor=AppTheme.divider(state.dark_mode)),
            ft.IconButton(
                icon=ft.Icons.LIGHT_MODE if state.dark_mode else ft.Icons.DARK_MODE,
                icon_color=AppTheme.muted(state.dark_mode),
                tooltip="Переключить тему (Ctrl+T)",
                icon_size=18,
                on_click=lambda _e: on_toggle_theme(),
            ),
        ]
    )

    if on_show_shortcuts:
        right_controls.append(
            ft.IconButton(
                icon=ft.Icons.KEYBOARD_ALT_OUTLINED,
                icon_color=AppTheme.muted(state.dark_mode),
                tooltip="Горячие клавиши (F1)",
                icon_size=18,
                on_click=lambda _e: on_show_shortcuts(),
            )
        )

    brand_controls: list[ft.Control] = [
        ft.Container(
            content=ft.Icon(ft.Icons.GRID_VIEW_ROUNDED, size=15, color=ft.Colors.WHITE),
            padding=ft.Padding.all(5),
            border_radius=5,
            bgcolor=AppTheme.PRIMARY,
        ),
        ft.Text("Master-Report", size=15, weight=ft.FontWeight.BOLD, color=AppTheme.text(state.dark_mode)),
        ft.Text(
            f"v{version}",
            size=11,
            font_family=MONO_FONT,
            color=AppTheme.muted(state.dark_mode),
        ),
    ]
    if section_name:
        brand_controls.extend(
            [
                ft.Text("/", size=13, color=AppTheme.input_border(state.dark_mode)),
                ft.Text(section_name, size=13, weight=ft.FontWeight.W_500, color=AppTheme.muted(state.dark_mode)),
            ]
        )

    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Row(
                    controls=brand_controls,
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    controls=right_controls,
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=20, vertical=9),
        bgcolor=AppTheme.surface(state.dark_mode),
        border=ft.Border.only(bottom=ft.BorderSide(1, AppTheme.divider(state.dark_mode))),
    )
