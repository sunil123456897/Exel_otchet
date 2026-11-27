"""Reusable UI primitives for Master-Report Swiss Financial Terminal."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional, Sequence
import flet as ft

from ui.theme import MONO_FONT, AppTheme, _as_icon, hotkey_badge

_logger = logging.getLogger(__name__)


def close_dialog(page: ft.Page, dialog: Any = None) -> None:
    """Safely close active dialog across Flet 0.86 runtime and mock test pages."""
    if hasattr(page, "pop_dialog"):
        try:
            page.pop_dialog()
            return
        except Exception:
            _logger.debug("pop_dialog unavailable or no active dialog", exc_info=True)
    page_close = getattr(page, "close", None)
    if callable(page_close) and dialog is not None:
        page_close(dialog)
        return
    if dialog is not None and hasattr(dialog, "open"):
        dialog.open = False
    if hasattr(page, "update"):
        page.update()


def confirm_dialog(
    page: ft.Page,
    title: str,
    message: str,
    confirm_label: str,
    on_confirm: Callable[[], None],
    *,
    destructive: bool = True,
    cancel_label: str = "Отмена",
) -> ft.AlertDialog:
    """Display an explicit confirmation modal for destructive operations."""
    accent = AppTheme.ERROR if destructive else AppTheme.PRIMARY

    def _on_cancel(_e: Any = None) -> None:
        close_dialog(page, dlg)

    def _on_ok(_e: Any = None) -> None:
        close_dialog(page, dlg)
        on_confirm()

    dlg: ft.AlertDialog = ft.AlertDialog(
        title=ft.Row(
            controls=[
                ft.Icon(
                    ft.Icons.WARNING_AMBER_ROUNDED if destructive else ft.Icons.HELP_OUTLINE,
                    color=accent,
                    size=20,
                ),
                ft.Text(title, weight=ft.FontWeight.BOLD, size=15),
            ],
            spacing=8,
        ),
        content=ft.Text(message, size=13),
        actions=[
            ft.TextButton(cancel_label, on_click=_on_cancel),
            ft.Button(
                content=confirm_label,
                style=ft.ButtonStyle(
                    color=ft.Colors.WHITE,
                    bgcolor=accent,
                    shape=ft.RoundedRectangleBorder(radius=6),
                ),
                on_click=_on_ok,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dlg)
    return dlg


def page_header(
    title: str,
    subtitle: str = "",
    *,
    dark_mode: bool = False,
    actions: Optional[Sequence[ft.Control]] = None,
    meta: Optional[ft.Control] = None,
) -> ft.Container:
    """Render an architectural desktop section header with optional inline telemetry."""
    title_col = ft.Column(
        controls=[
            ft.Text(title, size=22, weight=ft.FontWeight.BOLD, color=AppTheme.text(dark_mode)),
            ft.Text(subtitle, size=12, color=AppTheme.muted(dark_mode))
            if subtitle
            else ft.Container(height=0),
        ],
        spacing=2,
        expand=True,
    )
    row_controls: list[ft.Control] = [title_col]
    if meta is not None:
        row_controls.append(meta)
    if actions:
        row_controls.append(
            ft.Row(
                controls=list(actions),
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
    return ft.Container(
        content=ft.Row(
            controls=row_controls,
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=16,
        ),
        padding=ft.Padding.only(bottom=6),
    )


def metric_strip(
    items: Sequence[tuple[str, str | int, Optional[str]]],
    *,
    dark_mode: bool = False,
) -> ft.Row:
    """Render unboxed typographic hairline-separated metrics (zero card-cage clutter)."""
    controls: list[ft.Control] = []
    muted = AppTheme.muted(dark_mode)
    ink = AppTheme.text(dark_mode)
    div_col = AppTheme.divider(dark_mode)

    for idx, (label, val, dot_color) in enumerate(items):
        if idx > 0:
            controls.append(ft.Container(width=1, height=22, bgcolor=div_col))
        val_parts: list[ft.Control] = []
        if dot_color:
            val_parts.append(ft.Container(width=6, height=6, border_radius=3, bgcolor=dot_color))
        val_parts.append(
            ft.Text(
                str(val),
                size=13,
                weight=ft.FontWeight.W_600,
                font_family=MONO_FONT,
                color=ink,
                no_wrap=True,
            )
        )
        controls.append(
            ft.Column(
                controls=[
                    ft.Text(label, size=11, color=muted, no_wrap=True),
                    ft.Row(
                        controls=val_parts,
                        spacing=6,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                ],
                spacing=1,
                tight=True,
            )
        )
    return ft.Row(
        controls=controls,
        spacing=10,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )


def list_row_item(
    content: ft.Control,
    *,
    dark_mode: bool = False,
    alt: bool = False,
    is_last: bool = False,
    padding_v: int = 9,
) -> ft.Container:
    """Flat hairline-separated list row avoiding nested card-in-card cages."""
    return ft.Container(
        content=content,
        padding=ft.Padding.symmetric(horizontal=10, vertical=padding_v),
        bgcolor=AppTheme.surface_alt(dark_mode) if alt else ft.Colors.TRANSPARENT,
        border=None
        if is_last
        else ft.Border.only(bottom=ft.BorderSide(1, AppTheme.divider(dark_mode))),
    )


def primary_button(
    label: str,
    on_click: Callable[[Any], Any],
    *,
    icon: str | ft.IconData | None = None,
    hotkey: Optional[str] = None,
    disabled: bool = False,
) -> ft.Button:
    """Build a consistent primary action button with optional white hotkey pill."""
    row_controls: list[ft.Control] = []
    if icon:
        row_controls.append(ft.Icon(_as_icon(icon), size=16, color=ft.Colors.WHITE))
    row_controls.append(ft.Text(label, weight=ft.FontWeight.BOLD, size=13, color=ft.Colors.WHITE))
    if hotkey:
        row_controls.append(hotkey_badge(hotkey, on_primary=True))

    return ft.Button(
        content=ft.Row(controls=row_controls, spacing=6, tight=True),
        style=ft.ButtonStyle(
            color=ft.Colors.WHITE,
            bgcolor=AppTheme.PRIMARY,
            padding=ft.Padding.symmetric(horizontal=16, vertical=11),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        disabled=disabled,
        on_click=on_click,
    )


def secondary_button(
    label: str,
    on_click: Callable[[Any], Any],
    *,
    icon: str | ft.IconData | None = None,
    disabled: bool = False,
    tooltip: Optional[str] = None,
) -> ft.OutlinedButton:
    """Build a standard outlined secondary button matching design-system radii."""
    return ft.OutlinedButton(
        content=label,
        icon=_as_icon(icon) if icon else None,
        style=ft.ButtonStyle(
            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        disabled=disabled,
        tooltip=tooltip,
        on_click=on_click,
    )


def inline_metric(
    label: str,
    value: str | int,
    *,
    icon: str | ft.IconData | None = None,
    color: Optional[str] = None,
    dark_mode: bool = False,
    tooltip: Optional[str] = None,
) -> ft.Container:
    """Compact telemetry item using tabular monospace figures."""
    accent = color or AppTheme.PRIMARY
    items: list[ft.Control] = []
    if icon:
        items.append(ft.Icon(_as_icon(icon), size=14, color=accent))
    items.append(
        ft.Column(
            controls=[
                ft.Text(label, size=11, color=AppTheme.muted(dark_mode)),
                ft.Text(
                    str(value),
                    size=13,
                    weight=ft.FontWeight.BOLD,
                    font_family=MONO_FONT,
                    color=AppTheme.text(dark_mode),
                    no_wrap=True,
                ),
            ],
            spacing=1,
        )
    )
    return ft.Container(
        content=ft.Row(controls=items, spacing=8, tight=True),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border_radius=8,
        bgcolor=AppTheme.surface(dark_mode),
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
        tooltip=tooltip,
    )


def empty_state(
    icon: str | ft.IconData,
    title: str,
    subtitle: str,
    *,
    dark_mode: bool = False,
    actions: Optional[Sequence[ft.Control]] = None,
    vertical_padding: int = 28,
) -> ft.Container:
    """Centered empty/no-results panel with explicit recovery actions."""
    controls: list[ft.Control] = [
        ft.Icon(_as_icon(icon), size=26, color=AppTheme.muted(dark_mode)),
        ft.Text(
            title,
            size=14,
            weight=ft.FontWeight.W_600,
            color=AppTheme.text(dark_mode),
            text_align=ft.TextAlign.CENTER,
        ),
        ft.Text(
            subtitle,
            size=12,
            color=AppTheme.muted(dark_mode),
            text_align=ft.TextAlign.CENTER,
        ),
    ]
    if actions:
        controls.append(
            ft.Row(
                controls=list(actions),
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=8,
            )
        )
    return ft.Container(
        content=ft.Column(
            controls=controls,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        padding=ft.Padding.symmetric(vertical=vertical_padding, horizontal=20),
        border_radius=8,
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
        bgcolor=AppTheme.rail_bg(dark_mode),
        alignment=ft.Alignment.CENTER,
    )
