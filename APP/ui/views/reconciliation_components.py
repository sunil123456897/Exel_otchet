"""Reconciliation UI components and paginated results table builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, cast
import flet as ft

from ui.components.paginated_grid import (
    PaginationState,
    build_paginated_grid_controls,
    filter_financial_rows,
    paginate_rows,
)
from ui.components.primitives import empty_state, inline_metric
from ui.theme import MONO_FONT, AppTheme, card_container, status_badge

_STATUS_FILTERS: tuple[tuple[str, str], ...] = (
    ("all", "Все"),
    ("exact", "Точные"),
    ("alias", "Синонимы"),
    ("fuzzy", "Нечеткие"),
    ("unmapped", "Не сопоставлено"),
)


def build_reconciliation_kpi_strip(
    master_path: Path,
    rsch_path: Path,
    target_date_str: str,
    *,
    dark_mode: bool = False,
) -> ft.Control:
    """Build top telemetry strip for selected reconciliation workbooks."""
    master_ready = master_path.exists() if hasattr(master_path, "exists") else False
    rsch_ready = rsch_path.exists() if hasattr(rsch_path, "exists") else False

    return ft.Row(
        controls=[
            inline_metric(
                "Мастер-отчет",
                f"{'Готов' if master_ready else 'Не найден'}  •  {master_path.name}",
                icon=ft.Icons.TABLE_CHART,
                color=AppTheme.SUCCESS if master_ready else AppTheme.WARNING,
                dark_mode=dark_mode,
            ),
            inline_metric(
                "Отчет РСЧ",
                f"{'Готов' if rsch_ready else 'Не найден'}  •  {rsch_path.name}",
                icon=ft.Icons.ACCOUNT_BALANCE,
                color=AppTheme.SUCCESS if rsch_ready else AppTheme.WARNING,
                dark_mode=dark_mode,
            ),
            inline_metric(
                "Дата сверки",
                target_date_str,
                icon=ft.Icons.CALENDAR_MONTH,
                color=AppTheme.INFO,
                dark_mode=dark_mode,
            ),
        ],
        spacing=10,
        wrap=True,
    )


def build_reconciliation_ref_card(dark_mode: bool) -> ft.Control:
    """Render a compact 1-line inline legend of reconciliation match statuses."""
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Row(
                    controls=[
                        status_badge("СВЕРЕНО", "success", dark_mode=dark_mode),
                        ft.Text("Точное совпадение", size=11, color=AppTheme.muted(dark_mode)),
                    ],
                    spacing=6,
                    tight=True,
                ),
                ft.Row(
                    controls=[
                        status_badge("ПРОВЕРИТЬ", "warning", dark_mode=dark_mode),
                        ft.Text("Сумма совпала, имя отличается", size=11, color=AppTheme.muted(dark_mode)),
                    ],
                    spacing=6,
                    tight=True,
                ),
                ft.Row(
                    controls=[
                        status_badge("РАСХОЖДЕНИЕ", "error", dark_mode=dark_mode),
                        ft.Text("Нет во 2-м источнике", size=11, color=AppTheme.muted(dark_mode)),
                    ],
                    spacing=6,
                    tight=True,
                ),
            ],
            spacing=14,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border_radius=8,
        bgcolor=AppTheme.rail_bg(dark_mode),
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
    )


def _match_status_badge(status_str: str) -> tuple[str, bool]:
    status_upper = status_str.upper()
    if status_upper in ("UNMAPPED", "ERROR", "MISMATCH"):
        return "error", True
    if status_upper == "FUZZY":
        return "warning", False
    if status_upper == "ALIAS":
        return "info", False
    return "success", False


def _filter_recon_rows(
    results: list[dict[str, Any]], query: str, status_filter: str
) -> list[dict[str, Any]]:
    if status_filter == "unmapped":
        base = [
            r
            for r in results
            if str(r.get("status", "")).upper() in ("UNMAPPED", "ERROR", "MISMATCH")
        ]
        return filter_financial_rows(base, search_query=query, status_filter="all")
    return filter_financial_rows(results, search_query=query, status_filter=status_filter)


def _build_results_table(
    page_rows: list[dict[str, Any]],
    dark_mode: bool,
    on_create_alias: Callable[[str], None],
    on_reset_filters: Callable[[], None],
) -> ft.Control:
    if not page_rows:
        return empty_state(
            ft.Icons.FILTER_ALT_OFF,
            "Записи не найдены",
            "Измените поисковый запрос или переключите статус-фильтр.",
            dark_mode=dark_mode,
            actions=[ft.TextButton("Сбросить фильтры", on_click=lambda _e: on_reset_filters())],
            vertical_padding=22,
        )

    rows_ctrl: list[ft.DataRow] = []
    for idx, r in enumerate(page_rows):
        cust = str(r.get("customer", ""))
        status_str = str(r.get("status", "UNMAPPED"))
        amt_str = str(r.get("amount", "0.00"))
        badge_type, is_unmapped = _match_status_badge(status_str)
        row_bg = AppTheme.surface_alt(dark_mode) if idx % 2 == 1 else ft.Colors.TRANSPARENT

        action_btn = (
            ft.TextButton(
                "+ Создать синоним",
                icon=ft.Icons.ADD_LINK,
                on_click=lambda _e, c=cust: on_create_alias(c),
            )
            if is_unmapped
            else ft.Text("—", color=AppTheme.muted(dark_mode))
        )

        rows_ctrl.append(
            ft.DataRow(
                color=row_bg,
                cells=[
                    ft.DataCell(ft.Text(cust, weight=ft.FontWeight.W_500, size=13, color=AppTheme.text(dark_mode))),
                    ft.DataCell(
                        ft.Text(amt_str, font_family=MONO_FONT, text_align=ft.TextAlign.RIGHT, size=13, color=AppTheme.text(dark_mode))
                    ),
                    ft.DataCell(status_badge(status_str, badge_type, dark_mode=dark_mode)),
                    ft.DataCell(action_btn),
                ],
            )
        )

    return ft.DataTable(
        columns=[
            ft.DataColumn(label=cast(Any, ft.Text("Контрагент", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode)))),
            ft.DataColumn(label=cast(Any, ft.Text("Сумма", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode))), numeric=True),
            ft.DataColumn(label=cast(Any, ft.Text("Статус", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode)))),
            ft.DataColumn(label=cast(Any, ft.Text("Действие", weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(dark_mode)))),
        ],
        rows=rows_ctrl,
        heading_row_height=36,
        data_row_min_height=36,
        data_row_max_height=40,
        column_spacing=44,
    )


def build_results_section(
    results: list[dict[str, Any]],
    dark_mode: bool,
    on_create_alias: Callable[[str], None],
    *,
    state: Any = None,
    page: Any = None,
) -> list[ft.Control]:
    """Render reconciliation metrics + searchable paginated results table."""
    if not results:
        return []

    exact_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "EXACT")
    alias_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "ALIAS")
    fuzzy_cnt = sum(1 for r in results if str(r.get("status", "")).upper() == "FUZZY")
    unmapped_cnt = sum(
        1 for r in results if str(r.get("status", "")).upper() in ("UNMAPPED", "ERROR", "MISMATCH")
    )

    audit_metrics = ft.Row(
        controls=[
            inline_metric("Точные", exact_cnt, icon=ft.Icons.CHECK_CIRCLE, color=AppTheme.SUCCESS, dark_mode=dark_mode),
            inline_metric("По синонимам", alias_cnt, icon=ft.Icons.LINK, color=AppTheme.PRIMARY, dark_mode=dark_mode),
            inline_metric("Нечеткие", fuzzy_cnt, icon=ft.Icons.HELP_OUTLINE, color=AppTheme.WARNING, dark_mode=dark_mode),
            inline_metric("Не сопоставлено", unmapped_cnt, icon=ft.Icons.WARNING_AMBER, color=AppTheme.ERROR if unmapped_cnt else AppTheme.SUCCESS, dark_mode=dark_mode),
        ],
        spacing=10,
        wrap=True,
    )

    filter_status = [getattr(state, "recon_status_filter", "all") if state is not None else "all"]
    filter_query = [getattr(state, "recon_search_query", "") if state is not None else ""]
    current_page = [max(1, int(getattr(state, "recon_page", 1))) if state is not None else 1]

    table_host = ft.Container()
    pager_host = ft.Container()
    chips_row = ft.Row(spacing=6, wrap=True)
    search_input = ft.TextField(
        value=filter_query[0],
        hint_text="Поиск контрагента...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        width=260,
        **AppTheme.field_style(dark_mode),
    )

    def _sync_state() -> None:
        if state is not None:
            state.recon_status_filter = filter_status[0]
            state.recon_search_query = filter_query[0]
            state.recon_page = current_page[0]

    def _on_page_change(new_page: int) -> None:
        current_page[0] = new_page
        _sync_state()
        _render_in_place()
        if page is not None and hasattr(page, "update"):
            page.update()

    def _reset_filters() -> None:
        filter_status[0] = "all"
        filter_query[0] = ""
        current_page[0] = 1
        search_input.value = ""
        _sync_state()
        _render_in_place()
        if page is not None and hasattr(page, "update"):
            page.update()

    def _select_status(st_key: str) -> None:
        filter_status[0] = st_key
        current_page[0] = 1
        _sync_state()
        _render_in_place()
        if page is not None and hasattr(page, "update"):
            page.update()

    def _make_chip_select(key: str) -> Callable[[Any], None]:
        return lambda _e: _select_status(key)

    def _render_in_place() -> None:
        chips_row.controls = [
            ft.Chip(
                label=ft.Text(
                    lbl,
                    size=11,
                    weight=ft.FontWeight.W_600 if filter_status[0] == key else ft.FontWeight.W_400,
                    color=AppTheme.PRIMARY if filter_status[0] == key else AppTheme.text(dark_mode),
                ),
                selected=filter_status[0] == key,
                selected_color=ft.Colors.with_opacity(0.18, AppTheme.PRIMARY),
                show_checkmark=False,
                on_select=_make_chip_select(key),
            )
            for key, lbl in _STATUS_FILTERS
        ]
        filtered = _filter_recon_rows(results, filter_query[0], filter_status[0])
        pg = PaginationState(total_items=len(filtered), page_size=25, current_page=current_page[0])
        if pg.current_page > pg.total_pages:
            pg.current_page = pg.total_pages
            current_page[0] = pg.total_pages
        page_slice = paginate_rows(filtered, page=pg.current_page, page_size=pg.page_size)
        table_host.content = _build_results_table(page_slice, dark_mode, on_create_alias, _reset_filters)
        pager_host.content = (
            build_paginated_grid_controls(pg, _on_page_change) if filtered else ft.Container()
        )

    def _on_search_change(e: ft.Event[ft.TextField]) -> None:
        filter_query[0] = e.control.value or ""
        current_page[0] = 1
        _sync_state()
        _render_in_place()
        if page is not None and hasattr(page, "update"):
            page.update()

    search_input.on_change = _on_search_change
    _render_in_place()

    toolbar = ft.Row(
        controls=[search_input, chips_row],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        wrap=True,
    )

    results_card = card_container(
        content=ft.Column(controls=[toolbar, table_host, pager_host], spacing=10),
        title=f"Результаты сверки ({len(results)} записей)",
        icon=cast(str, ft.Icons.CHECKLIST),
        dark_mode=dark_mode,
    )

    return [audit_metrics, results_card]
