"""Universal Table Mapper & Multi-Source Reconciliation View.

Provides interactive mapping between ANY two tabular files (Excel / CSV).
Allows e-commerce (Wildberries / Ozon vs 1C), bank vs invoices, inventory vs ledger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft

from core.services.pipelines import TableSourceSpec
from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.state import AppState
from ui.theme import AppTheme, card_container, hotkey_badge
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


def _apply_preset_to_sides(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    sides: tuple[MapperSideControls, MapperSideControls],
    preset_name: str,
) -> None:
    state.show_toast(f"Применен пресет: {preset_name}", "info")
    for side in sides:
        if side.path_ref[0]:
            _apply_file_inspection(state, bridge, side, side.path_ref[0], side.sheet_dd.value)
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
        label="Допустимая погрешность (₽)",
        value=state.universal_tolerance or "0.00",
        dense=True,
        width=180,
        prefix_icon=ft.Icons.TUNE,
        on_change=lambda e: setattr(state, "universal_tolerance", str(e.control.value or "0.00")),
    )

    card_a = build_file_card(
        title="1. Исходная таблица (Файл А)",
        subtitle="Загрузите реестр продаж, 1С, Wildberries, склад или банк",
        btn_text="Выбрать Файл А",
        icon=ft.Icons.FILE_PRESENT,
        on_pick=lambda: page.run_task(
            _pick_table_file_async, page, state, bridge, picker_a, side_a, True
        )
        if hasattr(page, "run_task")
        else None,
        side=side_a,
    )
    card_b = build_file_card(
        title="2. Контрольная таблица (Файл Б)",
        subtitle="Загрузите выписку банка, платежи Ozon, акт сверки или накладные",
        btn_text="Выбрать Файл Б",
        icon=ft.Icons.FACT_CHECK,
        on_pick=lambda: page.run_task(
            _pick_table_file_async, page, state, bridge, picker_b, side_b, False
        )
        if hasattr(page, "run_task")
        else None,
        side=side_b,
    )

    run_btn = ft.Button(
        content=ft.Row(
            controls=[
                ft.Icon(ft.Icons.PLAY_ARROW, size=18),
                ft.Text("Запустить сопоставление таблиц", weight=ft.FontWeight.BOLD),
                hotkey_badge("Ctrl+Enter"),
            ],
            spacing=6,
            tight=True,
        ),
        style=ft.ButtonStyle(
            color=ft.Colors.WHITE,
            bgcolor=AppTheme.PRIMARY,
            padding=ft.Padding.symmetric(horizontal=20, vertical=12),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        on_click=lambda _e: _run_mapper_reconciliation(
            state, bridge, side_a, side_b, tolerance_input
        ),
        disabled=state.is_busy,
    )

    actions_card = card_container(
        content=ft.Column(
            controls=[
                build_preset_toolbar(
                    lambda preset: _apply_preset_to_sides(
                        page, state, bridge, (side_a, side_b), preset
                    )
                ),
                ft.Divider(height=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
                ft.Row(
                    controls=[tolerance_input, run_btn],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            spacing=10,
        ),
        title="3. Настройки сопоставления и запуск",
        subtitle="Алгоритм автоматически сопоставит суммы, артикулы и нечеткие названия компаний",
        icon=ft.Icons.SETTINGS_APPLICATIONS,
    )

    layout_controls: list[ft.Control] = [
        build_kpi_strip(state.universal_last_result),
        ft.Row(controls=[card_a, card_b], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
        actions_card,
    ]
    results_card = build_results_preview_card(state.universal_last_result, dark_mode=state.dark_mode)
    if results_card:
        layout_controls.append(results_card)

    return ft.Column(
        controls=layout_controls,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
