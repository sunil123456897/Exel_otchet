"""Universal Table Mapper & Multi-Source Reconciliation View.

Provides interactive mapping between ANY two tabular files (Excel / CSV).
Allows e-commerce (Wildberries / Ozon vs 1C), bank vs invoices, inventory vs ledger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import flet as ft

from ui.bridge import BackendBridge
from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card, status_badge, hotkey_badge


def build_universal_mapper_view(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
) -> ft.Control:
    """Build the Universal Table Mapper & Reconciliation View."""

    # File Pickers (Reuse from page services)
    pickers = [s for s in getattr(page, "services", []) if isinstance(s, ft.FilePicker)]
    if len(pickers) >= 2:
        picker_a, picker_b = pickers[0], pickers[1]
    elif len(pickers) == 1:
        picker_a = pickers[0]
        picker_b = ft.FilePicker()
        if hasattr(page, "services"):
            page.services.append(picker_b)
    else:
        picker_a = ft.FilePicker()
        picker_b = ft.FilePicker()
        if hasattr(page, "services"):
            page.services.extend([picker_a, picker_b])

    # Local State references
    file_a_path = [state.universal_file_a]
    file_b_path = [state.universal_file_b]
    sheets_a = ["Лист 1"]
    sheets_b = ["Лист 1"]
    headers_a: list[str] = list(state.universal_cols_a)
    headers_b: list[str] = list(state.universal_cols_b)

    # ── Controls: File A ───────────────────────────────────────────────────
    path_a_text = ft.Text(
        file_a_path[0].name if file_a_path[0] else "Файл А не выбран",
        size=12,
        weight=ft.FontWeight.W_600,
        color=AppTheme.PRIMARY if file_a_path[0] else ft.Colors.GREY_500,
        no_wrap=True,
    )
    sheet_a_dd = ft.Dropdown(
        label="Лист книги",
        options=[ft.dropdown.Option("Лист 1")],
        value="Лист 1",
        dense=True,
        width=180,
    )
    col_name_a_dd = ft.Dropdown(label="Колонка: Контрагент / Название", dense=True, expand=True)
    col_amt_a_dd = ft.Dropdown(label="Колонка: Сумма (Обязательно)", dense=True, expand=True)
    col_id_a_dd = ft.Dropdown(label="Колонка: Номер / ID (Опция)", dense=True, expand=True)
    col_date_a_dd = ft.Dropdown(label="Колонка: Дата (Опция)", dense=True, expand=True)

    # ── Controls: File B ───────────────────────────────────────────────────
    path_b_text = ft.Text(
        file_b_path[0].name if file_b_path[0] else "Файл Б не выбран",
        size=12,
        weight=ft.FontWeight.W_600,
        color=AppTheme.SUCCESS if file_b_path[0] else ft.Colors.GREY_500,
        no_wrap=True,
    )
    sheet_b_dd = ft.Dropdown(
        label="Лист книги",
        options=[ft.dropdown.Option("Лист 1")],
        value="Лист 1",
        dense=True,
        width=180,
    )
    col_name_b_dd = ft.Dropdown(label="Колонка: Контрагент / Название", dense=True, expand=True)
    col_amt_b_dd = ft.Dropdown(label="Колонка: Сумма (Обязательно)", dense=True, expand=True)
    col_id_b_dd = ft.Dropdown(label="Колонка: Номер / ID (Опция)", dense=True, expand=True)
    col_date_b_dd = ft.Dropdown(label="Колонка: Дата (Опция)", dense=True, expand=True)

    tolerance_input = ft.TextField(
        label="Допустимая погрешность (₽)",
        value="0.00",
        dense=True,
        width=180,
        prefix_icon=ft.Icons.TUNE,
    )

    def _populate_dropdowns(
        headers: list[str],
        col_name_dd: ft.Dropdown,
        col_amt_dd: ft.Dropdown,
        col_id_dd: ft.Dropdown,
        col_date_dd: ft.Dropdown,
        auto_map: dict[str, Optional[str]],
    ) -> None:
        opts = [ft.dropdown.Option("", text="— Не выбрано —")] + [
            ft.dropdown.Option(h, text=h) for h in headers
        ]
        col_name_dd.options = opts
        col_amt_dd.options = [ft.dropdown.Option(h, text=h) for h in headers]
        col_id_dd.options = opts
        col_date_dd.options = opts

        if auto_map.get("name_col") and auto_map["name_col"] in headers:
            col_name_dd.value = auto_map["name_col"]
        if auto_map.get("amount_col") and auto_map["amount_col"] in headers:
            col_amt_dd.value = auto_map["amount_col"]
        elif headers:
            col_amt_dd.value = headers[0]
        if auto_map.get("id_col") and auto_map["id_col"] in headers:
            col_id_dd.value = auto_map["id_col"]
        if auto_map.get("date_col") and auto_map["date_col"] in headers:
            col_date_dd.value = auto_map["date_col"]

    async def _pick_file_a_async():
        try:
            files = await picker_a.pick_files(
                dialog_title="Выберите исходную таблицу (Файл А)",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm", "csv"],
            )
            if files and len(files) > 0:
                p = Path(files[0].path)
                file_a_path[0] = p
                state.universal_file_a = p
                path_a_text.value = p.name
                path_a_text.color = AppTheme.PRIMARY

                s_names, hdrs, auto_m = bridge.inspect_universal_file(p)
                sheets_a.clear()
                sheets_a.extend(s_names)
                headers_a.clear()
                headers_a.extend(hdrs)
                sheet_a_dd.options = [ft.dropdown.Option(s) for s in s_names]
                sheet_a_dd.value = s_names[0] if s_names else "Лист 1"

                _populate_dropdowns(
                    hdrs, col_name_a_dd, col_amt_a_dd, col_id_a_dd, col_date_a_dd, auto_m
                )
                page.update()
                state.show_toast(f"Файл А загружен: {p.name} ({len(hdrs)} колонок)", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка чтения Файла А: {ex}", "error")

    async def _pick_file_b_async():
        try:
            files = await picker_b.pick_files(
                dialog_title="Выберите контрольную таблицу (Файл Б)",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb", "xlsm", "csv"],
            )
            if files and len(files) > 0:
                p = Path(files[0].path)
                file_b_path[0] = p
                state.universal_file_b = p
                path_b_text.value = p.name
                path_b_text.color = AppTheme.SUCCESS

                s_names, hdrs, auto_m = bridge.inspect_universal_file(p)
                sheets_b.clear()
                sheets_b.extend(s_names)
                headers_b.clear()
                headers_b.extend(hdrs)
                sheet_b_dd.options = [ft.dropdown.Option(s) for s in s_names]
                sheet_b_dd.value = s_names[0] if s_names else "Лист 1"

                _populate_dropdowns(
                    hdrs, col_name_b_dd, col_amt_b_dd, col_id_b_dd, col_date_b_dd, auto_m
                )
                page.update()
                state.show_toast(f"Файл Б загружен: {p.name} ({len(hdrs)} колонок)", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка чтения Файла Б: {ex}", "error")

    def _on_pick_a(e: ft.ControlEvent) -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_file_a_async)
        else:
            try:
                res = picker_a.pick_files(
                    allow_multiple=False, allowed_extensions=["xlsx", "xlsb", "xlsm", "csv"]
                )
                if res and len(res) > 0:
                    file_a_path[0] = Path(res[0].path)
                    path_a_text.value = file_a_path[0].name
                    page.update()
            except Exception:
                pass

    def _on_pick_b(e: ft.ControlEvent) -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_file_b_async)
        else:
            try:
                res = picker_b.pick_files(
                    allow_multiple=False, allowed_extensions=["xlsx", "xlsb", "xlsm", "csv"]
                )
                if res and len(res) > 0:
                    file_b_path[0] = Path(res[0].path)
                    path_b_text.value = file_b_path[0].name
                    page.update()
            except Exception:
                pass

    def _apply_preset(preset_name: str) -> None:
        state.show_toast(f"Применен пресет: {preset_name}", "info")
        # Trigger intelligent auto-detection on both files if loaded
        if file_a_path[0]:
            _, hdrs_a, auto_a = bridge.inspect_universal_file(file_a_path[0], sheet_a_dd.value)
            _populate_dropdowns(
                hdrs_a, col_name_a_dd, col_amt_a_dd, col_id_a_dd, col_date_a_dd, auto_a
            )
        if file_b_path[0]:
            _, hdrs_b, auto_b = bridge.inspect_universal_file(file_b_path[0], sheet_b_dd.value)
            _populate_dropdowns(
                hdrs_b, col_name_b_dd, col_amt_b_dd, col_id_b_dd, col_date_b_dd, auto_b
            )
        page.update()

    def _run_reconciliation(e: ft.ControlEvent | None = None) -> None:
        if not file_a_path[0] or not file_a_path[0].exists():
            state.show_toast("Выберите Файл А", "warning")
            return
        if not file_b_path[0] or not file_b_path[0].exists():
            state.show_toast("Выберите Файл Б", "warning")
            return
        if not col_amt_a_dd.value:
            state.show_toast("Укажите колонку суммы для Файла А", "warning")
            return
        if not col_amt_b_dd.value:
            state.show_toast("Укажите колонку суммы для Файла Б", "warning")
            return

        tol_val = str(tolerance_input.value or "0.00").strip()

        bridge.run_universal_reconciliation_task(
            file_a=file_a_path[0],
            sheet_a=sheet_a_dd.value,
            name_a=col_name_a_dd.value or None,
            amt_a=col_amt_a_dd.value,
            id_a=col_id_a_dd.value or None,
            date_a=col_date_a_dd.value or None,
            file_b=file_b_path[0],
            sheet_b=sheet_b_dd.value,
            name_b=col_name_b_dd.value or None,
            amt_b=col_amt_b_dd.value,
            id_b=col_id_b_dd.value or None,
            date_b=col_date_b_dd.value or None,
            tolerance=tol_val,
        )

    # ── Cards Construction ─────────────────────────────────────────────────

    # Top KPI Strip
    last_res = state.universal_last_result
    total_a = last_res.total_rows_a if last_res else 0
    total_b = last_res.total_rows_b if last_res else 0
    matched_pct = f"{last_res.match_rate_percent}%" if last_res else "—"
    discrepancies = last_res.total_discrepancies if last_res else 0

    kpi_strip = ft.Row(
        controls=[
            stat_card(
                "Строк в Файле А", total_a, "Исходная таблица", ft.Icons.TABLE_ROWS, width=190
            ),
            stat_card(
                "Строк в Файле Б", total_b, "Контрольная таблица", ft.Icons.TABLE_VIEW, width=190
            ),
            stat_card(
                "Сходимость (Match)",
                matched_pct,
                "Процент совпадения",
                ft.Icons.DONUT_LARGE,
                AppTheme.SUCCESS
                if last_res and last_res.match_rate_percent >= 80
                else AppTheme.PRIMARY,
                width=190,
            ),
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

    # Card 1: File A Setup
    card_a = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            content="Выбрать Файл А",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=_on_pick_a,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        ),
                        path_a_text,
                        sheet_a_dd,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                ft.Row(controls=[col_name_a_dd, col_amt_a_dd], spacing=10),
                ft.Row(controls=[col_id_a_dd, col_date_a_dd], spacing=10),
            ],
            spacing=10,
        ),
        title="1. Исходная таблица (Файл А)",
        subtitle="Загрузите реестр продаж, 1С, Wildberries, склад или банк",
        icon=ft.Icons.FILE_PRESENT,
        expand=True,
    )

    # Card 2: File B Setup
    card_b = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            content="Выбрать Файл Б",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=_on_pick_b,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        ),
                        path_b_text,
                        sheet_b_dd,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                ft.Row(controls=[col_name_b_dd, col_amt_b_dd], spacing=10),
                ft.Row(controls=[col_id_b_dd, col_date_b_dd], spacing=10),
            ],
            spacing=10,
        ),
        title="2. Контрольная таблица (Файл Б)",
        subtitle="Загрузите выписку банка, платежи Ozon, акт сверки или накладные",
        icon=ft.Icons.FACT_CHECK,
        expand=True,
    )

    # Preset Chips Toolbar
    preset_toolbar = ft.Row(
        controls=[
            ft.Text(
                "Готовые сценарии:", size=12, weight=ft.FontWeight.W_600, color=ft.Colors.GREY_500
            ),
            ft.Chip(
                label=ft.Text("🟣 Wildberries vs 1С", size=11),
                on_click=lambda e: _apply_preset("Wildberries vs 1С"),
            ),
            ft.Chip(
                label=ft.Text("🔵 Ozon vs 1С", size=11),
                on_click=lambda e: _apply_preset("Ozon vs 1С"),
            ),
            ft.Chip(
                label=ft.Text("🟢 Банк vs 1С (Выписка)", size=11),
                on_click=lambda e: _apply_preset("Банковская выписка"),
            ),
            ft.Chip(
                label=ft.Text("⚡ Автоопределение", size=11),
                on_click=lambda e: _apply_preset("Автоопределение"),
            ),
        ],
        spacing=8,
        wrap=True,
    )

    # Actions Card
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
            color="#ffffff",
            bgcolor=AppTheme.PRIMARY,
            padding=ft.Padding.symmetric(horizontal=20, vertical=12),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        on_click=_run_reconciliation,
        disabled=state.is_busy,
    )

    actions_card = card_container(
        content=ft.Column(
            controls=[
                preset_toolbar,
                ft.Divider(height=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
                ft.Row(
                    controls=[
                        tolerance_input,
                        run_btn,
                    ],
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

    # Results Preview Card (if available)
    results_card = None
    if last_res and last_res.matches:
        preview_rows = []
        for m in last_res.matches[:8]:
            st_type = (
                "success"
                if m.status == "EXACT"
                else ("warning" if m.status == "FUZZY_NAME" else "error")
            )
            badge = status_badge(m.status, st_type, dark_mode=False)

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
                        ft.DataCell(
                            ft.Text(amt_a, size=12, font_family="JetBrains Mono, Consolas")
                        ),
                        ft.DataCell(ft.Text(name_b, size=12)),
                        ft.DataCell(
                            ft.Text(amt_b, size=12, font_family="JetBrains Mono, Consolas")
                        ),
                        ft.DataCell(
                            ft.Text(
                                delta,
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                font_family="JetBrains Mono, Consolas",
                            )
                        ),
                    ]
                )
            )

        results_card = card_container(
            content=ft.Column(
                controls=[
                    ft.DataTable(
                        columns=[
                            ft.DataColumn(ft.Text("Статус")),
                            ft.DataColumn(ft.Text("Файл А: Название")),
                            ft.DataColumn(ft.Text("Файл А: Сумма"), numeric=True),
                            ft.DataColumn(ft.Text("Файл Б: Название")),
                            ft.DataColumn(ft.Text("Файл Б: Сумма"), numeric=True),
                            ft.DataColumn(ft.Text("Дельта (Расхождение)"), numeric=True),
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

    layout_controls: list[ft.Control] = [
        kpi_strip,
        ft.Row(
            controls=[card_a, card_b], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START
        ),
        actions_card,
    ]
    if results_card:
        layout_controls.append(results_card)

    return ft.Column(
        controls=layout_controls,
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
