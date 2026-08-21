"""Bottom Operation & Progress Status Bar Component."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme


def build_status_bar(
    state: AppState,
    on_cancel: Callable[[], None],
    on_open_file: Callable[[Path], None],
    on_open_folder: Optional[Callable[[Path], None]] = None,
) -> ft.Container:
    """Build the persistent footer tracking background tasks, progress and output."""

    left_controls: list[ft.Control] = []

    if state.is_busy:
        left_controls.extend(
            [
                ft.ProgressRing(width=14, height=14, stroke_width=2, color=AppTheme.PRIMARY),
                ft.Text(state.status_message, size=12, weight=ft.FontWeight.W_500),
            ]
        )
        if state.current_file_info:
            left_controls.append(
                ft.Text(f"({state.current_file_info})", size=11, color=ft.Colors.GREY_500)
            )
    else:
        is_success = (
            "успешно" in state.status_message.lower() or "готов" in state.status_message.lower()
        )
        is_error = "ошибка" in state.status_message.lower()

        status_icon = (
            ft.Icons.CHECK_CIRCLE
            if is_success
            else (ft.Icons.ERROR_OUTLINE if is_error else ft.Icons.INFO_OUTLINE)
        )
        status_color = (
            AppTheme.SUCCESS
            if is_success
            else (AppTheme.ERROR if is_error else ft.Colors.ON_SURFACE_VARIANT)
        )
        left_controls.extend(
            [
                ft.Icon(status_icon, size=15, color=status_color),
                ft.Text(
                    state.status_message,
                    size=12,
                    color=status_color,
                    weight=ft.FontWeight.W_500,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    max_lines=1,
                ),
            ]
        )

    right_controls: list[ft.Control] = []

    # Cancel button when running
    if state.is_busy:
        right_controls.append(
            ft.OutlinedButton(
                content="Отмена (Esc)",
                icon=ft.Icons.CLOSE,
                style=ft.ButtonStyle(
                    color=AppTheme.ERROR,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                    shape=ft.RoundedRectangleBorder(radius=6),
                ),
                on_click=lambda e: on_cancel(),
            )
        )
    # Open File / Folder buttons if last operation produced a file
    elif state.last_output_path:
        p: Path = (
            state.last_output_path
            if isinstance(state.last_output_path, Path)
            else Path(str(state.last_output_path))
        )
        right_controls.extend(
            [
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=14, color=AppTheme.PRIMARY),
                            ft.Text(p.name, size=11, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=4,
                    ),
                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    border_radius=4,
                    bgcolor=ft.Colors.with_opacity(0.08, AppTheme.PRIMARY),
                ),
                ft.Button(
                    content="Открыть файл в Excel",
                    icon=ft.Icons.LAUNCH,
                    style=ft.ButtonStyle(
                        color="#ffffff",
                        bgcolor=AppTheme.SUCCESS,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                        shape=ft.RoundedRectangleBorder(radius=6),
                    ),
                    on_click=lambda e, path=p: on_open_file(path),
                ),
            ]
        )
        if on_open_folder:
            right_controls.append(
                ft.IconButton(
                    icon=ft.Icons.FOLDER_OPEN,
                    tooltip="Показать в проводнике",
                    icon_size=18,
                    on_click=lambda e, path=p: on_open_folder(path),
                )
            )

    # Progress bar across top of status bar
    progress_bar = None
    if state.is_busy:
        p_val = getattr(state, "progress_value", None)
        if p_val is not None and p_val > 0.0:
            val = min(1.0, max(0.0, float(p_val)))
            progress_bar = ft.ProgressBar(
                value=val,
                color=AppTheme.PRIMARY,
                bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
                height=2,
            )
        else:
            progress_bar = ft.ProgressBar(
                color=AppTheme.PRIMARY,
                bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
                height=2,
            )

    bar_items: list[ft.Control] = []
    if progress_bar:
        bar_items.append(progress_bar)

    bar_items.append(
        ft.Container(
            content=ft.Row(
                controls=[
                    ft.Row(
                        controls=left_controls,
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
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
        )
    )

    return ft.Container(
        content=ft.Column(controls=bar_items, spacing=0),
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border(top=ft.BorderSide(1, ft.Colors.with_opacity(0.1, ft.Colors.OUTLINE))),
    )
