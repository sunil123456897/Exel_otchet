"""Employees & Curators View - Swiss Financial Terminal."""

from __future__ import annotations

import re
from typing import Any, Callable, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.components.primitives import (
    confirm_dialog,
    empty_state,
    inline_metric,
    page_header,
    primary_button,
    secondary_button,
)
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container, status_badge


def parse_dnd_paths(raw: str) -> list[str]:
    """Parse drag-and-drop file path strings (including {path with space} tokens)."""
    if not raw or not raw.strip():
        return []
    pattern = r"\{([^}]+)\}|(\S+)"
    matches = re.findall(pattern, raw.strip())
    return [m[0] if m[0] else m[1] for m in matches if m[0] or m[1]]


def _build_emp_card(
    emp_name: str,
    files: list[Any],
    has_files: bool,
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
    file_picker: Any,
    on_refresh: Callable[[], None],
) -> ft.Control:
    file_list_items: list[ft.Control] = []
    for f in files:
        p_str = f.get("path", "") if isinstance(f, dict) else str(f)
        file_list_items.append(
            ft.Row(
                controls=[
                    ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=13, color=AppTheme.PRIMARY),
                    ft.Text(
                        p_str,
                        size=11,
                        font_family=MONO_FONT,
                        color=AppTheme.muted(state.dark_mode),
                        selectable=True,
                        expand=True,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        max_lines=1,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.FOLDER_OPEN,
                        icon_size=15,
                        tooltip="Показать файл в проводнике",
                        on_click=lambda _e, path=p_str: bridge.open_folder(path),
                    ),
                ],
                spacing=6,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            )
        )

    status_chip = status_badge(
        f"{len(files)} файл(ов)" if has_files else "Нет файлов",
        status_type="success" if has_files else "warning",
        dark_mode=state.dark_mode,
    )

    async def _attach_file_async() -> None:
        try:
            picked = await file_picker.pick_files(
                dialog_title=f"Привязать отчёт для '{emp_name}'",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm"],
            )
            if picked and len(picked) > 0 and picked[0].path:
                if bridge.add_employee_with_file(emp_name, picked[0].path):
                    on_refresh()
        except Exception as ex:
            state.show_toast(f"Ошибка выбора файла: {ex}", "error")

    def _on_attach(_e: Any = None) -> None:
        if hasattr(page, "run_task"):
            page.run_task(_attach_file_async)

    def _request_delete(_e: Any = None) -> None:
        def _confirm_del() -> None:
            if bridge.delete_employee(emp_name):
                on_refresh()

        confirm_dialog(
            page,
            "Удалить сотрудника",
            f"Удалить '{emp_name}' и его привязки из APP/employees.yaml?",
            "Удалить",
            _confirm_del,
        )

    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Container(
                                    content=ft.Icon(ft.Icons.PERSON, color=AppTheme.PRIMARY, size=15),
                                    padding=ft.Padding.all(5),
                                    border_radius=5,
                                    bgcolor=ft.Colors.with_opacity(0.10, AppTheme.PRIMARY),
                                ),
                                ft.Text(emp_name, size=13, weight=ft.FontWeight.W_600, color=AppTheme.text(state.dark_mode)),
                            ],
                            spacing=8,
                        ),
                        ft.Row(
                            controls=[
                                status_chip,
                                ft.IconButton(
                                    icon=ft.Icons.ATTACH_FILE,
                                    icon_size=16,
                                    icon_color=AppTheme.PRIMARY,
                                    tooltip=f"Привязать файл к '{emp_name}'",
                                    on_click=_on_attach,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_size=16,
                                    icon_color=AppTheme.ERROR,
                                    tooltip=f"Удалить сотрудника '{emp_name}'",
                                    on_click=_request_delete,
                                ),
                            ],
                            spacing=2,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Divider(height=1, color=AppTheme.divider(state.dark_mode)),
                ft.Column(
                    controls=file_list_items
                    if file_list_items
                    else [
                        ft.Text(
                            "Файлы отчетов не привязаны (поиск по имени в папках кураторов)",
                            size=11,
                            color=AppTheme.muted(state.dark_mode),
                            italic=True,
                        )
                    ],
                    spacing=4,
                ),
            ],
            spacing=6,
        ),
        padding=ft.Padding.all(10),
        border_radius=8,
        bgcolor=AppTheme.surface_alt(state.dark_mode) if state.dark_mode else AppTheme.LIGHT_SURFACE_VARIANT,
        border=ft.Border.all(1, AppTheme.border(state.dark_mode)),
    )


