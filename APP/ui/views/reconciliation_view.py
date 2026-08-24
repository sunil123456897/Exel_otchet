"""Reconciliation View (Discrepancy Analysis) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, cast
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, card_container, hotkey_badge, stat_card, status_badge
from ui.bridge import BackendBridge


def build_reconciliation_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the modern reconciliation and discrepancy analysis view."""

    paths_cfg = bridge.get_paths_config()

    sugg_master, sugg_rsch = bridge.get_suggested_reconciliation_files()

    initial_master = sugg_master or Path(paths_cfg.get("master_file", "Master_Report.xlsx"))
    initial_rsch = sugg_rsch or Path("output/РСЧ.xlsx")

    master_path_val = [initial_master]
    rsch_path_val = [initial_rsch]

    # Pickers (Reuse from page services)
    from ui.components.picker_helpers import get_or_create_file_pickers

    master_picker, rsch_picker = get_or_create_file_pickers(page, count=2)

    master_text = ft.Text(
        str(master_path_val[0]), size=12, weight=ft.FontWeight.W_500, no_wrap=True
    )
    rsch_text = ft.Text(str(rsch_path_val[0]), size=12, weight=ft.FontWeight.W_500, no_wrap=True)

    def _update_texts() -> None:
        master_text.value = str(master_path_val[0])
        rsch_text.value = str(rsch_path_val[0])
        page.update()

    async def _pick_master_async() -> None:
        try:
            files = await master_picker.pick_files(
                dialog_title="Выберите файл Master-Report (Сводный отчет)",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb"],
            )
            if files and len(files) > 0 and files[0].path:
                master_path_val[0] = Path(files[0].path)
                _update_texts()
                state.show_toast("Мастер-отчет выбран", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка выбора мастер-отчета: {ex}", "error")

    def _pick_master() -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_master_async)

    async def _pick_rsch_async() -> None:
        try:
            files = await rsch_picker.pick_files(
                dialog_title="Выберите файл отчета РСЧ",
                allow_multiple=False,
                allowed_extensions=["xlsx", "xlsb"],
            )
            if files and len(files) > 0 and files[0].path:
                rsch_path_val[0] = Path(files[0].path)
                _update_texts()
                state.show_toast("Файл РСЧ выбран", "info")
        except Exception as ex:
            state.show_toast(f"Ошибка выбора файла РСЧ: {ex}", "error")

    def _pick_rsch() -> None:
        if hasattr(page, "run_task"):
            page.run_task(_pick_rsch_async)

    def _use_latest_files() -> None:
        m, r = bridge.get_suggested_reconciliation_files()
        if m:
            master_path_val[0] = m
        if r:
            rsch_path_val[0] = r
        _update_texts()
        state.show_toast("Подставлены последние файлы отчетов из папки output/", "success")

    def _set_date(e: ft.Event[ft.DatePicker]) -> None:
        val = getattr(e.control, "value", None)
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.target_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    date_picker = ft.DatePicker(
        value=state.target_date,
        on_change=_set_date,
    )

    def _run_reconciliation() -> None:
        master_dict = {"Общий": master_path_val[0]}
        boris_out = Path("output/boris_report.xlsx")
        ivan_out = Path("output/ivan_report.xlsx")
        if boris_out.exists():
            master_dict["Борис"] = boris_out
        if ivan_out.exists():
            master_dict["Иван"] = ivan_out

        out_path = Path("output") / f"Сверка_{state.target_date.strftime('%d.%m.%Y')}.xlsx"
        bridge.run_reconciliation(master_dict, rsch_path_val[0], out_path)

    def _open_aliases() -> None:
        state.active_nav_index = 5
        state.notify()

    # Top KPI Metrics Strip
    master_ready = master_path_val[0].exists() if hasattr(master_path_val[0], "exists") else False
    rsch_ready = rsch_path_val[0].exists() if hasattr(rsch_path_val[0], "exists") else False

    kpi_strip = ft.Row(
        controls=[
            stat_card(
                "Мастер-отчет",
                "Готов" if master_ready else "Не найден",
                master_path_val[0].name,
                cast(str, ft.Icons.TABLE_CHART),
                AppTheme.SUCCESS if master_ready else AppTheme.WARNING,
                width=190,
            ),
            stat_card(
                "Отчет РСЧ",
                "Готов" if rsch_ready else "Не найден",
                rsch_path_val[0].name,
                cast(str, ft.Icons.ACCOUNT_BALANCE),
                AppTheme.SUCCESS if rsch_ready else AppTheme.WARNING,
                width=190,
            ),
            stat_card(
                "Дата сверки",
                state.target_date.strftime("%d.%m.%Y"),
                "Сопоставление данных",
                cast(str, ft.Icons.CALENDAR_MONTH),
                AppTheme.INFO,
                width=170,
            ),
            stat_card(
                "Сверка кураторов",
                "Авто",
                "Общий + Борис + Иван",
                cast(str, ft.Icons.SYNC_ALT),
                AppTheme.PRIMARY,
                width=180,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    # Smart suggestion banner
    suggestions_row = (
        ft.Container(
            content=ft.Row(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.AUTO_AWESOME, size=15, color=AppTheme.PRIMARY),
                            ft.Text(
                                "Обнаружены свежие отчеты в папке output/",
                                size=12,
                                color=AppTheme.PRIMARY,
                                weight=ft.FontWeight.W_500,
                            ),
                        ],
                        spacing=6,
                    ),
                    ft.TextButton(
                        "Подставить последние отчеты",
                        icon=ft.Icons.RESTORE,
                        on_click=_use_latest_files,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.symmetric(horizontal=12, vertical=4),
            border_radius=6,
            bgcolor=ft.Colors.with_opacity(0.08, AppTheme.PRIMARY),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.12, AppTheme.PRIMARY)),
        )
        if (sugg_master or sugg_rsch)
        else ft.Container()
    )

    # Setup card
    setup_card = card_container(
        content=ft.Column(
            controls=[
                suggestions_row,
                # Master File Row
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                content=ft.Icon(
                                    ft.Icons.TABLE_CHART, color=AppTheme.PRIMARY, size=16
                                ),
                                padding=ft.Padding.all(6),
                                border_radius=6,
                                bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
                            ),
                            ft.Column(
                                controls=[
                                    ft.Row(
                                        controls=[
                                            ft.Text(
                                                "Мастер-отчет (Сводный / кураторы)",
                                                size=13,
                                                weight=ft.FontWeight.BOLD,
                                            ),
                                            status_badge(
                                                "Исходные данные кураторов",
                                                "info",
                                                dark_mode=state.dark_mode,
                                            ),
                                        ],
                                        spacing=8,
                                    ),
                                    master_text,
                                ],
                                expand=True,
                                spacing=2,
                            ),
                            ft.Row(
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.FOLDER_OPEN,
                                        icon_size=16,
                                        tooltip="Показать в проводнике",
                                        on_click=lambda e: bridge.open_folder(master_path_val[0]),
                                    ),
                                    ft.OutlinedButton(
                                        content="Выбрать",
                                        icon=ft.Icons.FILE_OPEN,
                                        style=ft.ButtonStyle(
                                            shape=ft.RoundedRectangleBorder(radius=6)
                                        ),
                                        on_click=_pick_master,
                                    ),
                                ],
                                spacing=4,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border_radius=6,
                    bgcolor=ft.Colors.with_opacity(0.03, ft.Colors.ON_SURFACE),
                    border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.OUTLINE)),
                ),
                # RSCH File Row
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                content=ft.Icon(
                                    ft.Icons.ACCOUNT_BALANCE, color=AppTheme.SECONDARY, size=16
                                ),
                                padding=ft.Padding.all(6),
                                border_radius=6,
                                bgcolor=ft.Colors.with_opacity(0.1, AppTheme.SECONDARY),
                            ),
                            ft.Column(
                                controls=[
                                    ft.Row(
                                        controls=[
                                            ft.Text(
                                                "Отчет РСЧ (Банковские выписки)",
                                                size=13,
                                                weight=ft.FontWeight.BOLD,
                                            ),
                                            status_badge(
                                                "Банк / Расчетные счета",
                                                "info",
                                                dark_mode=state.dark_mode,
                                            ),
                                        ],
                                        spacing=8,
                                    ),
                                    rsch_text,
                                ],
                                expand=True,
                                spacing=2,
                            ),
                            ft.Row(
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.FOLDER_OPEN,
                                        icon_size=16,
                                        tooltip="Показать в проводнике",
                                        on_click=lambda e: bridge.open_folder(rsch_path_val[0]),
                                    ),
                                    ft.OutlinedButton(
                                        content="Выбрать",
                                        icon=ft.Icons.FILE_OPEN,
                                        style=ft.ButtonStyle(
                                            shape=ft.RoundedRectangleBorder(radius=6)
                                        ),
                                        on_click=_pick_rsch,
                                    ),
                                ],
                                spacing=4,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                    border_radius=6,
                    bgcolor=ft.Colors.with_opacity(0.03, ft.Colors.ON_SURFACE),
                    border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.OUTLINE)),
                ),
                # Date and Action row
                ft.Row(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.OutlinedButton(
                                    content=f"Дата сверки: {state.target_date.strftime('%d.%m.%Y')}",
                                    icon=ft.Icons.CALENDAR_MONTH,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                                    on_click=lambda e: page.show_dialog(date_picker),
                                ),
                                ft.TextButton("Сегодня", on_click=lambda e: state.set_today()),
                                ft.TextButton("Вчера", on_click=lambda e: state.set_yesterday()),
                                ft.OutlinedButton(
                                    content="Управление синонимами",
                                    icon=ft.Icons.SYNC_ALT,
                                    style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                                    on_click=lambda e: _open_aliases(),
                                ),
                            ],
                            spacing=6,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        ft.Button(
                            content=ft.Row(
                                controls=[
                                    ft.Icon(
                                        ft.Icons.DIFFERENCE
                                        if not state.is_busy
                                        else ft.Icons.HOURGLASS_EMPTY,
                                        size=16,
                                    ),
                                    ft.Text(
                                        "Запустить сверку" if not state.is_busy else "Сверка...",
                                        weight=ft.FontWeight.BOLD,
                                    ),
                                    hotkey_badge("Ctrl+Enter"),
                                ],
                                spacing=6,
                                tight=True,
                            ),
                            style=ft.ButtonStyle(
                                color=ft.Colors.WHITE,
                                bgcolor=AppTheme.PRIMARY,
                                padding=ft.Padding.symmetric(horizontal=18, vertical=12),
                                shape=ft.RoundedRectangleBorder(radius=6),
                            ),
                            disabled=state.is_busy,
                            on_click=lambda e: _run_reconciliation(),
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    wrap=True,
                ),
            ],
            spacing=10,
        ),
        title="Параметры сопоставления отчетов",
        icon=cast(str, ft.Icons.DIFFERENCE),
        subtitle="Сравнение сумм, исполнителей и заказчиков между мастер-отчетом и выписками РСЧ",
    )

    # Reconciliation Logic Reference Card
    ref_card = card_container(
        content=ft.Row(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge("СВЕРЕНО (Зеленый)", "success", dark_mode=state.dark_mode),
                            ft.Text(
                                "Сумма и контрагент полностью совпали",
                                size=11,
                                color=ft.Colors.GREY_500,
                            ),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                ),
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge(
                                "ПРОВЕРИТЬ (Желтый)", "warning", dark_mode=state.dark_mode
                            ),
                            ft.Text(
                                "Совпала сумма, но отличается написание клиента",
                                size=11,
                                color=ft.Colors.GREY_500,
                            ),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                ),
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge(
                                "РАСХОЖДЕНИЕ (Красный)", "error", dark_mode=state.dark_mode
                            ),
                            ft.Text(
                                "Строка отсутствует во втором источнике",
                                size=11,
                                color=ft.Colors.GREY_500,
                            ),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                ),
            ],
            spacing=12,
        ),
        title="Стандарты классификации расхождений",
        icon=cast(str, ft.Icons.LIGHTBULB_OUTLINE),
    )

    def _create_alias_for_item(cust_name: str) -> None:
        state.pending_alias_rsch = cust_name
        state.active_nav_index = 5
        state.notify()

    # Results table card if results are available
    results_controls: list[ft.Control] = []
    if state.reconciliation_results:
        exact_cnt = sum(
            1 for r in state.reconciliation_results if str(r.get("status", "")).upper() == "EXACT"
        )
        alias_cnt = sum(
            1 for r in state.reconciliation_results if str(r.get("status", "")).upper() == "ALIAS"
        )
        fuzzy_cnt = sum(
            1 for r in state.reconciliation_results if str(r.get("status", "")).upper() == "FUZZY"
        )
        unmapped_cnt = sum(
            1
            for r in state.reconciliation_results
            if str(r.get("status", "")).upper() in ("UNMAPPED", "ERROR", "MISMATCH")
        )

        audit_kpi_strip = ft.Row(
            controls=[
                stat_card(
                    "Точные совпадения",
                    str(exact_cnt),
                    "100% совпадение имени",
                    cast(str, ft.Icons.CHECK_CIRCLE),
                    color=AppTheme.SUCCESS,
                    width=165,
                ),
                stat_card(
                    "По синонимам",
                    str(alias_cnt),
                    "Через справочник алиасов",
                    cast(str, ft.Icons.LINK),
                    color=AppTheme.PRIMARY,
                    width=165,
                ),
                stat_card(
                    "Нечеткие (Fuzzy)",
                    str(fuzzy_cnt),
                    "Совпадение ≥ 85%",
                    cast(str, ft.Icons.HELP_OUTLINE),
                    color=AppTheme.WARNING,
                    width=165,
                ),
                stat_card(
                    "Не сопоставлено",
                    str(unmapped_cnt),
                    "Требуют алиаса",
                    cast(str, ft.Icons.WARNING_AMBER),
                    color=AppTheme.ERROR,
                    width=165,
                ),
            ],
            spacing=10,
            wrap=True,
        )
        results_controls.append(audit_kpi_strip)

        results_rows: list[ft.DataRow] = []
        for idx, r in enumerate(state.reconciliation_results):
            cust = str(r.get("customer", ""))
            status_str = str(r.get("status", "UNMAPPED"))
            amt_str = str(r.get("amount", "0.00"))

            status_upper = status_str.upper()
            if status_upper in ("UNMAPPED", "ERROR", "MISMATCH"):
                badge_type = "error"
                is_unmapped = True
            elif status_upper == "FUZZY":
                badge_type = "warning"
                is_unmapped = False
            elif status_upper == "ALIAS":
                badge_type = "info"
                is_unmapped = False
            else:
                badge_type = "success"
                is_unmapped = False

            is_even = idx % 2 == 0
            row_bg = (
                (
                    AppTheme.DARK_SURFACE_VARIANT
                    if state.dark_mode
                    else AppTheme.LIGHT_SURFACE_VARIANT
                )
                if not is_even
                else ft.Colors.TRANSPARENT
            )

            action_btn = (
                ft.TextButton(
                    "+ Создать синоним",
                    icon=ft.Icons.ADD_LINK,
                    on_click=lambda e, c=cust: _create_alias_for_item(c),
                )
                if is_unmapped
                else ft.Text("-", color=AppTheme.TEXT_MUTED)
            )

            results_rows.append(
                ft.DataRow(
                    color=row_bg,
                    cells=[
                        ft.DataCell(ft.Text(cust, weight=ft.FontWeight.W_500)),
                        ft.DataCell(
                            ft.Text(
                                amt_str,
                                font_family="JetBrains Mono, Segoe UI Mono, monospace",
                                text_align=ft.TextAlign.RIGHT,
                            )
                        ),
                        ft.DataCell(
                            status_badge(
                                status_str,
                                badge_type,
                                dark_mode=state.dark_mode,
                            )
                        ),
                        ft.DataCell(action_btn),
                    ],
                )
            )

        results_card = card_container(
            content=ft.DataTable(
                columns=[
                    ft.DataColumn(
                        label=cast(Any, ft.Text("Контрагент", weight=ft.FontWeight.BOLD))
                    ),
                    ft.DataColumn(
                        label=cast(Any, ft.Text("Сумма", weight=ft.FontWeight.BOLD)),
                        numeric=True,
                    ),
                    ft.DataColumn(label=cast(Any, ft.Text("Статус", weight=ft.FontWeight.BOLD))),
                    ft.DataColumn(label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD))),
                ],
                rows=results_rows,
                heading_row_height=36,
                data_row_min_height=36,
            ),
            title=f"Результаты сверки ({len(state.reconciliation_results)} записей)",
            icon=cast(str, ft.Icons.CHECKLIST),
        )
        results_controls.append(results_card)

    return ft.Column(
        controls=[
            kpi_strip,
            setup_card,
            ref_card,
            *results_controls,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
