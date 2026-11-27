"""Settings and Configuration View - Swiss Financial Terminal."""

from __future__ import annotations

import re
from typing import Any
import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.components.primitives import page_header, primary_button, secondary_button
from ui.state import AppState
from ui.theme import AppTheme, card_container

_DRIVE_RE = re.compile(r"^[A-Z]$")


def _parse_drives(raw: str) -> tuple[list[str] | None, str | None]:
    tokens = [d.strip().rstrip(":").upper() for d in raw.split(",") if d.strip()]
    invalid = [t for t in tokens if not _DRIVE_RE.match(t)]
    if invalid:
        return None, f"Укажите однобуквенные диски (A–Z), некорректно: {', '.join(invalid)}"
    return tokens, None


def _parse_backup_keep(raw: str) -> tuple[int | None, str | None]:
    txt = raw.strip()
    if not txt:
        return 10, None
    try:
        val = int(txt)
    except ValueError:
        return None, "Введите целое число от 1 до 100"
    if not (1 <= val <= 100):
        return None, "Допустимое значение: от 1 до 100"
    return val, None


def build_settings_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build settings and configuration panel with pickers and inline validation."""
    paths_cfg = bridge.get_paths_config()
    network_cfg = bridge.get_network_config()
    backup_cfg = bridge.get_backup_config()
    master_picker, output_dir_picker = get_or_create_file_pickers(page, count=2)

    f_style = AppTheme.field_style(state.dark_mode)
    master_path_field = ft.TextField(
        label="Имя / Путь к итоговому Master_Report.xlsx",
        value=str(paths_cfg.get("master_file", "Master_Report.xlsx")),
        hint_text="Master_Report.xlsx или полный путь",
        dense=True,
        expand=True,
        **f_style,
    )
    output_dir_field = ft.TextField(
        label="Папка для сохранения отчетов",
        value=str(paths_cfg.get("output_dir", "output")),
        hint_text="output",
        dense=True,
        expand=True,
        **f_style,
    )
    backup_keep_field = ft.TextField(
        label="Глубина бэкапов (1–100)",
        value=str(backup_cfg.get("excel_keep", 10)),
        hint_text="10",
        dense=True,
        width=240,
        **f_style,
    )
    drives_field = ft.TextField(
        label="Сетевые диски (A–Z, через запятую)",
        value=", ".join(network_cfg.get("drive_letters", ["Q", "Z"])),
        hint_text="Q, Z",
        dense=True,
        width=310,
        **f_style,
    )

    async def _pick_master_file_async() -> None:
        try:
            files = await master_picker.pick_files(
                dialog_title="Выберите Master_Report.xlsx",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm"],
            )
            if files and len(files) > 0 and files[0].path:
                master_path_field.value = files[0].path
                page.update()
        except Exception as ex:
            state.show_toast(f"Ошибка выбора файла: {ex}", "error")

    async def _pick_output_dir_async() -> None:
        try:
            selected = await output_dir_picker.get_directory_path(
                dialog_title="Выберите папку для сохранения отчетов"
            )
            if selected:
                output_dir_field.value = selected
                page.update()
        except Exception as ex:
            state.show_toast(f"Ошибка выбора папки: {ex}", "error")

    def _save_settings(_e: Any = None) -> None:
        backup_keep_field.error = None
        drives_field.error = None

        keep_val, keep_err = _parse_backup_keep(backup_keep_field.value or "")
        drives_val, drives_err = _parse_drives(drives_field.value or "")
        if keep_err:
            backup_keep_field.error = keep_err
        if drives_err:
            drives_field.error = drives_err
        if keep_val is None or drives_val is None:
            page.update()
            state.show_toast("Исправьте выделенные поля настроек", "warning")
            return

        ok = bridge.save_app_settings(
            master_file=(master_path_field.value or "").strip(),
            output_dir=(output_dir_field.value or "").strip(),
            backup_keep=keep_val,
            drive_letters=drives_val,
        )
        page.update()
        state.show_toast(
            "Настройки сохранены в config.yaml" if ok else "Ошибка сохранения настроек",
            "success" if ok else "error",
        )

    def _open_config_folder(_e: Any = None) -> None:
        bridge.open_folder(bridge.config_path.parent)

    def _reset_defaults(_e: Any = None) -> None:
        master_path_field.value = "Master_Report.xlsx"
        output_dir_field.value = "output"
        backup_keep_field.value = "10"
        drives_field.value = "Q, Z"
        backup_keep_field.error = None
        drives_field.error = None
        page.update()
        state.show_toast("Значения сброшены к стандартным", "info")

    paths_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        master_path_field,
                        ft.IconButton(
                            icon=ft.Icons.FILE_OPEN,
                            tooltip="Выбрать файл",
                            on_click=lambda _e: page.run_task(_pick_master_file_async)
                            if hasattr(page, "run_task")
                            else None,
                        ),
                        output_dir_field,
                        ft.IconButton(
                            icon=ft.Icons.FOLDER_OPEN,
                            tooltip="Выбрать папку",
                            on_click=lambda _e: page.run_task(_pick_output_dir_async)
                            if hasattr(page, "run_task")
                            else None,
                        ),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(controls=[backup_keep_field, drives_field], spacing=12, wrap=True),
                ft.Divider(height=1, color=AppTheme.divider(state.dark_mode)),
                ft.Row(
                    controls=[
                        primary_button("Сохранить настройки", _save_settings, icon=ft.Icons.SAVE),
                        ft.Row(
                            controls=[
                                secondary_button(
                                    "Папка с конфигурацией",
                                    _open_config_folder,
                                    icon=ft.Icons.FOLDER_OPEN,
                                ),
                                ft.TextButton(
                                    content="Сбросить",
                                    icon=ft.Icons.RESTORE,
                                    on_click=_reset_defaults,
                                ),
                            ],
                            spacing=8,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=12,
        ),
        title="Параметры путей, сетевых дисков и резервирования",
        subtitle="Конфигурация считывается и сохраняется в файле APP/config.yaml",
        icon=ft.Icons.TUNE,
        dark_mode=state.dark_mode,
    )

    muted = AppTheme.muted(state.dark_mode)
    info_card = card_container(
        content=ft.Column(
            controls=[
                ft.Text(
                    "• Ротационный бэкап: перед перезаписью Master_Report.xlsx сохраняется защищенная копия в backups/.",
                    size=12,
                    color=muted,
                ),
                ft.Text(
                    "• Устойчивость к сбоям SMB: недоступный сетевой диск изолируется по таймауту и не блокирует интерфейс.",
                    size=12,
                    color=muted,
                ),
                ft.Text(
                    "• Локальное хранилище SQLite WAL: данные сессий и алиасы остаются на рабочей машине без отправки наружу.",
                    size=12,
                    color=muted,
                ),
            ],
            spacing=6,
        ),
        title="Гарантии надежности и сохранности данных",
        icon=ft.Icons.SECURITY,
        dark_mode=state.dark_mode,
    )

    return ft.Column(
        controls=[
            page_header(
                "Настройки",
                "Пути к файлам отчетов, сетевые диски и политика резервного копирования",
                dark_mode=state.dark_mode,
            ),
            paths_card,
            info_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