def _build_add_employee_card(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
    emp_file_picker: Any,
    on_saved: Callable[[], None],
) -> ft.Control:
    f_style = AppTheme.field_style(state.dark_mode)
    new_emp_name = ft.TextField(
        label="ФИО / Имя сотрудника",
        hint_text="Например: Иванов И.И.",
        dense=True,
        width=220,
        **f_style,
    )
    new_emp_file = ft.TextField(
        label="Путь к файлу отчета",
        hint_text="Опционально (можно выбрать файл)",
        dense=True,
        expand=True,
        **f_style,
    )

    async def _pick_emp_file_async() -> None:
        try:
            files = await emp_file_picker.pick_files(
                dialog_title="Выберите отчет сотрудника (.xlsx / .xlsb)",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm"],
            )
            if files and len(files) > 0 and files[0].path:
                new_emp_file.value = files[0].path
                page.update()
                state.show_toast("Файл выбран", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка выбора файла: {ex}", "error")

    def _on_pick_file(_e: Any = None) -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_emp_file_async)

    def _save_new_employee(_e: Any = None) -> None:
        name = (new_emp_name.value or "").strip()
        f_path = (new_emp_file.value or "").strip()
        if not name:
            state.show_toast("Введите имя сотрудника", "warning")
            return
        if bridge.add_employee_with_file(name, f_path):
            new_emp_name.value = ""
            new_emp_file.value = ""
            on_saved()

    def _focus_new_emp_file(_e: Any = None) -> None:
        if hasattr(page, "run_task"):
            page.run_task(new_emp_file.focus)

    new_emp_name.on_submit = _focus_new_emp_file
    new_emp_file.on_submit = _save_new_employee

    # Note: never use wrap=True with an expand=True child (causes Flutter ParentDataWidget ErrorWidget).
    return card_container(
        content=ft.Row(
            controls=[
                new_emp_name,
                new_emp_file,
                secondary_button("Выбрать файл", _on_pick_file, icon=ft.Icons.ATTACH_FILE),
                primary_button("Сохранить", _save_new_employee, icon=ft.Icons.PERSON_ADD),
            ],
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        title="Добавить сотрудника или привязать отчет",
        subtitle="Запись сохраняется в файле APP/employees.yaml",
        icon=cast(str, ft.Icons.PERSON_ADD_ALT_1),
        dark_mode=state.dark_mode,
    )


def _filter_employees(
    emp_map: dict[str, list[Any]], query: str, only_missing: bool
) -> tuple[list[tuple[str, list[Any], bool]], int, int]:
    q = query.lower().strip()
    filtered: list[tuple[str, list[Any], bool]] = []
    total_files = 0
    missing_count = 0
    for emp_name, files in sorted(emp_map.items()):
        total_files += len(files)
        has_files = len(files) > 0
        if not has_files:
            missing_count += 1
        if (only_missing and has_files) or (q and q not in emp_name.lower()):
            continue
        filtered.append((emp_name, files, has_files))
    return filtered, total_files, missing_count


def build_employees_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the employees management view with in-place search, file attach, and delete confirm."""
    emp_file_picker = get_or_create_file_pickers(page, count=1)[0]
    list_container = ft.Container(expand=True)
    count_summary = ft.Text("", size=12, color=AppTheme.muted(state.dark_mode), font_family=MONO_FONT)

    search_field = ft.TextField(
        value=state.employees_search_query,
        hint_text="Поиск сотрудника...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        width=260,
        **AppTheme.field_style(state.dark_mode),
    )
    missing_checkbox = ft.Checkbox(
        label="Только без отчетов",
        value=state.employees_only_missing,
        label_style=ft.TextStyle(color=AppTheme.text(state.dark_mode), size=13),
    )

    def _render_cards() -> list[ft.Control]:
        emp_map = state.employees_map or {}
        filtered, total_files, missing_count = _filter_employees(
            emp_map, state.employees_search_query, state.employees_only_missing
        )
        count_summary.value = (
            f"Показано: {len(filtered)} из {len(emp_map)}  •  "
            f"Файлов: {total_files}  •  Без отчетов: {missing_count}"
        )
        if not filtered:
            has_filter = bool(state.employees_search_query.strip() or state.employees_only_missing)
            actions = (
                [ft.TextButton("Сбросить фильтры", icon=ft.Icons.RESTART_ALT, on_click=lambda _e: _reset_filters())]
                if has_filter
                else None
            )
            title = "Сотрудники не найдены" if has_filter else "База сотрудников пуста"
            desc = (
                "Измените поисковый запрос или отключите фильтр «Только без отчетов»."
                if has_filter
                else "Добавьте сотрудника через форму выше или нажмите F5 для сканирования."
            )
            return [
                empty_state(
                    ft.Icons.GROUP_OFF if has_filter else ft.Icons.PEOPLE_OUTLINE,
                    title,
                    desc,
                    dark_mode=state.dark_mode,
                    actions=actions,
                    vertical_padding=24,
                )
            ]

        return [
            _build_emp_card(emp_name, files, has_files, state, bridge, page, emp_file_picker, _update_view)
            for emp_name, files, has_files in filtered
        ]

    def _update_view() -> None:
        list_container.content = ft.ListView(controls=_render_cards(), spacing=6, expand=True)
        page.update()

    def _reset_filters() -> None:
        state.employees_search_query = ""
        state.employees_only_missing = False
        search_field.value = ""
        missing_checkbox.value = False
        _update_view()

    def _on_search_change(e: ft.Event[ft.TextField]) -> None:
        state.employees_search_query = e.control.value or ""
        _update_view()

    def _on_missing_toggle(e: ft.Event[ft.Checkbox]) -> None:
        state.employees_only_missing = bool(e.control.value)
        _update_view()

    def _refresh_data(_e: Any = None) -> None:
        bridge.refresh_network_and_employees()
        _update_view()

    search_field.on_change = _on_search_change
    missing_checkbox.on_change = _on_missing_toggle

    toolbar = ft.Row(
        controls=[
            search_field,
            ft.Row(
                controls=[
                    missing_checkbox,
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Обновить список (F5)",
                        icon_size=18,
                        on_click=_refresh_data,
                    ),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    list_container.content = ft.ListView(controls=_render_cards(), spacing=6, expand=True)
    add_employee_card = _build_add_employee_card(state, bridge, page, emp_file_picker, _update_view)

    emp_list_card = card_container(
        content=ft.Column(
            controls=[
                toolbar,
                count_summary,
                ft.Container(content=list_container, height=340),
            ],
            spacing=8,
        ),
        title="Список сотрудников и привязанных отчетов",
        icon=cast(str, ft.Icons.GROUP),
        dark_mode=state.dark_mode,
    )

    emp_values = list((state.employees_map or {}).values())
    total_emp = len(emp_values)
    total_files_count = sum(len(f) for f in emp_values)
    missing_total = sum(1 for f in emp_values if len(f) == 0)

    metrics_strip = ft.Row(
        controls=[
            inline_metric("Сотрудников", total_emp, icon=ft.Icons.PEOPLE_ALT, dark_mode=state.dark_mode),
            inline_metric("Привязано отчетов", total_files_count, icon=ft.Icons.ATTACH_FILE, color=AppTheme.SUCCESS, dark_mode=state.dark_mode),
            inline_metric(
                "Без отчетов",
                missing_total,
                icon=ft.Icons.WARNING_AMBER_OUTLINED,
                color=AppTheme.WARNING if missing_total else AppTheme.SUCCESS,
                dark_mode=state.dark_mode,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    return ft.Column(
        controls=[
            page_header(
                "Сотрудники и привязки",
                "Управление списком сотрудников и путями к файлам отчетов",
                dark_mode=state.dark_mode,
            ),
            metrics_strip,
            add_employee_card,
            emp_list_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
