"""Bottom Operation & Progress Status Bar Component."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import flet as ft

from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme


def _format_elapsed(seconds: float) -> str:
    mins, secs = divmod(max(0, int(seconds)), 60)
    return f"{mins:02d}:{secs:02d}"


def _build_db_badge(state: AppState) -> ft.Container:
    db_healthy = True
    db_msg = "SQLite WAL: готов к работе"
    if state.preflight_report and hasattr(state.preflight_report, "database"):
        db_h = state.preflight_report.database
        status_raw = db_h.status.value if hasattr(db_h.status, "value") else str(db_h.status)
        db_healthy = status_raw == "OK"
        db_msg = f"SQLite: {db_h.message}"

    color = AppTheme.SUCCESS if db_healthy else AppTheme.ERROR
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Container(width=6, height=6, border_radius=3, bgcolor=color),
                ft.Text(
                    "SQLite WAL" if db_healthy else "SQLite Ошибка",
                    size=11,
                    font_family=MONO_FONT,
                    color=AppTheme.muted(state.dark_mode) if db_healthy else AppTheme.ERROR,
                ),
            ],
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=2, vertical=2),
        tooltip=db_msg,
    )


def _build_left_status_controls(state: AppState) -> list[ft.Control]:
    left_controls: list[ft.Control] = [
        _build_db_badge(state),
        ft.Container(width=1, height=14, bgcolor=AppTheme.divider(state.dark_mode)),
    ]
    if state.is_busy:
        pct = round(max(0.0, min(1.0, float(state.progress_value))) * 100)
        elapsed_label = _format_elapsed(getattr(state, "elapsed_seconds", 0.0))
        left_controls.extend(
            [
                ft.ProgressRing(width=14, height=14, stroke_width=2, color=AppTheme.PRIMARY),
                ft.Text(
                    state.status_message,
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=AppTheme.text(state.dark_mode),
                ),
                ft.Text(f"{pct}%  •  {elapsed_label}", size=11, font_family=MONO_FONT, color=AppTheme.PRIMARY),
            ]
        )
        if state.current_file_info:
            left_controls.append(
                ft.Text(
                    state.current_file_info,
                    size=11,
                    color=AppTheme.muted(state.dark_mode),
                    overflow=ft.TextOverflow.ELLIPSIS,
                    max_lines=1,
                )
            )
        return left_controls

    msg_lower = state.status_message.lower()
    is_success = "успешно" in msg_lower or "готов" in msg_lower or "завершена" in msg_lower
    is_error = "ошибка" in msg_lower
    status_icon = (
        ft.Icons.CHECK_CIRCLE
        if is_success
        else (ft.Icons.ERROR_OUTLINE if is_error else ft.Icons.INFO_OUTLINE)
    )
    status_color = (
        AppTheme.SUCCESS
        if is_success
        else (AppTheme.ERROR if is_error else AppTheme.muted(state.dark_mode))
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
    return left_controls


def _build_right_action_controls(
    state: AppState,
    on_cancel: Callable[[], None],
    on_open_file: Callable[[Path], None],
    on_open_folder: Optional[Callable[[Path], None]],
) -> list[ft.Control]:
    if state.is_busy:
        return [
            ft.OutlinedButton(
                content="Отмена (Esc)",
                icon=ft.Icons.CLOSE,
                style=ft.ButtonStyle(
                    color=AppTheme.ERROR,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                    shape=ft.RoundedRectangleBorder(radius=6),
                ),
                on_click=lambda _e: on_cancel(),
            )
        ]

    if not state.last_output_path:
        return []

    p = (
        state.last_output_path
        if isinstance(state.last_output_path, Path)
        else Path(str(state.last_output_path))
    )
    controls: list[ft.Control] = [
        ft.Row(
            controls=[
                ft.Icon(
                    ft.Icons.DESCRIPTION_OUTLINED,
                    size=14,
                    color=AppTheme.muted(state.dark_mode),
                ),
                ft.Text(
                    p.name,
                    size=12,
                    weight=ft.FontWeight.W_500,
                    font_family=MONO_FONT,
                    color=AppTheme.text(state.dark_mode),
                ),
            ],
            spacing=6,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        ft.OutlinedButton(
            content="Открыть в Excel",
            icon=ft.Icons.LAUNCH,
            icon_color=AppTheme.SUCCESS,
            style=ft.ButtonStyle(
                color=AppTheme.text(state.dark_mode),
                side=ft.BorderSide(1, AppTheme.input_border(state.dark_mode)),
                padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                shape=ft.RoundedRectangleBorder(radius=6),
            ),
            on_click=lambda _e, path=p: on_open_file(path),
        ),
    ]
    if on_open_folder:
        controls.append(
            ft.IconButton(
                icon=ft.Icons.FOLDER_OPEN,
                icon_color=AppTheme.muted(state.dark_mode),
                tooltip="Показать в проводнике",
                icon_size=17,
                on_click=lambda _e, path=p: on_open_folder(path),
            )
        )
    return controls


def _build_progress_bar(state: AppState) -> Optional[ft.ProgressBar]:
    if not state.is_busy:
        return None
    p_val = getattr(state, "progress_value", None)
    bar_val = min(1.0, max(0.0, float(p_val))) if (p_val is not None and p_val > 0.0) else None
    return ft.ProgressBar(
        value=bar_val,
        color=AppTheme.PRIMARY,
        bgcolor=ft.Colors.with_opacity(0.12, AppTheme.PRIMARY),
        height=3,
    )


def build_status_bar(
    state: AppState,
    on_cancel: Callable[[], None],
    on_open_file: Callable[[Path], None],
    on_open_folder: Optional[Callable[[Path], None]] = None,
) -> ft.Container:
    """Build the persistent footer tracking background tasks, progress, and last artifact."""
    bar_items: list[ft.Control] = []
    progress_bar = _build_progress_bar(state)
    if progress_bar:
        bar_items.append(progress_bar)

    left_controls = _build_left_status_controls(state)
    right_controls = _build_right_action_controls(state, on_cancel, on_open_file, on_open_folder)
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
            padding=ft.Padding.symmetric(horizontal=16, vertical=7),
            bgcolor=AppTheme.surface(state.dark_mode),
            border=ft.Border.only(top=ft.BorderSide(1, AppTheme.divider(state.dark_mode))),
        )
    )

    return ft.Container(content=ft.Column(controls=bar_items, spacing=0, tight=True))
