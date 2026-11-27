"""Diagnostics, System Maintenance and Live Logs View - Swiss Financial Terminal."""

from __future__ import annotations

import importlib.metadata
import platform
import sys
from typing import Any, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_clipboard
from ui.components.primitives import (
    inline_metric,
    page_header,
    primary_button,
    secondary_button,
)
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, _as_icon, card_container, status_badge


def _safe_pkg_version(dist_name: str, fallback: str = "Отсутствует") -> str:
    try:
        return importlib.metadata.version(dist_name)
    except Exception:
        return fallback


def _build_diagnostics_kpi_strip(dark_mode: bool) -> ft.Row:
    python_ver = sys.version.split()[0]
    os_info = platform.platform()
    calamine_ver = _safe_pkg_version("python-calamine")
    if calamine_ver == "Отсутствует":
        try:
            import python_calamine

            calamine_ver = getattr(python_calamine, "__version__", "Rust Native (OK)")
        except Exception:
            calamine_ver = "Отсутствует"
    openpyxl_ver = _safe_pkg_version("openpyxl")

    return ft.Row(
        controls=[
            inline_metric(
                "Python",
                python_ver,
                icon=ft.Icons.TERMINAL,
                dark_mode=dark_mode,
                tooltip=f"ОС: {os_info}",
            ),
            inline_metric(
                "Calamine",
                calamine_ver,
                icon=ft.Icons.FLASH_ON,
                color=AppTheme.SUCCESS,
                dark_mode=dark_mode,
            ),
            inline_metric(
                "OpenPyXL",
                openpyxl_ver,
                icon=ft.Icons.GRID_ON,
                color=AppTheme.INFO,
                dark_mode=dark_mode,
            ),
            inline_metric(
                "SQLite",
                "WAL-режим",
                icon=ft.Icons.STORAGE,
                color=AppTheme.PRIMARY,
                dark_mode=dark_mode,
            ),
        ],
        spacing=10,
        wrap=True,
    )


