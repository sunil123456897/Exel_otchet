"""Reconciliation UI components and results table builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, cast
import flet as ft
from ui.theme import AppTheme, card_container, stat_card, status_badge


def build_reconciliation_kpi_strip(
    master_path: Path,
    rsch_path: Path,
    target_date_str: str,
) -> ft.Control:
    master_ready = master_path.exists() if hasattr(master_path, "exists") else False
    rsch_ready = rsch_path.exists() if hasattr(rsch_path, "exists") else False

    return ft.Row(
        controls=[
            stat_card(
                "Мастер-отчет",
                "Готов" if master_ready else "Не найден",
                master_path.name,
                cast(str, ft.Icons.TABLE_CHART),
                AppTheme.SUCCESS if master_ready else AppTheme.WARNING,
                width=190,
            ),
            stat_card(
                "Отчет РСЧ",
                "Готов" if rsch_ready else "Не найден",
                rsch_path.name,
                cast(str, ft.Icons.ACCOUNT_BALANCE),
                AppTheme.SUCCESS if rsch_ready else AppTheme.WARNING,
                width=190,
            ),
            stat_card(
                "Дата сверки",
                target_date_str,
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


def build_reconciliation_ref_card(dark_mode: bool) -> ft.Control:
    return card_container(
        content=ft.Row(
            controls=[
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge("СВЕРЕНО (Зеленый)", "success", dark_mode=dark_mode),
                            ft.Text("Сумма и контрагент полностью совпали", size=11, color=ft.Colors.GREY_500),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                ),
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge("ПРОВЕРИТЬ (Желтый)", "warning", dark_mode=dark_mode),
                            ft.Text("Совпала сумма, но отличается написание клиента", size=11, color=ft.Colors.GREY_500),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                ),
                ft.Container(
                    content=ft.Column(
                        controls=[
                            status_badge("РАСХОЖДЕНИЕ (Красный)", "error", dark_mode=dark_mode),
                            ft.Text("Строка отсутствует во втором источнике", size=11, color=ft.Colors.GREY_500),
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


def build_results_section(
    results: list[dict[str, Any]],
    dark_mode: bool,
    on_create_alias: Callable[[str], None],
) -> list[ft.Control]:
    if not results:
        return []

    exact_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "EXACT")
    alias_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "ALIAS")
    fuzzy_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "FUZZY")
    unmapped_cnt = sum(
        1 for r in results if str(r.get("status", "")).upper() in ("UNMAPPED", "ERROR", "MISMATCH")
    )

    audit_kpi_strip = ft.Row(
        controls=[
            stat_card("Точные совпадения", str(exact_cnt), "100% совпадение имени", cast(str, ft.Icons.CHECK_CIRCLE), color=AppTheme.SUCCESS, width=165),
            stat_card("По синонимам", str(alias_cnt), "Через справочник алиасов", cast(str, ft.Icons.LINK), color=AppTheme.PRIMARY, width=165),
            stat_card("Нечеткие (Fuzzy)", str(fuzzy_cnt), "Совпадение ≥ 85%", cast(str, ft.Icons.HELP_OUTLINE), color=AppTheme.WARNING, width=165),
            stat_card("Не сопоставлено", str(unmapped_cnt), "Требуют алиаса", cast(str, ft.Icons.WARNING_AMBER), color=AppTheme.ERROR, width=165),
        ],
        spacing=10,
        wrap=True,
    )

    results_rows: list[ft.DataRow] = []
    for idx, r in enumerate(results):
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
            (AppTheme.DARK_SURFACE_VARIANT if dark_mode else AppTheme.LIGHT_SURFACE_VARIANT)
            if not is_even
            else ft.Colors.TRANSPARENT
        )

        action_btn = (
            ft.TextButton(
                "+ Создать синоним",
                icon=ft.Icons.ADD_LINK,
                on_click=lambda e, c=cust: on_create_alias(c),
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
                        ft.Text(amt_str, font_family="JetBrains Mono, Segoe UI Mono, monospace", text_align=ft.TextAlign.RIGHT)
                    ),
                    ft.DataCell(status_badge(status_str, badge_type, dark_mode=dark_mode)),
                    ft.DataCell(action_btn),
                ],
            )
        )

    results_card = card_container(
        content=ft.DataTable(
            columns=[
                ft.DataColumn(label=cast(Any, ft.Text("Контрагент", weight=ft.FontWeight.BOLD))),
                ft.DataColumn(label=cast(Any, ft.Text("Сумма", weight=ft.FontWeight.BOLD)), numeric=True),
                ft.DataColumn(label=cast(Any, ft.Text("Статус", weight=ft.FontWeight.BOLD))),
                ft.DataColumn(label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD))),
            ],
            rows=results_rows,
            heading_row_height=36,
            data_row_min_height=36,
        ),
        title=f"Результаты сверки ({len(results)} записей)",
        icon=cast(str, ft.Icons.CHECKLIST),
    )

    return [audit_kpi_strip, results_card]
