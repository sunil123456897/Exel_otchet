"""Diagnostics, System Maintenance and Live Logs View - Swiss Financial Terminal."""

from __future__ import annotations

import importlib.metadata
import platform
import sys
from typing import Any, cast

import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_clipboard
from ui.state import AppState
from ui.theme import AppTheme, _as_icon, card_container, stat_card


def _safe_pkg_version(dist_name: str, fallback: str = "Отсутствует") -> str:
    try:
        return importlib.metadata.version(dist_name)
    except Exception:
        return fallback


def _build_diagnostics_kpi_strip() -> ft.Row:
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
            stat_card("Среда Python", python_ver, f"ОС: {os_info[:16]}", cast(str, ft.Icons.TERMINAL), width=170),
            stat_card("Calamine Reader", calamine_ver, "Быстрый парсер Excel", cast(str, ft.Icons.FLASH_ON), AppTheme.SUCCESS, width=170),
            stat_card("OpenPyXL", openpyxl_ver, "Форматирование ячеек", cast(str, ft.Icons.GRID_ON), AppTheme.INFO, width=170),
            stat_card("База SQLite", "cache.db", "WAL-режим включен", cast(str, ft.Icons.STORAGE), ft.Colors.GREY_500, width=180),
        ],
        spacing=10,
        wrap=True,
    )


def _build_db_card(state: AppState, bridge: BackendBridge, page: ft.Page) -> ft.Control:
    db_status_text = ft.Text("Статус базы данных: Не проверялся", size=12)

    def _check_db(_e: Any = None) -> None:
        ok, msg = bridge.check_db_integrity()
        if ok:
            db_status_text.value = "✓ Целостность SQLite: PRAGMA integrity_check пройден (OK)"
            db_status_text.color = AppTheme.SUCCESS
            state.show_toast("База данных в полном порядке", "success")
        else:
            db_status_text.value = f"✗ Ошибка целостности SQLite: {msg}"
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
                        ft.OutlinedButton(
                            content="Проверить целостность БД",
                            icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                            on_click=_check_db,
                        ),
                        ft.Button(
                            content="Оптимизировать базу (VACUUM + Purge)",
                            icon=ft.Icons.CLEANING_SERVICES,
                            style=ft.ButtonStyle(
                                color=ft.Colors.WHITE,
                                bgcolor=AppTheme.PRIMARY,
                                padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                                shape=ft.RoundedRectangleBorder(radius=6),
                            ),
                            disabled=state.is_busy,
                            on_click=lambda _e: bridge.vacuum_db(),
                        ),
                        ft.OutlinedButton(
                            content="Диагностический архив (ZIP)",
                            icon=ft.Icons.FOLDER_ZIP_OUTLINED,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                            tooltip="Собрать обезличенный архив логов и конфигурации для техподдержки",
                            on_click=_export_diag_zip,
                        ),
                    ],
                    spacing=8,
                    wrap=True,
                ),
            ],
            spacing=10,
        ),
        title="Обслуживание локальной базы SQLite (cache.db) и диагностика",
        subtitle="Проверка индексов, очистка сессий старше 14 дней, сжатие БД и выгрузка отчетов для поддержки",
        icon=cast(str, ft.Icons.STORAGE),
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


def _build_live_logs_card(state: AppState, bridge: BackendBridge, page: ft.Page) -> ft.Control:
    log_text_field = ft.TextField(
        multiline=True,
        read_only=True,
        min_lines=10,
        max_lines=14,
        value="\n".join(state.recent_logs)
        if state.recent_logs
        else "Логи запуска и операций формируются...",
        text_size=11,
        text_style=ft.TextStyle(font_family="JetBrains Mono, Consolas, monospace"),
        expand=True,
    )

    def _refresh_live_logs() -> None:
        if getattr(log_text_field, "page", None) is None:
            state.remove_log_listener(_refresh_live_logs)
            return
        log_text_field.value = (
            "\n".join(state.recent_logs)
            if state.recent_logs
            else "Логи запуска и операций формируются..."
        )
        try:
            log_text_field.update()
        except Exception:
            state.remove_log_listener(_refresh_live_logs)

    state.set_log_listener(_refresh_live_logs)

    def _copy_logs(_e: Any = None) -> None:
        text = "\n".join(state.recent_logs) if state.recent_logs else "Нет записей в логе"
        _copy_logs_to_clipboard(page, state, text)

    def _open_logs_folder(_e: Any = None) -> None:
        logs_dir = bridge.app_root / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        bridge.open_folder(logs_dir)

    def _clear_logs(_e: Any = None) -> None:
        state.recent_logs.clear()
        log_text_field.value = ""
        page.update()
        state.show_toast("Окно логов очищено", "info")

    return card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            "События и сообщения контроллеров в реальном времени",
                            size=12,
                            color=ft.Colors.GREY_500,
                        ),
                        ft.Row(
                            controls=[
                                ft.OutlinedButton(
                                    content="Копировать",
                                    icon=ft.Icons.COPY,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                                    on_click=_copy_logs,
                                ),
                                ft.OutlinedButton(
                                    content="Папка логов",
                                    icon=ft.Icons.FOLDER_OPEN,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                                    on_click=_open_logs_folder,
                                ),
                                ft.TextButton(
                                    content="Очистить",
                                    icon=ft.Icons.CLEAR_ALL,
                                    on_click=_clear_logs,
                                ),
                            ],
                            spacing=6,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
                log_text_field,
            ],
            spacing=8,
            expand=True,
        ),
        title="Журнал событий (Live Logs)",
        icon=cast(str, ft.Icons.RECEIPT_LONG),
        expand=True,
    )


def build_diagnostics_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build system diagnostics and maintenance view with export tools."""
    return ft.Column(
        controls=[
            _build_diagnostics_kpi_strip(),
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
                        ft.Text(title, size=10, color=ft.Colors.GREY_500),
                        ft.Text(val, size=12, weight=ft.FontWeight.BOLD),
                    ],
                    spacing=1,
                ),
            ],
            spacing=8,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border_radius=6,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.1, ft.Colors.OUTLINE)),
        bgcolor=ft.Colors.with_opacity(0.04, ft.Colors.ON_SURFACE),
    )
