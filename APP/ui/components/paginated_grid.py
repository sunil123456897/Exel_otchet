"""Paginated Financial Data Grid Component - Swiss Financial Terminal."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List
import flet as ft
from ui.theme import AppTheme


@dataclass
class PaginationState:
    total_items: int
    page_size: int = 50
    current_page: int = 1

    @property
    def total_pages(self) -> int:
        if self.total_items <= 0:
            return 1
        return math.ceil(self.total_items / max(1, self.page_size))

    @property
    def has_next(self) -> bool:
        return self.current_page < self.total_pages

    @property
    def has_prev(self) -> bool:
        return self.current_page > 1

    @property
    def offset(self) -> int:
        return (self.current_page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


def paginate_rows(
    rows: List[Dict[str, Any]], page: int = 1, page_size: int = 50
) -> List[Dict[str, Any]]:
    start = (page - 1) * page_size
    end = start + page_size
    return rows[start:end]


def filter_financial_rows(
    rows: List[Dict[str, Any]],
    search_query: str = "",
    status_filter: str = "all",
) -> List[Dict[str, Any]]:
    filtered = rows
    if search_query:
        q = search_query.strip().lower()
        filtered = [
            r
            for r in filtered
            if q in str(r.get("customer", "")).lower()
            or q in str(r.get("contractor", "")).lower()
            or q in str(r.get("curator", "")).lower()
            or q in str(r.get("comment", "")).lower()
        ]

    if status_filter and status_filter.lower() != "all":
        st = status_filter.lower()
        filtered = [r for r in filtered if str(r.get("status", "")).lower() == st]

    return filtered


def build_paginated_grid_controls(
    state: PaginationState,
    on_page_change: Callable[[int], None],
    *,
    dark_mode: bool = False,
) -> ft.Control:
    """Build the compact pagination footer with page buttons and stats."""
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Text(
                    f"Записи {state.offset + 1}–{min(state.total_items, state.offset + state.page_size)} из {state.total_items}",
                    size=12,
                    color=AppTheme.muted(dark_mode),
                ),
                ft.Row(
                    controls=[
                        ft.IconButton(
                            icon=ft.Icons.FIRST_PAGE,
                            icon_size=16,
                            disabled=not state.has_prev,
                            tooltip="Первая страница",
                            on_click=lambda e: on_page_change(1),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CHEVRON_LEFT,
                            icon_size=16,
                            disabled=not state.has_prev,
                            tooltip="Предыдущая страница",
                            on_click=lambda e: on_page_change(state.current_page - 1),
                        ),
                        ft.Text(
                            f"Стр. {state.current_page} из {state.total_pages}",
                            size=12,
                            weight=ft.FontWeight.W_500,
                            color=AppTheme.text(dark_mode),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.CHEVRON_RIGHT,
                            icon_size=16,
                            disabled=not state.has_next,
                            tooltip="Следующая страница",
                            on_click=lambda e: on_page_change(state.current_page + 1),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.LAST_PAGE,
                            icon_size=16,
                            disabled=not state.has_next,
                            tooltip="Последняя страница",
                            on_click=lambda e: on_page_change(state.total_pages),
                        ),
                    ],
                    spacing=2,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border=ft.Border.only(top=ft.BorderSide(1, AppTheme.divider(dark_mode))),
    )
