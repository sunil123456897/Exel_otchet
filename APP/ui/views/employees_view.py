"""Employees & Curators View - Swiss Financial Terminal."""

from __future__ import annotations

import re
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card, status_badge
from ui.bridge import BackendBridge


def parse_dnd_paths(raw: str) -> list[str]:
    """Parse drag-and-drop file path strings (including {path with space} tokens)."""
    if not raw or not raw.strip():
        return []
    pattern = r"\{([^}]+)\}|(\S+)"
    matches = re.findall(pattern, raw.strip())
    return [m[0] if m[0] else m[1] for m in matches if m[0] or m[1]]


def build_employees_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the employees management and file bindings view with add/delete tools."""

    search_q = [""]
    only_missing = [False]

    list_container = ft.Container(expand=True)
    count_summary = ft.Text("", size=12, color=ft.Colors.GREY_500)

    # 1. File Picker for Attaching Excel file (Reuse from page services)
    pickers = [s for s in getattr(page, "services", []) if isinstance(s, ft.FilePicker)]
    if pickers:
        emp_file_picker = pickers[0]
    else:
        emp_file_picker = ft.FilePicker()
        if hasattr(page, "services"):
            page.services.append(emp_file_picker)

    new_emp_name = ft.TextField(
        label="ФИО / Имя сотрудника",
        hint_text="Например: Иванов И.И.",
        dense=True,
        width=240,
    )
    new_emp_file = ft.TextField(
        label="Путь к файлу отчета",
        hint_text="Опционально (можно выбрать файл)",
        dense=True,
        expand=True,
    )

    async def _pick_emp_file_async():
        try:
            files = await emp_file_picker.pick_files(
                dialog_title="Выберите отчет сотрудника (.xlsx / .xlsb)",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm"],
            )
            if files and len(files) > 0:
                new_emp_file.value = files[0].path
                page.update()
                state.show_toast("Файл выбран", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка выбора файла: {ex}", "error")

    def _on_pick_file(e: ft.ControlEvent) -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_emp_file_async)
        else:
            try:
                res = emp_file_picker.pick_files(
                    allow_multiple=False, allowed_extensions=["xlsx", "xlsb", "xlsm"]
                )
                if res and len(res) > 0:
                    new_emp_file.value = res[0].path
                    page.update()
            except Exception:
                pass

    def _save_new_employee(e: ft.ControlEvent | None = None) -> None:
        name = (new_emp_name.value or "").strip()
        f_path = (new_emp_file.value or "").strip()
        if not name:
            state.show_toast("Введите имя сотрудника", "warning")
            return
        if bridge.add_employee_with_file(name, f_path):
            new_emp_name.value = ""
            new_emp_file.value = ""
            _update_view()

    new_emp_name.on_submit = lambda e: new_emp_file.focus()
    new_emp_file.on_submit = lambda e: _save_new_employee()

    add_btn = ft.Button(
        content="Сохранить",
        icon=ft.Icons.PERSON_ADD,
        style=ft.ButtonStyle(
            color="#ffffff",
            bgcolor=AppTheme.PRIMARY,
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        on_click=_save_new_employee,
    )

    add_employee_card = card_container(
        content=ft.Row(
            controls=[
                new_emp_name,
                new_emp_file,
                ft.OutlinedButton(
                    content="Выбрать файл",
                    icon=ft.Icons.ATTACH_FILE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                    on_click=_on_pick_file,
                ),
                add_btn,
            ],
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        title="Добавить сотрудника или привязать отчет",
        subtitle="Запись сохраняется в файле APP/employees.yaml",
        icon=ft.Icons.PERSON_ADD_ALT_1,
    )

    def _render_cards() -> list[ft.Control]:
        q = search_q[0].lower().strip()
        filtered = []

        total_files = 0
        missing_count = 0

        for emp_name, files in sorted((state.employees_map or {}).items()):
            total_files += len(files)
            has_files = len(files) > 0
            if not has_files:
                missing_count += 1

            if only_missing[0] and has_files:
                continue
            if q and q not in emp_name.lower():
                continue

            filtered.append((emp_name, files, has_files))

        count_summary.value = (
            f"Показано: {len(filtered)} из {len(state.employees_map or {})} | "
            f"Всего файлов: {total_files} | "
            f"Без отчетов: {missing_count}"
        )

        if not filtered:
            return [
                ft.Container(
                    content=ft.Text(
                        "Сотрудники не найдены по заданному фильтру",
                        color=ft.Colors.GREY_500,
                    ),
                    padding=40,
                    alignment=ft.Alignment.CENTER,
                )
            ]

        cards = []
        for emp_name, files, has_files in filtered:
            file_list_items = []
            for f in files:
                p_str = f.get("path", "") if isinstance(f, dict) else str(f)
                file_list_items.append(
                    ft.Row(
                        controls=[
                            ft.Icon(
                                ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=13, color=AppTheme.PRIMARY
                            ),
                            ft.Text(
                                p_str,
                                size=11,
                                color=ft.Colors.GREY_600,
                                selectable=True,
                                expand=True,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.FOLDER_OPEN,
                                icon_size=16,
                                tooltip="Показать файл в проводнике",
                                on_click=lambda e, path=p_str: bridge.open_folder(path),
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

            def _delete_emp_handler(name=emp_name):
                if bridge.delete_employee(name):
                    _update_view()

            cards.append(
                ft.Container(
                    content=ft.Column(
                        controls=[
                            ft.Row(
                                controls=[
                                    ft.Row(
                                        controls=[
                                            ft.Container(
                                                content=ft.Icon(
                                                    ft.Icons.PERSON, color=AppTheme.PRIMARY, size=16
                                                ),
                                                padding=ft.Padding.all(5),
                                                border_radius=5,
                                                bgcolor=ft.Colors.with_opacity(
                                                    0.1, AppTheme.PRIMARY
                                                ),
                                            ),
                                            ft.Text(emp_name, size=13, weight=ft.FontWeight.BOLD),
                                        ],
                                        spacing=8,
                                    ),
                                    ft.Row(
                                        controls=[
                                            status_chip,
                                            ft.IconButton(
                                                icon=ft.Icons.DELETE_OUTLINE,
                                                icon_size=16,
                                                icon_color=AppTheme.ERROR,
                                                tooltip=f"Удалить сотрудника '{emp_name}'",
                                                on_click=lambda e, fn=_delete_emp_handler: fn(),
                                            ),
                                        ],
                                        spacing=4,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            ft.Divider(
                                height=1, color=ft.Colors.with_opacity(0.06, ft.Colors.ON_SURFACE)
                            ),
                            ft.Column(
                                controls=file_list_items
                                if file_list_items
                                else [
                                    ft.Text(
                                        "Файлы отчетов не привязаны (будет искаться по имени в папках кураторов)",
                                        size=11,
                                        color=ft.Colors.GREY_500,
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
                    bgcolor=ft.Colors.with_opacity(0.02, ft.Colors.ON_SURFACE),
                    border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.OUTLINE)),
                )
            )

        return cards

    def _update_view():
        list_container.content = ft.ListView(controls=_render_cards(), spacing=6, expand=True)
        page.update()

    def _on_search_change(e: ft.ControlEvent) -> None:
        search_q[0] = e.control.value
        _update_view()

    def _on_missing_toggle(e: ft.ControlEvent) -> None:
        only_missing[0] = e.control.value
        _update_view()

    toolbar = ft.Row(
        controls=[
            ft.TextField(
                hint_text="Быстрый поиск сотрудника...",
                prefix_icon=ft.Icons.SEARCH,
                dense=True,
                width=260,
                on_change=_on_search_change,
            ),
            ft.Row(
                controls=[
                    ft.Checkbox(
                        label="Только без отчетов",
                        value=only_missing[0],
                        on_change=_on_missing_toggle,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Обновить список (F5)",
                        icon_size=18,
                        on_click=lambda e: (bridge.refresh_network_and_employees(), _update_view()),
                    ),
                ],
                spacing=8,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    list_container.content = ft.ListView(controls=_render_cards(), spacing=6, expand=True)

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
        icon=ft.Icons.GROUP,
    )

    # Top KPI Metrics Strip
    total_emp = len(state.employees_map or {})
    total_files_count = sum(len(f) for f in (state.employees_map or {}).values())

    kpi_strip = ft.Row(
        controls=[
            stat_card(
                "Сотрудников в базе", total_emp, "Конфигурация", ft.Icons.PEOPLE_ALT, width=200
            ),
            stat_card(
                "Привязано отчетов",
                total_files_count,
                "Файлы Excel",
                ft.Icons.ATTACH_FILE,
                AppTheme.SUCCESS,
                width=200,
            ),
            stat_card(
                "Источник базы",
                "employees.yaml",
                "Локальный файл",
                ft.Icons.FOLDER_SPECIAL,
                ft.Colors.GREY_500,
                width=200,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    return ft.Column(
        controls=[
            kpi_strip,
            add_employee_card,
            emp_list_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
