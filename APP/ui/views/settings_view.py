"""Settings and Configuration View - Swiss Financial Terminal."""

from __future__ import annotations

import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card
from ui.bridge import BackendBridge


def build_settings_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build settings and configuration panel with structured cards."""

    cfg = bridge.cfg_ctl.config if hasattr(bridge, "cfg_ctl") else {}
    paths_cfg = cfg.get("paths", {})
    network_cfg = cfg.get("network", {})
    backup_cfg = cfg.get("backup", {})

    master_path_field = ft.TextField(
        label="Имя / Путь к итоговому Master_Report.xlsx",
        value=str(paths_cfg.get("master_file", "Master_Report.xlsx")),
        hint_text="Master_Report.xlsx или полный путь",
        dense=True,
        expand=True,
    )

    output_dir_field = ft.TextField(
        label="Папка для сохранения отчетов",
        value=str(paths_cfg.get("output_dir", "output")),
        hint_text="output",
        dense=True,
        expand=True,
    )

    backup_keep_field = ft.TextField(
        label="Количество резервных копий (бэкапов)",
        value=str(backup_cfg.get("excel_keep", 10)),
        hint_text="10",
        dense=True,
        width=220,
    )

    drives_field = ft.TextField(
        label="Сетевые диски для проверки (через запятую)",
        value=", ".join(network_cfg.get("drive_letters", ["Q", "Z"])),
        hint_text="Q, Z",
        dense=True,
        width=260,
    )

    def _save_settings(e: ft.ControlEvent) -> None:
        try:
            cfg.setdefault("paths", {})["master_file"] = master_path_field.value.strip()
            cfg.setdefault("paths", {})["output_dir"] = output_dir_field.value.strip()
            cfg.setdefault("backup", {})["excel_keep"] = int(backup_keep_field.value.strip() or 10)

            drives = [d.strip().upper() for d in drives_field.value.split(",") if d.strip()]
            cfg.setdefault("network", {})["drive_letters"] = drives

            bridge.cfg_ctl.save_config(cfg)
            state.show_toast("Настройки успешно сохранены в config.yaml", "success")
            bridge.refresh_network_and_employees()
        except Exception as err:
            state.show_toast(f"Ошибка сохранения настроек: {err}", "error")

    def _open_config_folder(e: ft.ControlEvent) -> None:
        bridge.open_folder(bridge.config_path.parent)

    def _reset_defaults(e: ft.ControlEvent) -> None:
        master_path_field.value = "Master_Report.xlsx"
        output_dir_field.value = "output"
        backup_keep_field.value = "10"
        drives_field.value = "Q, Z"
        page.update()
        state.show_toast("Значения сброшены к стандартным", "info")

    paths_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(controls=[master_path_field, output_dir_field], spacing=10),
                ft.Row(controls=[backup_keep_field, drives_field], spacing=10),
                ft.Divider(height=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
                ft.Row(
                    controls=[
                        ft.Button(
                            content="Сохранить настройки",
                            icon=ft.Icons.SAVE,
                            style=ft.ButtonStyle(
                                color="#ffffff",
                                bgcolor=AppTheme.PRIMARY,
                                padding=ft.Padding.symmetric(horizontal=20, vertical=12),
                                shape=ft.RoundedRectangleBorder(radius=6),
                            ),
                            on_click=_save_settings,
                        ),
                        ft.Row(
                            controls=[
                                ft.OutlinedButton(
                                    content="Папка с конфигурацией",
                                    icon=ft.Icons.FOLDER_OPEN,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                                    on_click=_open_config_folder,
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
                    wrap=True,
                ),
            ],
            spacing=12,
        ),
        title="Параметры путей, сетевых дисков и резервирования",
        subtitle="Конфигурация считывается и сохраняется в файле APP/config.yaml",
        icon=ft.Icons.TUNE,
    )

    info_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.SECURITY, color=AppTheme.PRIMARY, size=16),
                        ft.Text(
                            "Гарантии надежности и сохранности данных:",
                            size=13,
                            weight=ft.FontWeight.BOLD,
                        ),
                    ],
                    spacing=8,
                ),
                ft.Text(
                    "• Автоматический ротационный бэкап: при каждой сборке отчета создается защищенная копия в backups/.",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                ft.Text(
                    "• Устойчивость к сбоям сети: если диск Q: или Z: отключился, приложение изолирует ошибку и не блокирует интерфейс.",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
                ft.Text(
                    "• Локальная база SQLite: все сессии и кэш обрабатываются локально без передачи коммерческих данных во внешнюю сеть.",
                    size=12,
                    color=ft.Colors.GREY_600,
                ),
            ],
            spacing=6,
        ),
        title="Справка по безопасности и архитектуре",
        icon=ft.Icons.INFO_OUTLINE,
    )

    kpi_strip = ft.Row(
        controls=[
            stat_card("Конфигурация", "config.yaml", "Папка APP/", ft.Icons.SETTINGS, width=190),
            stat_card(
                "Сетевые диски",
                ", ".join(network_cfg.get("drive_letters", ["Q"])),
                "Автопроверка каждые 15с",
                ft.Icons.CLOUD_SYNC,
                AppTheme.INFO,
                width=190,
            ),
            stat_card(
                "Глубина бэкапов",
                f"{backup_cfg.get('excel_keep', 10)} шт.",
                "Папка backups/",
                ft.Icons.BACKUP,
                AppTheme.SUCCESS,
                width=190,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    return ft.Column(
        controls=[
            kpi_strip,
            paths_card,
            info_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
