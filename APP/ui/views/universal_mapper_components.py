"""UI components and state synchronization helpers for Universal Table Mapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, cast

import flet as ft

from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card, status_badge


@dataclass
class MapperSideControls:
    """Grouped controls and state references for one side (File A or File B)."""

    is_file_a: bool
    path_ref: list[Optional[Path]]
    sheets_list: list[str]
    headers_list: list[str]
    path_text: ft.Text
    sheet_dd: ft.Dropdown
    col_name_dd: ft.Dropdown
    col_amt_dd: ft.Dropdown
    col_id_dd: ft.Dropdown
    col_date_dd: ft.Dropdown


def sync_universal_state(state: AppState, side: MapperSideControls) -> None:
    """Persist selected sheet and column mappings in AppState across navigation rebuilds."""
    sheet_val = side.sheet_dd.value or None
    name_val = side.col_name_dd.value or None
    amt_val = side.col_amt_dd.value or None
    id_val = side.col_id_dd.value or None
    date_val = side.col_date_dd.value or None
    if side.is_file_a:
        state.universal_sheet_a = sheet_val
        state.universal_map_name_a = name_val
        state.universal_map_amount_a = amt_val
        state.universal_map_id_a = id_val
        state.universal_map_date_a = date_val
    else:
        state.universal_sheet_b = sheet_val
        state.universal_map_name_b = name_val
        state.universal_map_amount_b = amt_val
        state.universal_map_id_b = id_val
        state.universal_map_date_b = date_val


def populate_dropdowns(
    headers: list[str],
    col_name_dd: ft.Dropdown,
    col_amt_dd: ft.Dropdown,
    col_id_dd: ft.Dropdown,
    col_date_dd: ft.Dropdown,
    auto_map: dict[str, Optional[str]],
    saved_map: dict[str, Optional[str]] | None = None,
) -> None:
    """Populate mapping dropdown options and restore auto-detected or saved values."""
    opts = [ft.dropdown.Option("", text="— Не выбрано —")] + [
        ft.dropdown.Option(h, text=h) for h in headers
    ]
    col_name_dd.options = opts
    col_amt_dd.options = [ft.dropdown.Option(h, text=h) for h in headers]
    col_id_dd.options = opts
    col_date_dd.options = opts

    source = saved_map if saved_map is not None else auto_map
    name_val = source.get("name_col")
    col_name_dd.value = name_val if name_val and name_val in headers else ""

    amt_val = source.get("amount_col")
    if amt_val and amt_val in headers:
        col_amt_dd.value = amt_val
    elif headers:
        col_amt_dd.value = headers[0]
    else:
        col_amt_dd.value = None

    id_val = source.get("id_col")
    col_id_dd.value = id_val if id_val and id_val in headers else ""

    date_val = source.get("date_col")
    col_date_dd.value = date_val if date_val and date_val in headers else ""


def create_mapper_side_controls(state: AppState, is_file_a: bool) -> MapperSideControls:
    """Build and hydrate all form controls for File A or File B from AppState."""
    path = state.universal_file_a if is_file_a else state.universal_file_b
    sheets_raw = state.universal_sheets_a if is_file_a else state.universal_sheets_b
    sheets = list(sheets_raw or ["Лист 1"])
    headers = list(state.universal_cols_a if is_file_a else state.universal_cols_b)
    saved_sheet = state.universal_sheet_a if is_file_a else state.universal_sheet_b
    slot = "А" if is_file_a else "Б"
    accent = AppTheme.PRIMARY if is_file_a else AppTheme.SUCCESS

    path_text = ft.Text(
        path.name if path else f"Файл {slot} не выбран",
        size=12,
        weight=ft.FontWeight.W_600,
        color=accent if path else ft.Colors.GREY_500,
        no_wrap=True,
    )
    sheet_dd = ft.Dropdown(
        label="Лист книги",
        options=[ft.dropdown.Option(s) for s in sheets],
        value=saved_sheet if saved_sheet in sheets else sheets[0],
        dense=True,
        width=180,
    )
    col_name_dd = ft.Dropdown(label="Колонка: Контрагент / Название", dense=True, expand=True)
    col_amt_dd = ft.Dropdown(label="Колонка: Сумма (Обязательно)", dense=True, expand=True)
    col_id_dd = ft.Dropdown(label="Колонка: Номер / ID (Опция)", dense=True, expand=True)
    col_date_dd = ft.Dropdown(label="Колонка: Дата (Опция)", dense=True, expand=True)

    if headers:
        saved_map = {
            "name_col": state.universal_map_name_a if is_file_a else state.universal_map_name_b,
            "amount_col": state.universal_map_amount_a if is_file_a else state.universal_map_amount_b,
            "id_col": state.universal_map_id_a if is_file_a else state.universal_map_id_b,
            "date_col": state.universal_map_date_a if is_file_a else state.universal_map_date_b,
        }
        populate_dropdowns(headers, col_name_dd, col_amt_dd, col_id_dd, col_date_dd, {}, saved_map)

    return MapperSideControls(
        is_file_a=is_file_a,
        path_ref=[path],
        sheets_list=sheets,
        headers_list=headers,
        path_text=path_text,
        sheet_dd=sheet_dd,
        col_name_dd=col_name_dd,
        col_amt_dd=col_amt_dd,
        col_id_dd=col_id_dd,
        col_date_dd=col_date_dd,
    )


def build_file_card(
    title: str,
    subtitle: str,
    btn_text: str,
    icon: Any,
    on_pick: Callable[[], object],
    side: MapperSideControls,
) -> ft.Control:
    """Render file upload + column mapping card for one table side."""
    return card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            content=btn_text,
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: on_pick(),
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        ),
                        side.path_text,
                        side.sheet_dd,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                ft.Row(controls=[side.col_name_dd, side.col_amt_dd], spacing=10),
                ft.Row(controls=[side.col_id_dd, side.col_date_dd], spacing=10),
            ],
            spacing=10,
        ),
        title=title,
        subtitle=subtitle,
        icon=icon,
        expand=True,
    )


def build_kpi_strip(last_res: Any) -> ft.Control:
    """Render top KPI summary cards for universal reconciliation."""
    matched_exact = last_res.matched_exact_count if last_res else 0
    matched_fuzzy = last_res.matched_fuzzy_count if last_res else 0
    discrepancies = (last_res.amount_diff_count + last_res.only_in_a_count + last_res.only_in_b_count) if last_res else 0
    total_a = f"{last_res.total_amount_a:,.2f} ₽" if last_res else "—"
    total_b = f"{last_res.total_amount_b:,.2f} ₽" if last_res else "—"

    return ft.Row(
        controls=[
            stat_card("Сумма Файл А", total_a, "Загружено из А", ft.Icons.INPUT, AppTheme.PRIMARY, width=190),
            stat_card("Сумма Файл Б", total_b, "Загружено из Б", ft.Icons.OUTPUT, AppTheme.SUCCESS, width=190),
            stat_card("Совпало (Точно)", matched_exact + matched_fuzzy, "Идеальные + Нечеткие", ft.Icons.DONE_ALL, AppTheme.SUCCESS, width=190),
            stat_card(
                "Расхождений",
                discrepancies,
                "Требуют внимания",
                ft.Icons.WARNING_AMBER,
                AppTheme.ERROR if discrepancies > 0 else ft.Colors.GREY_500,
                width=190,
            ),
        ],
        spacing=10,
        wrap=True,
    )


def build_preset_toolbar(on_preset: Callable[[str], None]) -> ft.Row:
    """Render quick preset chips for common marketplace/bank workflows."""
    presets = [
        ("🟣 Wildberries vs 1С", "Wildberries vs 1С"),
        ("🔵 Ozon vs 1С", "Ozon vs 1С"),
        ("🟢 Банк vs 1С (Выписка)", "Банковская выписка"),
        ("⚡ Автоопределение", "Автоопределение"),
    ]
    return ft.Row(
        controls=[
            ft.Text("Готовые сценарии:", size=12, weight=ft.FontWeight.W_600, color=ft.Colors.GREY_500),
            *[
                ft.Chip(label=ft.Text(label, size=11), on_click=lambda _e, name=preset_name: on_preset(name))
                for label, preset_name in presets
            ],
        ],
        spacing=8,
        wrap=True,
    )


def build_results_preview_card(last_res: Any, dark_mode: bool = False) -> ft.Control | None:
    """Render DataTable preview of first 8 universal reconciliation matches."""
    if not (last_res and last_res.matches):
        return None
    preview_rows: list[ft.DataRow] = []
    for m in last_res.matches[:8]:
        st_type = "success" if m.status == "EXACT" else ("warning" if m.status == "FUZZY_NAME" else "error")
        badge = status_badge(m.status, st_type, dark_mode=dark_mode)
        name_a = m.row_a.name_val if m.row_a else "—"
        amt_a = f"{m.row_a.amount_val:+,.2f} ₽" if m.row_a else "—"
        name_b = m.row_b.name_val if m.row_b else "—"
        amt_b = f"{m.row_b.amount_val:+,.2f} ₽" if m.row_b else "—"
        delta = f"{m.delta_amount:+,.2f} ₽"

        preview_rows.append(
            ft.DataRow(
                cells=[
                    ft.DataCell(badge),
                    ft.DataCell(ft.Text(name_a, size=12)),
                    ft.DataCell(ft.Text(amt_a, size=12, font_family="JetBrains Mono, Consolas, monospace", text_align=ft.TextAlign.RIGHT)),
                    ft.DataCell(ft.Text(name_b, size=12)),
                    ft.DataCell(ft.Text(amt_b, size=12, font_family="JetBrains Mono, Consolas, monospace", text_align=ft.TextAlign.RIGHT)),
                    ft.DataCell(ft.Text(delta, size=12, weight=ft.FontWeight.BOLD, font_family="JetBrains Mono, Consolas, monospace", text_align=ft.TextAlign.RIGHT)),
                ]
            )
        )

    return card_container(
        content=ft.Column(
            controls=[
                ft.DataTable(
                    columns=[
                        ft.DataColumn(label=cast(Any, ft.Text("Статус"))),
                        ft.DataColumn(label=cast(Any, ft.Text("Файл А: Название"))),
                        ft.DataColumn(label=cast(Any, ft.Text("Файл А: Сумма")), numeric=True),
                        ft.DataColumn(label=cast(Any, ft.Text("Файл Б: Название"))),
                        ft.DataColumn(label=cast(Any, ft.Text("Файл Б: Сумма")), numeric=True),
                        ft.DataColumn(label=cast(Any, ft.Text("Дельта (Расхождение)")), numeric=True),
                    ],
                    rows=preview_rows,
                    heading_row_height=36,
                    data_row_min_height=36,
                    data_row_max_height=40,
                ),
            ],
            spacing=10,
        ),
        title="4. Предпросмотр результатов сверки",
        subtitle=f"Показаны первые {len(preview_rows)} записей. Полный отчет сохранен в папку output/",
        icon=ft.Icons.ANALYTICS,
    )
