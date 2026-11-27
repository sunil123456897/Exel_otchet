"""Modern Navigation Sidebar Component - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Callable
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme

NAV_SECTIONS: tuple[str, ...] = (
    "Сводка",
    "Выписки РСЧ",
    "Сверка",
    "Таблицы",
    "Сотрудники",
    "Синонимы",
    "Настройки",
    "Диагностика",
)


def build_sidebar(
    state: AppState,
    on_nav_change: Callable[[int], None],
    extended: bool = True,
) -> ft.NavigationRail:
    """Build the restrained vertical navigation rail (responsive compact/extended)."""
    destinations = [
        ft.NavigationRailDestination(
            icon=ft.Icons.TABLE_CHART_OUTLINED,
            selected_icon=ft.Icons.TABLE_CHART,
            label="Сводка",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.ACCOUNT_BALANCE_OUTLINED,
            selected_icon=ft.Icons.ACCOUNT_BALANCE,
            label="Выписки РСЧ",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.DIFFERENCE_OUTLINED,
            selected_icon=ft.Icons.DIFFERENCE,
            label="Сверка",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.COMPARE_ARROWS_OUTLINED,
            selected_icon=ft.Icons.COMPARE_ARROWS,
            label="Таблицы",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.BADGE_OUTLINED,
            selected_icon=ft.Icons.BADGE,
            label="Сотрудники",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.LINK_OUTLINED,
            selected_icon=ft.Icons.LINK,
            label="Синонимы",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.TUNE_OUTLINED,
            selected_icon=ft.Icons.TUNE,
            label="Настройки",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.TERMINAL_OUTLINED,
            selected_icon=ft.Icons.TERMINAL,
            label="Диагностика",
        ),
    ]

    # Flutter NavigationRail forbids extended=True together with label_type != NONE.
    label_type = (
        ft.NavigationRailLabelType.NONE if extended else ft.NavigationRailLabelType.ALL
    )

    return ft.NavigationRail(
        selected_index=state.active_nav_index,
        extended=extended,
        label_type=label_type,
        min_width=80,
        min_extended_width=196,
        destinations=destinations,
        on_change=lambda e: on_nav_change(e.control.selected_index),
        bgcolor=AppTheme.rail_bg(state.dark_mode),
        indicator_color=ft.Colors.with_opacity(0.10, AppTheme.PRIMARY),
        indicator_shape=ft.RoundedRectangleBorder(radius=6),
        selected_label_text_style=ft.TextStyle(
            color=AppTheme.text(state.dark_mode), weight=ft.FontWeight.W_600, size=13
        ),
        unselected_label_text_style=ft.TextStyle(
            color=AppTheme.muted(state.dark_mode), size=13
        ),
    )
