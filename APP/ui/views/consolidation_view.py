"""Consolidation View (Master Report & Curators) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from typing import Any, cast
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, card_container, hotkey_badge, stat_card, status_badge
from ui.bridge import BackendBridge


def build_consolidation_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the modern consolidation dashboard with rich user experience."""

    # 1. Mode Switcher (День / Период)
    def on_mode_change(e: ft.Event[ft.SegmentedButton]) -> None:
        selected_val = getattr(e.control, "selected", [])
        state.period_mode = "period" in selected_val
        state.notify()

    mode_segmented = ft.SegmentedButton(
        selected=["period" if state.period_mode else "day"],
        allow_multiple_selection=False,
        allow_empty_selection=False,
        on_change=on_mode_change,
        segments=[
            ft.Segment(value="day", label=ft.Text("Один день"), icon=ft.Icons.TODAY),
            ft.Segment(value="period", label=ft.Text("Период"), icon=ft.Icons.DATE_RANGE),
        ],
    )

    # 2. Date Pickers (Dialog controls)
    def _set_target_date(e: ft.Event[ft.DatePicker]) -> None:
        val = getattr(e.control, "value", None)
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.target_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    def _set_start_date(e: ft.Event[ft.DatePicker]) -> None:
        val = getattr(e.control, "value", None)
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.start_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    def _set_end_date(e: ft.Event[ft.DatePicker]) -> None:
        val = getattr(e.control, "value", None)
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.end_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    date_picker_single = ft.DatePicker(
        value=state.target_date,
        on_change=_set_target_date,
    )
    date_picker_start = ft.DatePicker(
        value=state.start_date,
        on_change=_set_start_date,
    )
    date_picker_end = ft.DatePicker(
        value=state.end_date,
        on_change=_set_end_date,
    )

    date_controls: list[ft.Control] = []
    if not state.period_mode:
        date_controls.extend(
            [
                ft.IconButton(
                    icon=ft.Icons.CHEVRON_LEFT,
                    tooltip="Предыдущий день",
                    icon_size=18,
                    on_click=lambda e: state.step_target_date(-1),
                ),
                ft.OutlinedButton(
                    content=f"Дата: {state.target_date.strftime('%d.%m.%Y')}",
                    icon=ft.Icons.CALENDAR_MONTH,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                    on_click=lambda e: page.show_dialog(date_picker_single),
                ),
                ft.IconButton(
                    icon=ft.Icons.CHEVRON_RIGHT,
                    tooltip="Следующий день",
                    icon_size=18,
                    on_click=lambda e: state.step_target_date(1),
                ),
            ]
        )
    else:
        date_controls.extend(
            [
                ft.OutlinedButton(
                    content=f"С: {state.start_date.strftime('%d.%m.%Y')}",
                    icon=ft.Icons.DATE_RANGE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                    on_click=lambda e: page.show_dialog(date_picker_start),
                ),
                ft.OutlinedButton(
                    content=f"По: {state.end_date.strftime('%d.%m.%Y')}",
                    icon=ft.Icons.DATE_RANGE,
                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                    on_click=lambda e: page.show_dialog(date_picker_end),
                ),
            ]
        )

    # 3. Quick Date Presets Row
    presets_row = ft.Row(
        controls=[
            ft.Text("Быстрый выбор:", size=11, color=ft.Colors.GREY_500),
            ft.TextButton("Сегодня", on_click=lambda e: state.set_today()),
            ft.TextButton("Вчера", on_click=lambda e: state.set_yesterday()),
            ft.TextButton(
                "Пятница",
                tooltip="Прошлая пятница (для сборки в понедельник)",
                on_click=lambda e: state.set_last_friday(),
            ),
            ft.TextButton("Этот месяц", on_click=lambda e: state.set_current_month()),
            ft.TextButton("Прошлый месяц", on_click=lambda e: state.set_previous_month()),
        ],
        spacing=4,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    # 4. Curator Selector
    def _on_curator_select(e: ft.Event[ft.Dropdown]) -> None:
        if hasattr(e.control, "value") and e.control.value:
            state.selected_curator = e.control.value
            state.notify()

    curator_dropdown = ft.Dropdown(
        value=state.selected_curator,
        label="Куратор / Тип отчета",
        options=[
            ft.DropdownOption("all", "📊 Общий сводный отчет"),
            ft.DropdownOption("boris", "👤 Отчет куратора: Борис"),
            ft.DropdownOption("ivan", "👤 Отчет куратора: Иван"),
        ],
        on_select=_on_curator_select,
        width=250,
    )

    # 5. Action Launch Button
    launch_btn = ft.Button(
        content=ft.Row(
            controls=[
                ft.Icon(
                    ft.Icons.PLAY_ARROW if not state.is_busy else ft.Icons.HOURGLASS_EMPTY, size=16
                ),
                ft.Text(
                    "Собрать отчет" if not state.is_busy else "Сборка...", weight=ft.FontWeight.BOLD
                ),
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
        disabled=state.is_busy,
        on_click=lambda: bridge.run_consolidation(),
    )

    # Parameters Card
    params_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Row(
                            controls=[mode_segmented, *date_controls],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Row(controls=[curator_dropdown, launch_btn], spacing=10),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
                presets_row,
            ],
            spacing=8,
        ),
        title="Параметры формирования сводного отчета",
        icon=ft.Icons.TUNE,
    )

    # 6. Employees Filter & Discovered List
    emp_map = state.employees_map or {}
    q = (state.employee_filter_query or "").lower().strip()

    filtered_emp = []
    total_files = 0
    missing_count = 0
    present_count = 0

    for emp_name, files in sorted(emp_map.items()):
        file_count = len(files)
        total_files += file_count
        has_files = file_count > 0
        if has_files:
            present_count += 1
        else:
            missing_count += 1

        if state.filter_missing_files_only and has_files:
            continue
        if q and q not in emp_name.lower():
            continue

        filtered_emp.append((emp_name, files, has_files))

    # Top KPI Metrics Strip
    kpi_strip = ft.Row(
        controls=[
            stat_card(
                "Сотрудников всего",
                len(emp_map),
                "В базе конфигурации",
                ft.Icons.PEOPLE_ALT_OUTLINED,
                width=170,
            ),
            stat_card(
                "Файлы найдены",
                present_count,
                f"{total_files} файлов Excel",
                ft.Icons.CHECK_CIRCLE_OUTLINE,
                AppTheme.SUCCESS,
                width=170,
            ),
            stat_card(
                "Нет файлов",
                missing_count,
                "Требуют проверки",
                ft.Icons.WARNING_AMBER_OUTLINED,
                AppTheme.WARNING if missing_count else AppTheme.SUCCESS,
                width=170,
            ),
            stat_card(
                "Период выборки",
                (
                    f"{state.start_date.strftime('%d.%m')} - {state.end_date.strftime('%d.%m.%Y')}"
                    if state.period_mode
                    else state.target_date.strftime("%d.%m.%Y")
                ),
                "Режим: " + ("Период" if state.period_mode else "Один день"),
                ft.Icons.EVENT_AVAILABLE_OUTLINED,
                AppTheme.INFO,
                width=200,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    # Table rows with zebra striping
    emp_rows = []
    for idx, (emp_name, files, has_files) in enumerate(filtered_emp):
        is_even = idx % 2 == 0
        row_bg = (
            ft.Colors.with_opacity(0.03, ft.Colors.ON_SURFACE)
            if not is_even
            else ft.Colors.TRANSPARENT
        )
        emp_rows.append(
            ft.DataRow(
                color=row_bg,
                cells=[
                    ft.DataCell(
                        ft.Row(
                            controls=[
                                ft.Icon(
                                    ft.Icons.CHECK_CIRCLE if has_files else ft.Icons.WARNING_AMBER,
                                    size=14,
                                    color=AppTheme.SUCCESS if has_files else AppTheme.WARNING,
                                ),
                                ft.Text(emp_name, weight=ft.FontWeight.W_500, size=13),
                            ],
                            spacing=6,
                        )
                    ),
                    ft.DataCell(
                        ft.Text(
                            str(len(files)),
                            font_family="JetBrains Mono, Segoe UI, sans-serif",
                            weight=ft.FontWeight.BOLD,
                            size=13,
                        )
                    ),
                    ft.DataCell(
                        status_badge(
                            f"Готов ({len(files)} ф.)" if has_files else "Нет файлов",
                            status_type="success" if has_files else "warning",
                            dark_mode=state.dark_mode,
                        )
                    ),
                ],
            )
        )

    emp_table = ft.DataTable(
        columns=[
            ft.DataColumn(
                label=cast(Any, ft.Text("Сотрудник / Отдел", weight=ft.FontWeight.BOLD, size=12))
            ),
            ft.DataColumn(
                label=cast(Any, ft.Text("Файлов", weight=ft.FontWeight.BOLD, size=12)),
                numeric=True,
            ),
            ft.DataColumn(label=cast(Any, ft.Text("Статус", weight=ft.FontWeight.BOLD, size=12))),
        ],
        rows=emp_rows
        if emp_rows
        else [
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text("Ничего не найдено по фильтру", color=ft.Colors.GREY_500)),
                    ft.DataCell(ft.Text("-")),
                    ft.DataCell(ft.Text("-")),
                ]
            )
        ],
        heading_row_height=36,
        data_row_min_height=36,
        data_row_max_height=40,
        column_spacing=24,
    )

    # Search and Filter Toolbar
    def _on_search_change(e: ft.Event[ft.TextField]) -> None:
        state.employee_filter_query = e.control.value or ""
        state.notify()

    def _on_missing_toggle(e: ft.Event[ft.Checkbox]) -> None:
        state.filter_missing_files_only = bool(e.control.value)
        state.notify()

    table_toolbar = ft.Row(
        controls=[
            ft.TextField(
                value=state.employee_filter_query,
                hint_text="Поиск сотрудника по имени...",
                prefix_icon=ft.Icons.SEARCH,
                dense=True,
                width=240,
                on_change=_on_search_change,
            ),
            ft.Checkbox(
                label="Только без файлов",
                value=state.filter_missing_files_only,
                on_change=_on_missing_toggle,
            ),
            ft.IconButton(
                icon=ft.Icons.REFRESH,
                tooltip="Пересканировать файлы (F5)",
                icon_size=18,
                on_click=lambda: bridge.refresh_network_and_employees(),
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    table_card = card_container(
        content=ft.Column(
            controls=[
                table_toolbar,
                ft.Container(
                    content=ft.ListView(controls=[emp_table], expand=True),
                    height=280,
                ),
            ],
            spacing=10,
        ),
        title=f"Файлы сотрудников ({len(filtered_emp)} из {len(emp_map)})",
        icon=ft.Icons.PEOPLE_OUTLINE,
        subtitle="Проверьте наличие отчетов перед запуском консолидации",
    )

    # 7. Recent Consolidation Sessions Card
    sessions_card = None
    recent_s = getattr(state, "recent_sessions", None) or getattr(state, "recent_outputs", None)
    if recent_s:
        session_rows: list[ft.Control] = []
        for s in recent_s[:5]:
            status_text = s.get("status", "unknown")
            is_ok = status_text == "completed"
            session_rows.append(
                ft.Row(
                    controls=[
                        ft.Icon(
                            ft.Icons.CHECK_CIRCLE if is_ok else ft.Icons.ERROR,
                            size=14,
                            color=AppTheme.SUCCESS if is_ok else AppTheme.ERROR,
                        ),
                        ft.Text(s.get("created_at", "")[:19], size=11, color=ft.Colors.GREY_500),
                        ft.Text(
                            f"Сессия #{s.get('session_id', '')[:8]}",
                            size=12,
                            weight=ft.FontWeight.W_500,
                        ),
                        ft.Text(
                            f"{s.get('total_rows', 0)} строк", size=12, font_family="JetBrains Mono"
                        ),
                        status_badge(
                            "Успешно" if is_ok else status_text,
                            status_type="success" if is_ok else "error",
                            dark_mode=state.dark_mode,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
            )

        sessions_card = card_container(
            content=ft.Column(controls=session_rows, spacing=8),
            title="Недавние сессии консолидации",
            icon=ft.Icons.HISTORY,
        )

    # Assemble View Content
    view_content: list[ft.Control] = [
        kpi_strip,
        params_card,
        table_card,
    ]
    if sessions_card:
        view_content.append(sessions_card)

    return ft.Column(
        controls=view_content,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
