"""UI components and state synchronization helpers for Universal Table Mapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, cast

import flet as ft

from ui.components.primitives import inline_metric, secondary_button
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container, status_badge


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
    attrs = (
        (
            "universal_sheet_a",
            "universal_map_name_a",
            "universal_map_amount_a",
            "universal_map_id_a",
            "universal_map_date_a",
        )
        if side.is_file_a
        else (
            "universal_sheet_b",
            "universal_map_name_b",
            "universal_map_amount_b",
            "universal_map_id_b",
            "universal_map_date_b",
        )
    )
    vals = (
        side.sheet_dd.value or None,
        side.col_name_dd.value or None,
        side.col_amt_dd.value or None,
        side.col_id_dd.value or None,
        side.col_date_dd.value or None,
    )
    for attr, val in zip(attrs, vals, strict=True):
        setattr(state, attr, val)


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
    for dd, key in (
        (col_name_dd, "name_col"),
        (col_id_dd, "id_col"),
        (col_date_dd, "date_col"),
    ):
        val = source.get(key)
        dd.value = val if val and val in headers else ""

    amt_val = source.get("amount_col")
    if amt_val and amt_val in headers:
        col_amt_dd.value = amt_val
    else:
        col_amt_dd.value = headers[0] if headers else None


def _read_side_attrs(
    state: AppState, is_file_a: bool
) -> tuple[Optional[Path], list[str], list[str], Optional[str], str, str, dict[str, Optional[str]]]:
    sfx = "a" if is_file_a else "b"
    path = cast(Optional[Path], getattr(state, f"universal_file_{sfx}"))
    sheets_raw = cast(Optional[list[str]], getattr(state, f"universal_sheets_{sfx}"))
    headers = list(cast(list[str], getattr(state, f"universal_cols_{sfx}")))
    saved_sheet = cast(Optional[str], getattr(state, f"universal_sheet_{sfx}"))
    slot = "А" if is_file_a else "Б"
    accent = AppTheme.PRIMARY if is_file_a else AppTheme.SUCCESS
    saved_map: dict[str, Optional[str]] = {
        "name_col": cast(Optional[str], getattr(state, f"universal_map_name_{sfx}")),
        "amount_col": cast(Optional[str], getattr(state, f"universal_map_amount_{sfx}")),
        "id_col": cast(Optional[str], getattr(state, f"universal_map_id_{sfx}")),
        "date_col": cast(Optional[str], getattr(state, f"universal_map_date_{sfx}")),
    }
    return path, list(sheets_raw or ["Лист 1"]), headers, saved_sheet, slot, accent, saved_map


def create_mapper_side_controls(state: AppState, is_file_a: bool) -> MapperSideControls:
    """Build and hydrate all form controls for File A or File B from AppState."""
    path, sheets, headers, saved_sheet, slot, accent, saved_map = _read_side_attrs(state, is_file_a)

    path_text = ft.Text(
        path.name if path else f"Файл {slot} не выбран",
        size=12,
        weight=ft.FontWeight.W_600,
        font_family=MONO_FONT if path else None,
        color=accent if path else AppTheme.muted(state.dark_mode),
        no_wrap=True,
        overflow=ft.TextOverflow.ELLIPSIS,
        tooltip=str(path) if path else None,
        expand=True,
    )
    dd_style = AppTheme.dropdown_style(state.dark_mode)
    sheet_dd = ft.Dropdown(
        label="Лист книги",
        options=[ft.dropdown.Option(s) for s in sheets],
        value=saved_sheet if saved_sheet in sheets else sheets[0],
        dense=True,
        width=155,
        **dd_style,
    )
    col_name_dd = ft.Dropdown(label="Контрагент / Название", dense=True, expand=True, **dd_style)
    col_amt_dd = ft.Dropdown(label="Сумма (Обязательно)", dense=True, expand=True, **dd_style)
    col_id_dd = ft.Dropdown(label="Номер / ID (Опция)", dense=True, expand=True, **dd_style)
    col_date_dd = ft.Dropdown(label="Дата (Опция)", dense=True, expand=True, **dd_style)

    if headers:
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
    on_pick: Callable[[], object] | None,
    side: MapperSideControls,
    *,
    dark_mode: bool = False,
) -> ft.Control:
    """Render file upload + column mapping card for one table side."""
    return card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        secondary_button(
                            btn_text,
                            lambda _e: on_pick() if on_pick else None,
                            icon=ft.Icons.FOLDER_OPEN,
                        ),
                        side.path_text,
                        side.sheet_dd,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=10,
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
        dark_mode=dark_mode,
    )


def build_kpi_strip(last_res: Any, *, dark_mode: bool = False) -> ft.Control:
    """Render top telemetry strip for universal reconciliation."""
    matched_exact = last_res.matched_exact_count if last_res else 0
    matched_fuzzy = last_res.matched_fuzzy_count if last_res else 0
    discrepancies = (
        (last_res.amount_diff_count + last_res.only_in_a_count + last_res.only_in_b_count)
        if last_res
        else 0
    )
    total_a = f"{last_res.total_amount_a:,.2f} ₽" if last_res else "—"
    total_b = f"{last_res.total_amount_b:,.2f} ₽" if last_res else "—"

    return ft.Row(
        controls=[
            inline_metric("Сумма Файл А", total_a, icon=ft.Icons.INPUT, color=AppTheme.PRIMARY, dark_mode=dark_mode),
            inline_metric("Сумма Файл Б", total_b, icon=ft.Icons.OUTPUT, color=AppTheme.SUCCESS, dark_mode=dark_mode),
            inline_metric("Совпало", matched_exact + matched_fuzzy, icon=ft.Icons.DONE_ALL, color=AppTheme.SUCCESS, dark_mode=dark_mode),
            inline_metric(
                "Расхождений",
                discrepancies,
                icon=ft.Icons.WARNING_AMBER,
                color=AppTheme.ERROR if discrepancies > 0 else AppTheme.muted(dark_mode),
                dark_mode=dark_mode,
            ),
        ],
        spacing=10,
        wrap=True,
    )


def build_preset_toolbar(on_preset: Callable[[str], None], *, dark_mode: bool = False) -> ft.Row:
    """Render clean icon-paired preset chips for marketplace and bank workflows."""
    presets: tuple[tuple[str, str, ft.IconData], ...] = (
        ("Wildberries vs 1С", "Wildberries vs 1С", ft.Icons.STORE_MALL_DIRECTORY_OUTLINED),
        ("Ozon vs 1С", "Ozon vs 1С", ft.Icons.LOCAL_SHIPPING_OUTLINED),
        ("Банк vs 1С", "Банковская выписка", ft.Icons.ACCOUNT_BALANCE_OUTLINED),
        ("Автоопределение", "Автоопределение", ft.Icons.AUTO_FIX_HIGH_OUTLINED),
    )

    def _make_click(name: str) -> Callable[[Any], None]:
        return lambda _e: on_preset(name)

    return ft.Row(
        controls=[
            ft.Text("Сценарии:", size=12, weight=ft.FontWeight.W_600, color=AppTheme.muted(dark_mode)),
            *[
                ft.Chip(
                    leading=ft.Icon(icon, size=14, color=AppTheme.PRIMARY),
                    label=ft.Text(label, size=11, color=AppTheme.text(dark_mode)),
                    on_click=_make_click(preset_name),
                )
                for label, preset_name, icon in presets
            ],
        ],
        spacing=8,
        wrap=True,
    )


def _match_row_ctrl(m: Any, idx: int, dark_mode: bool) -> ft.DataRow:
    st_type = "success" if m.status == "EXACT" else ("warning" if m.status == "FUZZY_NAME" else "error")
    badge = status_badge(m.status, st_type, dark_mode=dark_mode)
    name_a = m.row_a.name_val if m.row_a else "—"
    amt_a = f"{m.row_a.amount_val:+,.2f} ₽" if m.row_a else "—"
    name_b = m.row_b.name_val if m.row_b else "—"
    amt_b = f"{m.row_b.amount_val:+,.2f} ₽" if m.row_b else "—"
    delta = f"{m.delta_amount:+,.2f} ₽"
    row_bg = AppTheme.surface_alt(dark_mode) if idx % 2 == 1 else ft.Colors.TRANSPARENT

    txt_col = AppTheme.text(dark_mode)
    return ft.DataRow(
        color=row_bg,
        cells=[
            ft.DataCell(badge),
            ft.DataCell(ft.Text(name_a, size=12, color=txt_col)),
            ft.DataCell(ft.Text(amt_a, size=12, font_family=MONO_FONT, color=txt_col, text_align=ft.TextAlign.RIGHT)),
            ft.DataCell(ft.Text(name_b, size=12, color=txt_col)),
            ft.DataCell(ft.Text(amt_b, size=12, font_family=MONO_FONT, color=txt_col, text_align=ft.TextAlign.RIGHT)),
            ft.DataCell(ft.Text(delta, size=12, weight=ft.FontWeight.BOLD, font_family=MONO_FONT, color=txt_col, text_align=ft.TextAlign.RIGHT)),
        ],
    )


def build_results_preview_card(
    last_res: Any,
    dark_mode: bool = False,
    *,
    state: Any = None,
    page: Any = None,
) -> ft.Control | None:
    """Render filterable DataTable preview of up to 25 universal reconciliation matches."""
    if not (last_res and last_res.matches):
        return None

    only_diffs = [bool(getattr(state, "universal_only_diffs", False)) if state is not None else False]
    table_host = ft.Container()

    def _render_rows() -> None:
        source_matches = list(last_res.matches)
        if only_diffs[0]:
            source_matches = [m for m in source_matches if m.status != "EXACT"]
        visible = source_matches[:25]
        txt_col = AppTheme.text(dark_mode)
        table_host.content = ft.DataTable(
            columns=[
                ft.DataColumn(label=cast(Any, ft.Text("Статус", size=12, weight=ft.FontWeight.BOLD, color=txt_col))),
                ft.DataColumn(label=cast(Any, ft.Text("Файл А: Название", size=12, weight=ft.FontWeight.BOLD, color=txt_col))),
                ft.DataColumn(label=cast(Any, ft.Text("Файл А: Сумма", size=12, weight=ft.FontWeight.BOLD, color=txt_col)), numeric=True),
                ft.DataColumn(label=cast(Any, ft.Text("Файл Б: Название", size=12, weight=ft.FontWeight.BOLD, color=txt_col))),
                ft.DataColumn(label=cast(Any, ft.Text("Файл Б: Сумма", size=12, weight=ft.FontWeight.BOLD, color=txt_col)), numeric=True),
                ft.DataColumn(label=cast(Any, ft.Text("Дельта", size=12, weight=ft.FontWeight.BOLD, color=txt_col)), numeric=True),
            ],
            rows=[_match_row_ctrl(m, idx, dark_mode) for idx, m in enumerate(visible)],
            heading_row_height=36,
            data_row_min_height=36,
            data_row_max_height=40,
        )

    def _toggle_diffs(e: ft.Event[ft.Checkbox]) -> None:
        only_diffs[0] = bool(e.control.value)
        if state is not None:
            state.universal_only_diffs = only_diffs[0]
        _render_rows()
        if page is not None and hasattr(page, "update"):
            page.update()

    _render_rows()

    return card_container(
        content=ft.Column(
            controls=[
                ft.Checkbox(
                    label="Показать только расхождения и неточные совпадения",
                    value=only_diffs[0],
                    label_style=ft.TextStyle(color=AppTheme.text(dark_mode), size=13),
                    on_change=_toggle_diffs,
                ),
                table_host,
            ],
            spacing=8,
        ),
        title="Предпросмотр результатов сверки",
        subtitle="Показаны первые 25 строк. Полный отчет сохранен в папку output/",
        icon=ft.Icons.ANALYTICS,
        dark_mode=dark_mode,
    )
