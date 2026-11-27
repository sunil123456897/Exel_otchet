"""Consolidation View (Master Report & Curators) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Callable, Mapping, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.primitives import empty_state, inline_metric, page_header, primary_button
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container, status_badge


def _build_date_controls(state: AppState, page: ft.Page) -> tuple[list[ft.Control], ft.Control]:
    def on_mode_change(e: ft.Event[ft.SegmentedButton]) -> None:
        selected_val = getattr(e.control, "selected", [])
        state.period_mode = "period" in selected_val
        state.notify()

    mode_segmented = ft.SegmentedButton(
        selected=["period" if state.period_mode else "day"],
        allow_multiple_selection=False,
        allow_empty_selection=False,
        style=ft.ButtonStyle(
            color=AppTheme.text(state.dark_mode),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        on_change=on_mode_change,
        segments=[
            ft.Segment(
                value="day",
                label=ft.Text("Один день", color=AppTheme.text(state.dark_mode)),
                icon=ft.Icons.TODAY,
            ),
            ft.Segment(
                value="period",
                label=ft.Text("Период", color=AppTheme.text(state.dark_mode)),
                icon=ft.Icons.DATE_RANGE,
            ),
        ],
    )

    def _on_picked(attr: str) -> Callable[[ft.Event[ft.DatePicker]], None]:
        def _handler(e: ft.Event[ft.DatePicker]) -> None:
            val = getattr(e.control, "value", None)
            if isinstance(val, (_dt.date, _dt.datetime)):
                setattr(state, attr, val if isinstance(val, _dt.date) else val.date())
                state.notify()

        return _handler

    date_picker_single = ft.DatePicker(value=state.target_date, on_change=_on_picked("target_date"))
    date_picker_start = ft.DatePicker(value=state.start_date, on_change=_on_picked("start_date"))
    date_picker_end = ft.DatePicker(value=state.end_date, on_change=_on_picked("end_date"))

    if not state.period_mode:
        date_controls: list[ft.Control] = [
            ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, tooltip="Предыдущий день (Alt+←)", icon_size=18, on_click=lambda _e: state.step_target_date(-1)),
            ft.OutlinedButton(
                content=f"Дата: {state.target_date.strftime('%d.%m.%Y')}",
                icon=ft.Icons.CALENDAR_MONTH,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                on_click=lambda _e: page.show_dialog(date_picker_single),
            ),
            ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, tooltip="Следующий день (Alt+→)", icon_size=18, on_click=lambda _e: state.step_target_date(1)),
        ]
    else:
        date_controls = [
            ft.OutlinedButton(
                content=f"С: {state.start_date.strftime('%d.%m.%Y')}",
                icon=ft.Icons.DATE_RANGE,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                on_click=lambda _e: page.show_dialog(date_picker_start),
            ),
            ft.OutlinedButton(
                content=f"По: {state.end_date.strftime('%d.%m.%Y')}",
                icon=ft.Icons.DATE_RANGE,
                style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                on_click=lambda _e: page.show_dialog(date_picker_end),
            ),
        ]
    return date_controls, mode_segmented


def _build_presets_row(state: AppState) -> ft.Control:
    return ft.Row(
        controls=[
            ft.Text("Быстрый выбор:", size=11, color=AppTheme.muted(state.dark_mode)),
            ft.TextButton("Сегодня", on_click=lambda _e: state.set_today()),
            ft.TextButton("Вчера", on_click=lambda _e: state.set_yesterday()),
            ft.TextButton("Пятница", tooltip="Прошлая пятница", on_click=lambda _e: state.set_last_friday()),
            ft.TextButton("Этот месяц", on_click=lambda _e: state.set_current_month()),
            ft.TextButton("Прошлый месяц", on_click=lambda _e: state.set_previous_month()),
        ],
        spacing=4,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )


def _compute_employee_stats(
    emp_map: Mapping[str, list[Any]],
    query: str,
    only_missing: bool,
) -> tuple[list[tuple[str, list[Any], bool]], int, int, int]:
    q = query.lower().strip()
    filtered: list[tuple[str, list[Any], bool]] = []
    total_files = 0
    present_count = 0
    missing_count = 0

    for emp_name, files in sorted(emp_map.items()):
        file_count = len(files)
        total_files += file_count
        has_files = file_count > 0
        if has_files:
            present_count += 1
        else:
            missing_count += 1
        if only_missing and has_files:
            continue
        if q and q not in emp_name.lower():
            continue
        filtered.append((emp_name, files, has_files))

    return filtered, present_count, missing_count, total_files


def _build_emp_table(
    filtered_emp: list[tuple[str, list[Any], bool]],
    dark_mode: bool,
    on_reset_filters: Callable[[], None],
    has_active_filter: bool,
) -> ft.Control:
    if not filtered_emp:
        actions = (
            [ft.TextButton("Сбросить фильтры", icon=ft.Icons.RESTART_ALT, on_click=lambda _e: on_reset_filters())]
            if has_active_filter
            else None
        )
        return empty_state(
            ft.Icons.SEARCH_OFF if has_active_filter else ft.Icons.FOLDER_OFF_OUTLINED,
            "Ничего не найдено по фильтру" if has_active_filter else "Список сотрудников пуст",
            "Измените поисковый запрос или снимите фильтр «Только без файлов»."
            if has_active_filter
            else "Добавьте сотрудников на вкладке «Сотрудники» или нажмите F5 для сканирования.",
            dark_mode=dark_mode,
            actions=actions,
            vertical_padding=24,
        )

    emp_rows = []
    for idx, (emp_name, files, has_files) in enumerate(filtered_emp):
        row_bg = AppTheme.surface_alt(dark_mode) if idx % 2 == 1 else ft.Colors.TRANSPARENT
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
                                ft.Text(emp_name, weight=ft.FontWeight.W_500, size=13, color=AppTheme.text(dark_mode)),
                            ],
                            spacing=8,
                        )
                    ),
                    ft.DataCell(
                        ft.Text(
                            str(len(files)),
                            font_family=MONO_FONT,
                            weight=ft.FontWeight.BOLD,
                            size=13,
                            color=AppTheme.text(dark_mode),
                        )
                    ),
                    ft.DataCell(
                        status_badge(
                            f"Готов ({len(files)})" if has_files else "Нет файлов",
                            status_type="success" if has_files else "warning",
                            dark_mode=dark_mode,
                        )
                    ),
                ],
            )
        )

    table = ft.DataTable(
        columns=[
            ft.DataColumn(label=cast(Any, ft.Text("Сотрудник / Отдел", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode)))),
            ft.DataColumn(label=cast(Any, ft.Text("Файлов", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode))), numeric=True),
            ft.DataColumn(label=cast(Any, ft.Text("Статус", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode)))),
        ],
        rows=emp_rows,
        heading_row_height=36,
        data_row_min_height=36,
        data_row_max_height=40,
        column_spacing=48,
    )
    return ft.ListView(controls=[table], height=min(340, max(160, 44 + 38 * len(emp_rows))))


def _format_session_entry(s: Mapping[str, Any]) -> tuple[bool, str, str, str, str, Path | None]:
    raw_path = s.get("path")
    out_path = raw_path if isinstance(raw_path, Path) else (Path(str(raw_path)) if raw_path else None)
    if "filename" in s or "success" in s:
        is_ok = bool(s.get("success", False))
        label = str(s.get("filename") or s.get("path") or "Отчет")
        time_str = str(s.get("time") or "")
        metric_str = f"{s.get('size_kb', 0)} КБ"
        badge_text = "Успешно" if is_ok else "Ошибка"
        return is_ok, label, time_str, metric_str, badge_text, out_path
    status_text = str(s.get("status", "unknown"))
    is_ok = status_text == "completed"
    label = f"Сессия #{str(s.get('session_id', ''))[:8]}"
    time_str = str(s.get("created_at", ""))[:19]
    metric_str = f"{s.get('total_rows', s.get('file_count', 0))} строк"
    badge_text = "Успешно" if is_ok else status_text
    return is_ok, label, time_str, metric_str, badge_text, None


def _build_sessions_card(state: AppState, bridge: BackendBridge) -> ft.Control | None:
    recent_sessions = getattr(state, "recent_sessions", None)
    recent_outputs = getattr(state, "recent_outputs", None)
    recent_s = recent_sessions or recent_outputs
    if not recent_s:
        return None
    session_rows: list[ft.Control] = []
    for s in recent_s[:5]:
        is_ok, label, time_str, metric_str, badge_text, out_path = _format_session_entry(s)
        right_controls: list[ft.Control] = [
            ft.Text(metric_str, size=12, font_family=MONO_FONT, color=AppTheme.text(state.dark_mode)),
            status_badge(
                badge_text,
                status_type="success" if is_ok else "error",
                dark_mode=state.dark_mode,
            ),
        ]
        if out_path is not None:
            right_controls.extend(
                [
                    ft.IconButton(icon=ft.Icons.LAUNCH, icon_size=15, tooltip="Открыть в Excel", on_click=lambda _e, p=out_path: bridge.open_file(p)),
                    ft.IconButton(icon=ft.Icons.FOLDER_OPEN, icon_size=15, tooltip="Открыть папку", on_click=lambda _e, p=out_path: bridge.open_folder(p)),
                ]
            )

        session_rows.append(
            ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(
                                ft.Icons.CHECK_CIRCLE if is_ok else ft.Icons.ERROR,
                                size=14,
                                color=AppTheme.SUCCESS if is_ok else AppTheme.ERROR,
                            ),
                            ft.Text(time_str, size=11, font_family=MONO_FONT, color=AppTheme.muted(state.dark_mode)),
                            ft.Text(label, size=12, weight=ft.FontWeight.W_500, color=AppTheme.text(state.dark_mode)),
                        ],
                        spacing=8,
                    ),
                    ft.Row(controls=right_controls, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            )
        )
    return card_container(
        content=ft.Column(controls=session_rows, spacing=6),
        title="Недавние сессии и отчёты" if not recent_sessions else "Недавние сессии консолидации",
        icon=ft.Icons.HISTORY,
        dark_mode=state.dark_mode,
    )


def _build_params_card(state: AppState, bridge: BackendBridge, page: ft.Page) -> ft.Control:
    date_controls, mode_segmented = _build_date_controls(state, page)
    presets_row = _build_presets_row(state)

    def _on_curator_select(e: ft.Event[ft.Dropdown]) -> None:
        if hasattr(e.control, "value") and e.control.value:
            state.selected_curator = e.control.value
            state.notify()

    curator_dropdown = ft.Dropdown(
        value=state.selected_curator,
        label="Куратор / Отчет",
        options=[
            ft.DropdownOption("all", "Общий сводный отчет"),
            ft.DropdownOption("boris", "Куратор: Борис"),
            ft.DropdownOption("ivan", "Куратор: Иван"),
        ],
        on_select=_on_curator_select,
        width=265,
        dense=True,
        **AppTheme.dropdown_style(state.dark_mode),
    )

    invalid_period = state.period_mode and state.start_date > state.end_date
    launch_btn = primary_button(
        "Собрать отчет" if not state.is_busy else "Сборка...",
        on_click=lambda _e: bridge.run_consolidation(),
        icon=ft.Icons.PLAY_ARROW if not state.is_busy else ft.Icons.HOURGLASS_EMPTY,
        hotkey="Ctrl+Enter",
        disabled=state.is_busy or invalid_period,
    )

    controls: list[ft.Control] = [
        ft.Row(
            controls=[
                ft.Row(
                    controls=[mode_segmented, *date_controls],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                ),
                ft.Row(controls=[curator_dropdown, launch_btn], spacing=10),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
        ),
        presets_row,
    ]
    if invalid_period:
        controls.append(
            ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=15, color=AppTheme.WARNING),
                        ft.Text(
                            "Дата начала периода позже даты окончания — скорректируйте интервал.",
                            size=12,
                            color=AppTheme.WARNING,
                            weight=ft.FontWeight.W_500,
                        ),
                    ],
                    spacing=6,
                ),
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=6,
                bgcolor=ft.Colors.with_opacity(0.10, AppTheme.WARNING),
            )
        )

    return card_container(
        content=ft.Column(controls=controls, spacing=10),
        title="Параметры формирования сводного отчета",
        icon=ft.Icons.TUNE,
        dark_mode=state.dark_mode,
    )


def build_consolidation_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the modern consolidation dashboard with focus-preserving filtering."""
    emp_map = state.employees_map or {}
    filtered_emp, present_count, missing_count, total_files = _compute_employee_stats(
        emp_map, state.employee_filter_query, state.filter_missing_files_only
    )

    period_label = (
        f"{state.start_date.strftime('%d.%m')} — {state.end_date.strftime('%d.%m.%Y')}"
        if state.period_mode
        else state.target_date.strftime("%d.%m.%Y")
    )
    metrics_strip = ft.Row(
        controls=[
            inline_metric("Сотрудников", len(emp_map), icon=ft.Icons.PEOPLE_ALT_OUTLINED, dark_mode=state.dark_mode),
            inline_metric("С отчетами", f"{present_count} ({total_files} ф.)", icon=ft.Icons.CHECK_CIRCLE_OUTLINE, color=AppTheme.SUCCESS, dark_mode=state.dark_mode),
            inline_metric("Без файлов", missing_count, icon=ft.Icons.WARNING_AMBER_OUTLINED, color=AppTheme.WARNING if missing_count else AppTheme.SUCCESS, dark_mode=state.dark_mode),
            inline_metric("Выборка", period_label, icon=ft.Icons.EVENT_AVAILABLE_OUTLINED, color=AppTheme.INFO, dark_mode=state.dark_mode),
        ],
        spacing=10,
        wrap=True,
    )

    header = page_header(
        "Консолидация отчетов",
        "Сводный мастер-отчет по источникам сотрудников и кураторов",
        dark_mode=state.dark_mode,
    )
    params_card = _build_params_card(state, bridge, page)

    count_badge = status_badge(
        f"Показано {len(filtered_emp)} из {len(emp_map)}",
        status_type="info",
        dark_mode=state.dark_mode,
    )
    count_label = cast(ft.Text, cast(ft.Row, count_badge.content).controls[1])
    table_host = ft.Container()

    search_field = ft.TextField(
        value=state.employee_filter_query,
        hint_text="Поиск сотрудника...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        width=265,
        **AppTheme.field_style(state.dark_mode),
    )
    missing_checkbox = ft.Checkbox(
        label="Только без файлов",
        value=state.filter_missing_files_only,
        label_style=ft.TextStyle(color=AppTheme.text(state.dark_mode), size=13),
    )

    def _refresh_table_in_place() -> None:
        cur_filtered, _, _, _ = _compute_employee_stats(
            emp_map, state.employee_filter_query, state.filter_missing_files_only
        )
        has_filter = bool(state.employee_filter_query.strip() or state.filter_missing_files_only)
        count_label.value = f"Показано {len(cur_filtered)} из {len(emp_map)}"
        table_host.content = _build_emp_table(
            cur_filtered, state.dark_mode, _reset_filters, has_filter
        )
        page.update()

    def _reset_filters() -> None:
        state.employee_filter_query = ""
        state.filter_missing_files_only = False
        search_field.value = ""
        missing_checkbox.value = False
        _refresh_table_in_place()

    def _on_search_change(e: ft.Event[ft.TextField]) -> None:
        state.employee_filter_query = e.control.value or ""
        _refresh_table_in_place()

    def _on_missing_toggle(e: ft.Event[ft.Checkbox]) -> None:
        state.filter_missing_files_only = bool(e.control.value)
        _refresh_table_in_place()

    search_field.on_change = _on_search_change
    missing_checkbox.on_change = _on_missing_toggle
    table_host.content = _build_emp_table(
        filtered_emp,
        state.dark_mode,
        _reset_filters,
        bool(state.employee_filter_query.strip() or state.filter_missing_files_only),
    )

    table_toolbar = ft.Row(
        controls=[
            ft.Row(
                controls=[search_field, missing_checkbox],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Row(
                controls=[
                    count_badge,
                    ft.IconButton(
                        icon=ft.Icons.REFRESH,
                        tooltip="Пересканировать файлы (F5)",
                        icon_size=18,
                        on_click=lambda _e: bridge.refresh_network_and_employees(),
                    ),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    table_card = card_container(
        content=ft.Column(controls=[table_toolbar, table_host], spacing=10),
        title="Файлы сотрудников",
        icon=ft.Icons.PEOPLE_OUTLINE,
        subtitle="Проверьте наличие отчетов перед запуском консолидации",
        dark_mode=state.dark_mode,
    )

    view_content: list[ft.Control] = [header, metrics_strip, params_card, table_card]
    sessions_card = _build_sessions_card(state, bridge)
    if sessions_card:
        view_content.append(sessions_card)

    return ft.Column(
        controls=view_content,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
