"""RSCH View (Bank Accounts Control Report) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Callable
import flet as ft
from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.state import AppState
from ui.theme import AppTheme, card_container, hotkey_badge, stat_card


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
                            bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
                        ),
                        ft.Column(
                            controls=[
                                ft.Text(src.name, weight=ft.FontWeight.W_500, size=13),
                                ft.Text(f"{src.parent}  •  {sz_kb} КБ", size=11, color=ft.Colors.GREY_500),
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
                            on_click=lambda e, path=src: bridge.open_folder(path),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CLOSE,
                            icon_size=16,
                            icon_color=AppTheme.ERROR,
                            tooltip="Удалить из списка",
                            on_click=lambda e, path=src: on_remove(path),
                        ),
                    ],
                    spacing=0,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border_radius=6,
        bgcolor=ft.Colors.with_opacity(0.03, ft.Colors.ON_SURFACE),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.OUTLINE)),
    )


def _build_rsch_empty_dropzone(on_pick_files: Callable[[], None], on_pick_dir: Callable[[], None]) -> ft.Control:
    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Icon(ft.Icons.UPLOAD_FILE_OUTLINED, size=48, color=ft.Colors.GREY_400),
                ft.Text("Файлы РСЧ не выбраны", size=15, weight=ft.FontWeight.BOLD),
                ft.Text(
                    "Выберите файлы выписок (.xlsx, .xlsb) или укажите всю папку с отчетами",
                    size=12,
                    color=ft.Colors.GREY_500,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Row(
                    controls=[
                        ft.Button(
                            content="Выбрать файлы Excel",
                            icon=ft.Icons.FILE_OPEN,
                            style=ft.ButtonStyle(
                                color=ft.Colors.WHITE,
                                bgcolor=AppTheme.PRIMARY,
                                shape=ft.RoundedRectangleBorder(radius=6),
                            ),
                            on_click=lambda e: on_pick_files(),
                        ),
                        ft.OutlinedButton(
                            content="Выбрать папку",
                            icon=ft.Icons.FOLDER_OPEN,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                            on_click=lambda e: on_pick_dir(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=10,
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        ),
        padding=ft.Padding.symmetric(vertical=40, horizontal=20),
        border_radius=8,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.15, ft.Colors.OUTLINE)),
        bgcolor=ft.Colors.with_opacity(0.02, ft.Colors.ON_SURFACE),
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

    def _clear_sources(e: ft.Event[ft.TextButton]) -> None:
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
        source_items.append(_build_source_item_row(src, sz_kb, bridge, _remove_src))

    total_mb = round(total_bytes / (1024 * 1024), 2)

    kpi_strip = ft.Row(
        controls=[
            stat_card("Выбрано источников", len(state.rsch_sources), "Реестры и выписки", ft.Icons.FOLDER_SPECIAL_OUTLINED, width=170),
            stat_card("Общий объем", f"{total_mb} МБ", f"{round(total_bytes / 1024)} КБ", ft.Icons.DATA_OBJECT_OUTLINED, AppTheme.INFO, width=170),
            stat_card("Целевая дата", state.target_date.strftime("%d.%m.%Y"), "Лист в итоговом файле", ft.Icons.CALENDAR_MONTH_OUTLINED, AppTheme.SUCCESS, width=170),
            stat_card("Шаблон РСЧ", "Встроенный", "ГОСТ-разметка", ft.Icons.DESCRIPTION_OUTLINED, ft.Colors.GREY_500, width=170),
        ],
        spacing=10,
        wrap=True,
    )

    action_row = ft.Row(
        controls=[
            ft.Row(
                controls=[
                    ft.OutlinedButton(
                        content=f"Дата: {state.target_date.strftime('%d.%m.%Y')}",
                        icon=ft.Icons.CALENDAR_TODAY,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=lambda e: page.show_dialog(date_picker),
                    ),
                    ft.TextButton("Сегодня", on_click=lambda e: state.set_today()),
                    ft.TextButton("Вчера", on_click=lambda e: state.set_yesterday()),
                    ft.TextButton("Пятница", on_click=lambda e: state.set_last_friday()),
                ],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                controls=[
                    ft.OutlinedButton(
                        content="Добавить файлы",
                        icon=ft.Icons.FILE_OPEN,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=lambda e: _pick_files_handler(),
                    ),
                    ft.OutlinedButton(
                        content="Добавить папку",
                        icon=ft.Icons.FOLDER_OPEN,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=lambda e: _pick_dir_handler(),
                    ),
                    ft.Button(
                        content=ft.Row(
                            controls=[
                                ft.Icon(ft.Icons.PLAY_ARROW if not state.is_busy else ft.Icons.HOURGLASS_EMPTY, size=16),
                                ft.Text("Собрать РСЧ" if not state.is_busy else "Сборка...", weight=ft.FontWeight.BOLD),
                                hotkey_badge("Ctrl+Enter"),
                            ],
                            spacing=6,
                            tight=True,
                        ),
                        style=ft.ButtonStyle(
                            color=ft.Colors.WHITE,
                            bgcolor=AppTheme.PRIMARY,
                            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                            shape=ft.RoundedRectangleBorder(radius=6),
                        ),
                        disabled=state.is_busy or len(state.rsch_sources) == 0,
                        on_click=lambda e: bridge.run_rsch(state.rsch_sources),
                    ),
                ],
                spacing=8,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        wrap=True,
    )

    if len(state.rsch_sources) == 0:
        file_list_content = _build_rsch_empty_dropzone(_pick_files_handler, _pick_dir_handler)
    else:
        file_list_content = ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(f"Выбранные файлы ({len(state.rsch_sources)} шт. • {total_mb} МБ):", size=12, weight=ft.FontWeight.BOLD),
                        ft.TextButton("Очистить список", icon=ft.Icons.CLEAR_ALL, on_click=_clear_sources),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Container(content=ft.ListView(controls=source_items, spacing=4, expand=True), height=280),
            ],
            spacing=8,
        )

    sources_card = card_container(
        content=ft.Column(
            controls=[
                action_row,
                ft.Divider(height=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
                file_list_content,
            ],
            spacing=10,
        ),
        title="Параметры и источники отчета РСЧ",
        icon=ft.Icons.ACCOUNT_BALANCE,
        subtitle="Сбор данных по расчетным счетам из выписок банков и реестров",
    )

    return ft.Column(
        controls=[kpi_strip, sources_card],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
