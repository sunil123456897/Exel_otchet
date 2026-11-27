"""Universal Table Mapper & Multi-Source Reconciliation View."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft

from core.services.pipelines import TableSourceSpec
from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.components.primitives import page_header, primary_button
from ui.state import AppState
from ui.theme import AppTheme, card_container
from ui.views.universal_mapper_components import (
    MapperSideControls,
    build_file_card,
    build_kpi_strip,
    build_preset_toolbar,
    build_results_preview_card,
    create_mapper_side_controls,
    populate_dropdowns,
    sync_universal_state,
)


def _apply_file_inspection(
    state: AppState,
    bridge: BackendBridge,
    side: MapperSideControls,
    path: Path,
    sheet_name: str | None = None,
) -> list[str]:
    s_names, hdrs, auto_m = bridge.inspect_universal_file(path, sheet_name)
    if sheet_name is None:
        resolved_sheets = s_names or ["Лист 1"]
        side.sheets_list.clear()
        side.sheets_list.extend(resolved_sheets)
        if side.is_file_a:
            state.universal_sheets_a = list(resolved_sheets)
        else:
            state.universal_sheets_b = list(resolved_sheets)
        side.sheet_dd.options = [ft.dropdown.Option(s) for s in resolved_sheets]
        side.sheet_dd.value = resolved_sheets[0]

    side.headers_list.clear()
    side.headers_list.extend(hdrs)
    if side.is_file_a:
        state.universal_cols_a = list(hdrs)
    else:
        state.universal_cols_b = list(hdrs)

    populate_dropdowns(
        hdrs, side.col_name_dd, side.col_amt_dd, side.col_id_dd, side.col_date_dd, auto_m
    )
    sync_universal_state(state, side)
    return hdrs


def _wire_side_events(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    side: MapperSideControls,
) -> None:
    def _on_sheet(_e: Any) -> None:
        p = side.path_ref[0]
        if p is not None and p.exists():
            _apply_file_inspection(state, bridge, side, p, side.sheet_dd.value)
        else:
            sync_universal_state(state, side)
        page.update()

    def _on_col(_e: Any) -> None:
        sync_universal_state(state, side)

    side.sheet_dd.on_select = _on_sheet
    for dd in (side.col_name_dd, side.col_amt_dd, side.col_id_dd, side.col_date_dd):
        dd.on_select = _on_col


async def _pick_table_file_async(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    picker: Any,
    side: MapperSideControls,
    is_file_a: bool,
) -> None:
    slot_label = "А" if is_file_a else "Б"
    try:
        files = await picker.pick_files(
            dialog_title=f"Выберите таблицу (Файл {slot_label})",
            allow_multiple=False,
            allowed_extensions=["xlsx", "xlsb", "xlsm", "csv"],
        )
        if not (files and len(files) > 0 and files[0].path):
            return
        p = Path(files[0].path)
        side.path_ref[0] = p
        if is_file_a:
            state.universal_file_a = p
            side.path_text.color = AppTheme.PRIMARY
        else:
            state.universal_file_b = p
            side.path_text.color = AppTheme.SUCCESS
        side.path_text.value = p.name
        hdrs = _apply_file_inspection(state, bridge, side, p)
        page.update()
        state.show_toast(
            f"Файл {slot_label} загружен: {p.name} ({len(hdrs)} колонок)", "info"
        )
    except Exception as ex:
        state.show_toast(f"Ошибка чтения Файла {slot_label}: {ex}", "error")


_PRESET_RULES: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "Wildberries vs 1С": ("1.00", ("контрагент", "покупатель", "получатель", "wb", "артикул"), ("итого", "к перечислению", "сумма", "приход")),
    "Ozon vs 1С": ("1.00", ("контрагент", "покупатель", "отправление", "ozon"), ("начислено", "итого", "сумма")),
    "Банковская выписка": ("0.00", ("плательщик", "получатель", "контрагент", "клиент"), ("приход", "дебет", "кредит", "сумма")),
    "Автоопределение": ("0.00", ("контрагент", "наименование", "клиент", "название"), ("сумма", "итого", "amount")),
}


def _find_matching_header(headers: list[str], keywords: tuple[str, ...]) -> str | None:
    for kw in keywords:
        for hdr in headers:
            if kw in hdr.lower():
                return hdr
    return None


def _apply_preset_to_sides(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    sides: tuple[MapperSideControls, MapperSideControls],
    preset_name: str,
    tolerance_input: ft.TextField | None = None,
) -> None:
    tol_default, name_hints, amt_hints = _PRESET_RULES.get(
        preset_name, ("0.00", ("контрагент", "наименование"), ("сумма", "итого"))
    )
    state.universal_tolerance = tol_default
    if tolerance_input is not None:
        tolerance_input.value = tol_default

    for side in sides:
        if side.path_ref[0] and side.path_ref[0].exists():
            _apply_file_inspection(state, bridge, side, side.path_ref[0], side.sheet_dd.value)
        if not side.headers_list:
            continue
        preset_map: dict[str, str | None] = {
            "name_col": _find_matching_header(side.headers_list, name_hints),
            "amount_col": _find_matching_header(side.headers_list, amt_hints),
            "id_col": _find_matching_header(side.headers_list, ("id", "номер", "инн", "артикул")),
            "date_col": _find_matching_header(side.headers_list, ("дата", "date", "период")),
        }
        populate_dropdowns(
            side.headers_list,
            side.col_name_dd,
            side.col_amt_dd,
            side.col_id_dd,
            side.col_date_dd,
            preset_map,
        )
        sync_universal_state(state, side)

    state.show_toast(f"Применен пресет: {preset_name} (допуск {tol_default} ₽)", "info")
    page.update()


def _to_table_spec(path: Path, side: MapperSideControls) -> TableSourceSpec:
    return TableSourceSpec(
        file_path=path,
        sheet_name=side.sheet_dd.value,
        name_col=side.col_name_dd.value or None,
        amt_col=side.col_amt_dd.value or "",
        id_col=side.col_id_dd.value or None,
        date_col=side.col_date_dd.value or None,
    )


def _run_mapper_reconciliation(
    state: AppState,
    bridge: BackendBridge,
    side_a: MapperSideControls,
    side_b: MapperSideControls,
    tolerance_input: ft.TextField,
) -> None:
    path_a = side_a.path_ref[0]
    path_b = side_b.path_ref[0]
    if not path_a or not path_a.exists():
        state.show_toast("Выберите Файл А", "warning")
        return
    if not path_b or not path_b.exists():
        state.show_toast("Выберите Файл Б", "warning")
        return
    if not side_a.col_amt_dd.value:
        state.show_toast("Укажите колонку суммы для Файла А", "warning")
        return
    if not side_b.col_amt_dd.value:
        state.show_toast("Укажите колонку суммы для Файла Б", "warning")
        return

    bridge.run_universal_reconciliation_task(
        source_a=_to_table_spec(path_a, side_a),
        source_b=_to_table_spec(path_b, side_b),
        tolerance=str(tolerance_input.value or "0.00").strip(),
    )


def build_universal_mapper_view(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
) -> ft.Control:
    """Build the Universal Table Mapper & Reconciliation View."""
    picker_a, picker_b = get_or_create_file_pickers(page, count=2)
    side_a = create_mapper_side_controls(state, is_file_a=True)
    side_b = create_mapper_side_controls(state, is_file_a=False)
    _wire_side_events(page, state, bridge, side_a)
    _wire_side_events(page, state, bridge, side_b)

    tolerance_input = ft.TextField(
        label="Погрешность суммы (₽)",
        value=state.universal_tolerance or "0.00",
        dense=True,
        width=240,
        prefix_icon=ft.Icons.TUNE,
        on_change=lambda e: setattr(state, "universal_tolerance", str(e.control.value or "0.00")),
        **AppTheme.field_style(state.dark_mode),
    )

    card_a = build_file_card(
        title="Исходная таблица (Файл А)",
        subtitle="Реестр продаж, 1С, маркетплейс или банк",
        btn_text="Выбрать Файл А",
        icon=ft.Icons.FILE_PRESENT,
        on_pick=lambda: page.run_task(
            _pick_table_file_async, page, state, bridge, picker_a, side_a, True
        )
        if hasattr(page, "run_task")
        else None,
        side=side_a,
        dark_mode=state.dark_mode,
    )
    card_b = build_file_card(
        title="Контрольная таблица (Файл Б)",
        subtitle="Выписка банка, платежи, акт сверки или накладные",
        btn_text="Выбрать Файл Б",
        icon=ft.Icons.FACT_CHECK,
        on_pick=lambda: page.run_task(
            _pick_table_file_async, page, state, bridge, picker_b, side_b, False
        )
        if hasattr(page, "run_task")
        else None,
        side=side_b,
        dark_mode=state.dark_mode,
    )

    run_btn = primary_button(
        "Запустить сопоставление" if not state.is_busy else "Сопоставление...",
        on_click=lambda _e: _run_mapper_reconciliation(
            state, bridge, side_a, side_b, tolerance_input
        ),
        icon=ft.Icons.PLAY_ARROW if not state.is_busy else ft.Icons.HOURGLASS_EMPTY,
        hotkey="Ctrl+Enter",
        disabled=state.is_busy,
    )

    actions_card = card_container(
        content=ft.Column(
            controls=[
                build_preset_toolbar(
                    lambda preset: _apply_preset_to_sides(
                        page, state, bridge, (side_a, side_b), preset, tolerance_input
                    ),
                    dark_mode=state.dark_mode,
                ),
                ft.Divider(height=1, color=AppTheme.divider(state.dark_mode)),
                ft.Row(
                    controls=[tolerance_input, run_btn],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                ),
            ],
            spacing=10,
        ),
        title="Настройки сопоставления и запуск",
        subtitle="Сопоставление сумм, артикулов и нечетких названий компаний",
        icon=ft.Icons.SETTINGS_APPLICATIONS,
        dark_mode=state.dark_mode,
    )

    # Keep exact view.controls indices [0]=header+KPIs, [1]=cards_row, [2]=actions_card, [3]=preview.
    top_band = ft.Column(
        controls=[
            page_header(
                "Универсальный сверщик таблиц",
                "Сопоставление произвольных Excel и CSV файлов без привязки к шаблону",
                dark_mode=state.dark_mode,
            ),
            build_kpi_strip(state.universal_last_result, dark_mode=state.dark_mode),
        ],
        spacing=10,
    )

    layout_controls: list[ft.Control] = [
        top_band,
        ft.Row(controls=[card_a, card_b], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
        actions_card,
    ]
    results_card = build_results_preview_card(
        state.universal_last_result,
        dark_mode=state.dark_mode,
        state=state,
        page=page,
    )
    if results_card:
        layout_controls.append(results_card)

    return ft.Column(
        controls=layout_controls,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
