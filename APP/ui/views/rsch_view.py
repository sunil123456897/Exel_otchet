"""RSCH View (Bank Accounts Control Report) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Callable
import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.components.primitives import (
    empty_state,
    inline_metric,
    page_header,
    primary_button,
    secondary_button,
)
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container


async def _pick_rsch_files_async(file_picker: Any, state: AppState) -> None:
    try:
        selected = await file_picker.pick_files(
            dialog_title="Выберите файлы выписок или реестров РСЧ",
            allow_multiple=True,
            allowed_extensions=["xlsx", "xlsb", "xlsm"],
        )
        if selected:
            added = 0
            for f in selected:
                if f.path:
                    p = Path(f.path)
                    if p not in state.rsch_sources:
                        state.rsch_sources.append(p)
                        added += 1
            if added > 0:
                state.show_toast(f"Добавлено файлов: {added}", "success")
            state.notify()
    except Exception as ex:
        state.show_toast(f"Ошибка выбора файлов: {ex}", "error")


async def _pick_rsch_dir_async(folder_picker: Any, state: AppState) -> None:
    try:
        dir_path = await folder_picker.get_directory_path(dialog_title="Выберите папку с файлами РСЧ")
        if dir_path:
            p = Path(dir_path)
            found = 0
            for f in sorted(p.glob("*.xls*")):
                if not f.name.startswith("~$") and f not in state.rsch_sources:
                    state.rsch_sources.append(f)
                    found += 1
            if found > 0:
                state.show_toast(f"Добавлено {found} файлов из папки {p.name}", "success")
            else:
                state.show_toast("В выбранной папке не найдено файлов Excel (.xlsx/.xlsb)", "warning")
            state.notify()
    except Exception as ex:
        state.show_toast(f"Ошибка выбора папки: {ex}", "error")


def _build_source_item_row(
    src: Path,
    sz_kb: float,
    dark_mode: bool,
    bridge: BackendBridge,
    on_remove: Callable[[Path], None],
) -> ft.Control:
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Row(
                    controls=[
                        ft.Container(
                            content=ft.Icon(ft.Icons.TABLE_VIEW, size=15, color=AppTheme.PRIMARY),
                            padding=ft.Padding.all(6),
                            border_radius=6,
                            bgcolor=ft.Colors.with_opacity(0.10, AppTheme.PRIMARY),
                        ),
                        ft.Column(
                            controls=[
                                ft.Text(src.name, weight=ft.FontWeight.W_600, size=13, color=AppTheme.text(dark_mode)),
                                ft.Text(
                                    f"{src.parent}  •  {sz_kb} КБ",
                                    size=11,
                                    font_family=MONO_FONT,
                                    color=AppTheme.muted(dark_mode),
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                    max_lines=1,
                                ),
                            ],
                            spacing=1,
                            expand=True,
                        ),
                    ],
                    spacing=10,
                    expand=True,
                ),
                ft.Row(
                    controls=[
                        ft.IconButton(
                            icon=ft.Icons.FOLDER_OPEN,
                            icon_size=16,
                            tooltip="Показать в проводнике",
                            on_click=lambda _e, path=src: bridge.open_folder(path),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=16,
                            icon_color=AppTheme.ERROR,
                            tooltip="Удалить из списка",
                            on_click=lambda _e, path=src: on_remove(path),
                        ),
                    ],
                    spacing=0,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border_radius=6,
        bgcolor=AppTheme.surface_alt(dark_mode) if dark_mode else AppTheme.LIGHT_SURFACE_VARIANT,
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
    )


def _build_rsch_empty_dropzone(
    dark_mode: bool,
    on_pick_files: Callable[[], None],
    on_pick_dir: Callable[[], None],
) -> ft.Control:
    return empty_state(
        ft.Icons.UPLOAD_FILE_OUTLINED,
        "Источники РСЧ не выбраны",
        "Выберите банковские выписки (.xlsx, .xlsb, .xlsm) или укажите папку с отчетами.",
        dark_mode=dark_mode,
        actions=[
            primary_button("Выбрать файлы Excel", lambda _e: on_pick_files(), icon=ft.Icons.FILE_OPEN),
            secondary_button("Выбрать папку", lambda _e: on_pick_dir(), icon=ft.Icons.FOLDER_OPEN),
        ],
        vertical_padding=36,
    )


def build_rsch_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build RSCH bank account report generator view with functional file pickers."""
    file_picker, folder_picker = get_or_create_file_pickers(page, count=2)

    def _pick_files_handler() -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_rsch_files_async, file_picker, state)

    def _pick_dir_handler() -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_rsch_dir_async, folder_picker, state)

    def _clear_sources(_e: ft.Event[ft.TextButton]) -> None:
        state.rsch_sources.clear()
        state.notify()

    def _set_rsch_date(e: ft.Event[ft.DatePicker]) -> None:
        val = e.control.value
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.target_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    date_picker = ft.DatePicker(value=state.target_date, on_change=_set_rsch_date)

    total_bytes = 0
    source_items: list[ft.Control] = []

    def _remove_src(target_path: Path) -> None:
        if target_path in state.rsch_sources:
            state.rsch_sources.remove(target_path)
            state.notify()

    for src in state.rsch_sources:
        try:
            sz = src.stat().st_size if src.exists() else 0
        except Exception:
            sz = 0
        total_bytes += sz
        sz_kb = round(sz / 1024, 1)
        source_items.append(_build_source_item_row(src, sz_kb, state.dark_mode, bridge, _remove_src))

    total_mb = round(total_bytes / (1024 * 1024), 2)

    metrics_strip = ft.Row(
        controls=[
            inline_metric(
                "Источников",
                len(state.rsch_sources),
                icon=ft.Icons.FOLDER_SPECIAL_OUTLINED,
                dark_mode=state.dark_mode,
            ),
            inline_metric(
                "Объем данных",
                f"{total_mb} МБ ({round(total_bytes / 1024)} КБ)",
                icon=ft.Icons.DATA_OBJECT_OUTLINED,
                color=AppTheme.INFO,
                dark_mode=state.dark_mode,
            ),
            inline_metric(
                "Целевая дата",
                state.target_date.strftime("%d.%m.%Y"),
                icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
                color=AppTheme.SUCCESS,
                dark_mode=state.dark_mode,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    action_row = ft.Row(
        controls=[
            ft.Row(
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_LEFT,
                        tooltip="Предыдущий день (Alt+←)",
                        icon_size=18,
                        on_click=lambda _e: state.step_target_date(-1),
                    ),
                    ft.OutlinedButton(
                        content=f"Дата: {state.target_date.strftime('%d.%m.%Y')}",
                        icon=ft.Icons.CALENDAR_TODAY,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=lambda _e: page.show_dialog(date_picker),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_RIGHT,
                        tooltip="Следующий день (Alt+→)",
                        icon_size=18,
                        on_click=lambda _e: state.step_target_date(1),
                    ),
                    ft.TextButton("Сегодня", on_click=lambda _e: state.set_today()),
                    ft.TextButton("Вчера", on_click=lambda _e: state.set_yesterday()),
                    ft.TextButton("Пятница", on_click=lambda _e: state.set_last_friday()),
                ],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
            ),
            ft.Row(
                controls=[
                    secondary_button("Добавить файлы", lambda _e: _pick_files_handler(), icon=ft.Icons.FILE_OPEN),
                    secondary_button("Добавить папку", lambda _e: _pick_dir_handler(), icon=ft.Icons.FOLDER_OPEN),
                    primary_button(
                        "Собрать РСЧ" if not state.is_busy else "Сборка...",
                        on_click=lambda _e: bridge.run_rsch(state.rsch_sources),
                        icon=ft.Icons.PLAY_ARROW if not state.is_busy else ft.Icons.HOURGLASS_EMPTY,
                        hotkey="Ctrl+Enter",
                        disabled=state.is_busy or len(state.rsch_sources) == 0,
                    ),
                ],
                spacing=8,
                wrap=True,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        wrap=True,
    )

    if len(state.rsch_sources) == 0:
        file_list_content: ft.Control = _build_rsch_empty_dropzone(
            state.dark_mode, _pick_files_handler, _pick_dir_handler
        )
    else:
        file_list_content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            f"Выбранные файлы ({len(state.rsch_sources)} шт.  •  {total_mb} МБ):",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            font_family=MONO_FONT,
                            color=AppTheme.text(state.dark_mode),
                        ),
                        ft.TextButton("Очистить список", icon=ft.Icons.CLEAR_ALL, on_click=_clear_sources),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Container(content=ft.ListView(controls=source_items, spacing=5, expand=True), height=300),
            ],
            spacing=8,
        )

    sources_card = card_container(
        content=ft.Column(
            controls=[
                action_row,
                ft.Divider(height=1, color=AppTheme.divider(state.dark_mode)),
                file_list_content,
            ],
            spacing=10,
        ),
        title="Параметры и источники отчета РСЧ",
        icon=ft.Icons.ACCOUNT_BALANCE,
        subtitle="Сбор данных по расчетным счетам из выписок банков и реестров",
        dark_mode=state.dark_mode,
    )

    return ft.Column(
        controls=[
            page_header(
                "Выписки РСЧ",
                "Сбор и нормализация банковских выписок в единый реестр",
                dark_mode=state.dark_mode,
            ),
            metrics_strip,
            sources_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