def _build_db_card(state: AppState, bridge: BackendBridge, page: ft.Page) -> ft.Control:
    db_status_text = ft.Text(
        "Статус базы данных: не проверялся",
        size=12,
        color=AppTheme.muted(state.dark_mode),
    )

    def _check_db(_e: Any = None) -> None:
        ok, msg = bridge.check_db_integrity()
        if ok:
            db_status_text.value = "Целостность SQLite: PRAGMA integrity_check пройден (OK)"
            db_status_text.color = AppTheme.SUCCESS
            state.show_toast("База данных в полном порядке", "success")
        else:
            db_status_text.value = f"Ошибка целостности SQLite: {msg}"
            db_status_text.color = AppTheme.ERROR
            state.show_toast(f"Ошибка БД: {msg}", "error")
        page.update()

    def _export_diag_zip(_e: Any = None) -> None:
        if bridge.export_diagnostic_package():
            page.update()

    return card_container(
        content=ft.Column(
            controls=[
                db_status_text,
                ft.Row(
                    controls=[
                        secondary_button(
                            "Проверить целостность БД",
                            _check_db,
                            icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                        ),
                        primary_button(
                            "Оптимизировать базу (VACUUM)",
                            lambda _e: bridge.vacuum_db(),
                            icon=ft.Icons.CLEANING_SERVICES,
                            disabled=state.is_busy,
                        ),
                        secondary_button(
                            "Диагностический архив (ZIP)",
                            _export_diag_zip,
                            icon=ft.Icons.FOLDER_ZIP_OUTLINED,
                            tooltip="Обезличенный архив логов и конфигурации для поддержки",
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            spacing=10,
        ),
        title="Обслуживание SQLite (cache.db) и диагностика",
        subtitle="Проверка индексов, очистка старых сессий, сжатие БД и сбор архива",
        icon=cast(str, ft.Icons.STORAGE),
        dark_mode=state.dark_mode,
    )


def _copy_logs_to_clipboard(page: ft.Page, state: AppState, text: str) -> None:
    try:
        if hasattr(page, "set_clipboard"):
            page.set_clipboard(text)
            state.show_toast("Логи скопированы в буфер обмена", "info")
        elif hasattr(page, "run_task"):
            clipboard = get_or_create_clipboard(page)

            async def _do_copy() -> None:
                try:
                    await clipboard.set(text)
                    state.show_toast("Логи скопированы в буфер обмена", "info")
                except Exception as ex:
                    state.show_toast(f"Не удалось скопировать: {ex}", "error")

            page.run_task(_do_copy)
        else:
            state.show_toast("Буфер обмена недоступен", "warning")
    except Exception as ex:
        state.show_toast(f"Не удалось скопировать: {ex}", "error")


def _filter_log_lines(lines: list[str], level_filter: str, query: str) -> list[str]:
    result = lines
    if level_filter == "errors":
        result = [ln for ln in result if "[ERROR]" in ln or "[WARNING]" in ln or "[CRITICAL]" in ln]
    q = query.strip().lower()
    if q:
        result = [ln for ln in result if q in ln.lower()]
    return result


def _build_live_logs_card(state: AppState, bridge: BackendBridge, page: ft.Page) -> ft.Control:
    log_text_field = ft.TextField(
        multiline=True,
        read_only=True,
        min_lines=11,
        max_lines=14,
        value="Журнал операций пока пуст...",
        color=AppTheme.text(state.dark_mode),
        text_size=11,
        text_style=ft.TextStyle(font_family=MONO_FONT, color=AppTheme.text(state.dark_mode)),
        bgcolor=AppTheme.rail_bg(state.dark_mode),
        border_color=AppTheme.input_border(state.dark_mode),
        focused_border_color=AppTheme.PRIMARY,
        border_radius=6,
    )
    count_pill = status_badge("0 строк", status_type="info", dark_mode=state.dark_mode)
    count_label = cast(ft.Text, cast(ft.Row, count_pill.content).controls[1])

    def _compute_log_view() -> tuple[str, str]:
        all_lines = list(state.recent_logs)
        filtered = _filter_log_lines(all_lines, state.diag_log_filter, state.diag_log_query)
        text = "\n".join(filtered) if filtered else "Совпадающих записей в журнале нет..."
        return text, f"{len(filtered)} / {len(all_lines)}"

    def _refresh_live_logs(from_listener: bool = False) -> None:
        if from_listener and getattr(log_text_field, "page", None) is None:
            state.remove_log_listener(_on_log_append)
            return
        text, label = _compute_log_view()
        log_text_field.value = text
        count_label.value = label
        if from_listener:
            try:
                log_text_field.update()
                count_label.update()
            except Exception:
                state.remove_log_listener(_on_log_append)
        else:
            page.update()

    def _on_log_append() -> None:
        _refresh_live_logs(from_listener=True)

    initial_text, initial_count = _compute_log_view()
    log_text_field.value = initial_text
    count_label.value = initial_count
    state.set_log_listener(_on_log_append)

    def _on_level_change(e: ft.Event[ft.SegmentedButton]) -> None:
        selected = getattr(e.control, "selected", [])
        state.diag_log_filter = "errors" if "errors" in selected else "all"
        _refresh_live_logs(from_listener=False)

    def _on_query_change(e: ft.Event[ft.TextField]) -> None:
        state.diag_log_query = e.control.value or ""
        _refresh_live_logs(from_listener=False)

    def _copy_logs(_e: Any = None) -> None:
        filtered = _filter_log_lines(
            list(state.recent_logs), state.diag_log_filter, state.diag_log_query
        )
        text = "\n".join(filtered) if filtered else "Нет записей в логе"
        _copy_logs_to_clipboard(page, state, text)

    def _open_logs_folder(_e: Any = None) -> None:
        logs_dir = bridge.app_root / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        bridge.open_folder(logs_dir)

    def _clear_logs(_e: Any = None) -> None:
        state.recent_logs.clear()
        _refresh_live_logs(from_listener=False)
        state.show_toast("Окно логов очищено", "info")

    filter_bar = ft.Row(
        controls=[
            ft.Row(
                controls=[
                    ft.SegmentedButton(
                        selected=[state.diag_log_filter],
                        allow_multiple_selection=False,
                        allow_empty_selection=False,
                        style=ft.ButtonStyle(
                            color=AppTheme.text(state.dark_mode),
                            shape=ft.RoundedRectangleBorder(radius=6),
                        ),
                        on_change=_on_level_change,
                        segments=[
                            ft.Segment(value="all", label=ft.Text("Все события", color=AppTheme.text(state.dark_mode))),
                            ft.Segment(value="errors", label=ft.Text("Ошибки / Warn", color=AppTheme.text(state.dark_mode))),
                        ],
                    ),
                    ft.TextField(
                        value=state.diag_log_query,
                        hint_text="Поиск в журнале...",
                        prefix_icon=ft.Icons.SEARCH,
                        dense=True,
                        width=230,
                        on_change=_on_query_change,
                        **AppTheme.field_style(state.dark_mode),
                    ),
                    count_pill,
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
            ),
            ft.Row(
                controls=[
                    secondary_button("Копировать", _copy_logs, icon=ft.Icons.COPY),
                    secondary_button("Папка логов", _open_logs_folder, icon=ft.Icons.FOLDER_OPEN),
                    ft.TextButton(content="Очистить", icon=ft.Icons.CLEAR_ALL, on_click=_clear_logs),
                ],
                spacing=6,
                wrap=True,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )

    return card_container(
        content=ft.Column(
            controls=[
                filter_bar,
                ft.Container(content=log_text_field, height=260),
            ],
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        title="Журнал событий (Live Logs)",
        icon=cast(str, ft.Icons.RECEIPT_LONG),
        dark_mode=state.dark_mode,
    )


def build_diagnostics_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build system diagnostics and maintenance view with filtered live logs."""
    return ft.Column(
        controls=[
            page_header(
                "Диагностика и журнал",
                "Состояние среды, обслуживание SQLite cache.db и поток событий контроллеров",
                dark_mode=state.dark_mode,
            ),
            _build_diagnostics_kpi_strip(state.dark_mode),
            _build_db_card(state, bridge, page),
            _build_live_logs_card(state, bridge, page),
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )


def _info_chip(title: str, val: str, icon: Any) -> ft.Container:
    """Build a compact diagnostic metadata badge."""
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Icon(_as_icon(icon), size=15, color=AppTheme.PRIMARY),
                ft.Column(
                    controls=[
                        ft.Text(title, size=10, color=AppTheme.TEXT_MUTED),
                        ft.Text(val, size=12, weight=ft.FontWeight.BOLD, font_family=MONO_FONT),
                    ],
                    spacing=1,
                ),
            ],
            spacing=8,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border_radius=6,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.14, ft.Colors.OUTLINE)),
        bgcolor=ft.Colors.with_opacity(0.04, ft.Colors.ON_SURFACE),
    )
