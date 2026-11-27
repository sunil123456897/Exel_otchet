"""Global Ctrl+K Command Palette Dialog for keyboard-first navigation and actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.primitives import close_dialog
from ui.shortcuts import trigger_active_tab_action
from ui.state import AppState
from ui.theme import AppTheme, _as_icon, hotkey_badge


@dataclass(frozen=True)
class CommandItem:
    """Single actionable entry inside the Ctrl+K command palette."""

    title: str
    subtitle: str
    shortcut: str
    icon: str | ft.IconData
    action: Callable[[], None]
    keywords: str = ""


def build_command_items(
    state: AppState,
    bridge: BackendBridge,
    on_nav_change: Callable[[int], None],
    on_toggle_theme: Callable[[], None],
    on_show_shortcuts: Callable[[], None],
) -> list[CommandItem]:
    """Assemble navigation and workflow quick commands for the active app state."""
    items: list[CommandItem] = [
        CommandItem("Сводка: Консолидация отчётов", "Основная сборка Master_Report.xlsx", "Ctrl+1", ft.Icons.TABLE_CHART, lambda: on_nav_change(0), "сводка консоль мастер"),
        CommandItem("Выписки РСЧ", "Сбор банковских выписок за день или период", "Ctrl+2", ft.Icons.ACCOUNT_BALANCE, lambda: on_nav_change(1), "рсч банк выписки"),
        CommandItem("Сверка отчётов", "Сопоставление Master-Report vs РСЧ", "Ctrl+3", ft.Icons.DIFFERENCE, lambda: on_nav_change(2), "сверка расхождения"),
        CommandItem("Универсальный сверщик", "Сопоставление любых двух таблиц Excel/CSV", "Ctrl+4", ft.Icons.COMPARE_ARROWS, lambda: on_nav_change(3), "таблицы маппер"),
        CommandItem("Сотрудники и файлы", "Управление employees.yaml и привязками", "Ctrl+5", ft.Icons.BADGE, lambda: on_nav_change(4), "сотрудники кураторы"),
        CommandItem("Синонимы контрагентов", "Справочник алиасов для автосверки", "Ctrl+6", ft.Icons.LINK, lambda: on_nav_change(5), "синонимы алиасы"),
        CommandItem("Настройки", "Пути, сетевые диски и глубина бэкапов", "Ctrl+7", ft.Icons.TUNE, lambda: on_nav_change(6), "настройки конфиг"),
        CommandItem("Логи и диагностика", "Проверка целостности SQLite, VACUUM и журнал", "Ctrl+8", ft.Icons.TERMINAL, lambda: on_nav_change(7), "логи диагностика база"),
        CommandItem("Дата: Сегодня", "Установить целевую дату на сегодня", "", ft.Icons.TODAY, state.set_today, "дата сегодня"),
        CommandItem("Дата: Вчера", "Установить целевую дату на вчера", "", ft.Icons.HISTORY, state.set_yesterday, "дата вчера"),
        CommandItem("Дата: Прошлая пятница", "Установить дату прошлой пятницы", "", ft.Icons.DATE_RANGE, state.set_last_friday, "дата пятница"),
        CommandItem("Обновить файлы и диски", "Пересканировать диски и сотрудников", "F5", ft.Icons.REFRESH, bridge.refresh_network_and_employees, "обновить диски"),
        CommandItem("Переключить тему", "Светлая / Тёмная тема терминала", "Ctrl+T", ft.Icons.CONTRAST, on_toggle_theme, "тема тёмная светлая"),
        CommandItem("Справка по клавишам", "Открыть список всех сочетаний", "F1", ft.Icons.KEYBOARD, on_show_shortcuts, "справка клавиши"),
    ]
    if state.active_nav_index in (0, 1, 2, 3) and not state.is_busy:
        is_recon = state.active_nav_index in (2, 3)
        items.insert(
            0,
            CommandItem(
                "Запустить сверку на текущей вкладке" if is_recon else "Запустить отчёт на текущей вкладке",
                "Немедленно запустить текущую сборку или сверку",
                "Ctrl+Enter",
                ft.Icons.PLAY_ARROW,
                lambda: trigger_active_tab_action(state, bridge),
                "запуск старт выполнить сверка" if is_recon else "запуск старт собрать выполнить",
            ),
        )
    if state.last_output_path is not None:
        last_p = state.last_output_path

        def _open_last_report() -> None:
            bridge.open_file(last_p)

        items.insert(
            0,
            CommandItem(
                f"Открыть последний отчёт: {last_p.name}",
                str(last_p.parent),
                "",
                ft.Icons.LAUNCH,
                _open_last_report,
                "открыть excel последний",
            ),
        )
    return items


def show_command_palette(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    on_nav_change: Callable[[int], None],
    on_toggle_theme: Callable[[], None],
    on_show_shortcuts: Callable[[], None],
) -> ft.AlertDialog:
    """Open the searchable Ctrl+K quick command palette dialog."""
    all_items = build_command_items(state, bridge, on_nav_change, on_toggle_theme, on_show_shortcuts)
    filtered_items: list[CommandItem] = list(all_items)
    results_list = ft.ListView(spacing=4, height=310, width=520)

    def _run_item(item: CommandItem) -> None:
        close_dialog(page, dlg)
        item.action()

    def _render_rows(query: str) -> None:
        q = query.strip().lower()
        filtered_items.clear()
        for item in all_items:
            haystack = f"{item.title} {item.subtitle} {item.keywords}".lower()
            if not q or q in haystack:
                filtered_items.append(item)

        if not filtered_items:
            results_list.controls = [
                ft.Container(
                    content=ft.Text("Команды не найдены", size=13, color=AppTheme.muted(state.dark_mode)),
                    padding=24,
                    alignment=ft.Alignment.CENTER,
                )
            ]
            return

        def _make_click(cmd: CommandItem) -> Callable[[Any], None]:
            return lambda _e: _run_item(cmd)

        results_list.controls = [
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Icon(_as_icon(item.icon), size=16, color=AppTheme.PRIMARY),
                                ft.Column(
                                    controls=[
                                        ft.Text(
                                            item.title,
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            color=AppTheme.text(state.dark_mode),
                                        ),
                                        ft.Text(item.subtitle, size=11, color=AppTheme.muted(state.dark_mode)),
                                    ],
                                    spacing=1,
                                    expand=True,
                                ),
                            ],
                            spacing=10,
                            expand=True,
                        ),
                        hotkey_badge(item.shortcut) if item.shortcut else ft.Container(),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                border_radius=6,
                border=ft.Border.all(1, AppTheme.border(state.dark_mode)),
                bgcolor=AppTheme.surface(state.dark_mode),
                on_click=_make_click(item),
            )
            for item in filtered_items
        ]

    def _on_search_change(e: ft.Event[ft.TextField]) -> None:
        _render_rows(e.control.value or "")
        page.update()

    def _on_submit(_e: Any) -> None:
        if filtered_items:
            _run_item(filtered_items[0])

    search_box = ft.TextField(
        hint_text="Введите действие или вкладку (Enter — выполнить первую)...",
        prefix_icon=ft.Icons.SEARCH,
        autofocus=True,
        dense=True,
        width=540,
        on_change=_on_search_change,
        on_submit=_on_submit,
        **AppTheme.field_style(state.dark_mode),
    )
    _render_rows("")

    dlg: ft.AlertDialog = ft.AlertDialog(
        title=ft.Row(
            controls=[
                ft.Icon(ft.Icons.KEYBOARD_COMMAND_KEY, color=AppTheme.PRIMARY, size=20),
                ft.Text(
                    "Быстрые команды",
                    weight=ft.FontWeight.BOLD,
                    size=15,
                    color=AppTheme.text(state.dark_mode),
                ),
                hotkey_badge("Ctrl+K"),
            ],
            spacing=8,
        ),
        content=ft.Column(
            controls=[
                search_box,
                ft.Divider(height=1, color=AppTheme.divider(state.dark_mode)),
                results_list,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            tight=True,
            spacing=8,
            width=540,
        ),
        actions=[
            ft.TextButton("Закрыть (Esc)", on_click=lambda _e: close_dialog(page, dlg)),
        ],
        actions_alignment=cast(Any, ft.MainAxisAlignment.END),
    )
    page.show_dialog(dlg)
    return dlg
