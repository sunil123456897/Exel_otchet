"""Top Application Header Component - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Callable, Optional
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, hotkey_badge


def build_header(
    state: AppState,
    on_toggle_theme: Callable[[], None],
    on_show_shortcuts: Optional[Callable[[], None]] = None,
    version: Optional[str] = None,
) -> ft.Container:
    """Build the clean top navigation/status header."""
    if version is None:
        from core import __version__

        version = __version__

    # Network status badges
    network_chips: list[ft.Control] = []
    for drive, is_online in state.network_drive_status.items():
        color = AppTheme.SUCCESS if is_online else ft.Colors.GREY_500
        icon = ft.Icons.CHECK_CIRCLE if is_online else ft.Icons.CLOUD_OFF
        network_chips.append(
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(icon, size=12, color=color),
                        ft.Text(f"{drive}:", size=11, weight=ft.FontWeight.BOLD, color=color),
                    ],
                    spacing=4,
                ),
                padding=ft.Padding.symmetric(horizontal=7, vertical=3),
                border_radius=4,
                bgcolor=ft.Colors.with_opacity(0.08, color),
                border=ft.Border.all(1, ft.Colors.with_opacity(0.12, color)),
                tooltip=f"Диск {drive}: {'Доступен' if is_online else 'Не подключен'}",
            )
        )

    # Activity indicator
    activity_badge = (
        ft.Container(
            content=ft.Row(
                controls=[
                    ft.ProgressRing(width=12, height=12, stroke_width=2, color=AppTheme.PRIMARY),
                    ft.Text(
                        "Обработка...", size=11, weight=ft.FontWeight.W_500, color=AppTheme.PRIMARY
                    ),
                ],
                spacing=6,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            border_radius=4,
            bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
        )
        if state.is_busy
        else ft.Container(
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.CHECK, size=12, color=AppTheme.SUCCESS),
                    ft.Text("Готов", size=11, color=AppTheme.SUCCESS, weight=ft.FontWeight.W_500),
                ],
                spacing=4,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            border_radius=4,
            bgcolor=ft.Colors.with_opacity(0.08, AppTheme.SUCCESS),
        )
    )

    right_controls: list[ft.Control] = [
        activity_badge,
        ft.Row(controls=network_chips, spacing=6),
        ft.Container(
            width=1, height=18, bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.ON_SURFACE)
        ),
        ft.IconButton(
            icon=ft.Icons.LIGHT_MODE if state.dark_mode else ft.Icons.DARK_MODE,
            tooltip="Сменить тему (Ctrl+T)",
            icon_size=18,
            on_click=lambda e: on_toggle_theme(),
        ),
    ]

    if on_show_shortcuts:
        right_controls.append(
            ft.IconButton(
                icon=ft.Icons.KEYBOARD_ALT_OUTLINED,
                tooltip="Горячие клавиши (F1)",
                icon_size=18,
                on_click=lambda e: on_show_shortcuts(),
            )
        )

    return ft.Container(
        content=ft.Row(
            controls=[
                # Brand Title and Version Pill
                ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.ACCOUNT_BALANCE_WALLET, size=18, color=ft.Colors.WHITE
                            ),
                            padding=ft.Padding.all(6),
                            border_radius=6,
                            bgcolor=AppTheme.PRIMARY,
                        ),
                        ft.Text(
                            "Master-Report",
                            size=16,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Text(
                            "|  Финансовая консолидация",
                            size=12,
                            color=ft.Colors.GREY_500,
                        ),
                        hotkey_badge(f"v{version}"),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                # Right Status & Actions
                ft.Row(
                    controls=right_controls,
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=16, vertical=8),
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.with_opacity(0.1, ft.Colors.OUTLINE))),
    )
