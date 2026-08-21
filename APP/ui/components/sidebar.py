"""Modern Navigation Sidebar Component - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Callable
import flet as ft
from ui.state import AppState
from ui.theme import AppTheme


def build_sidebar(
    state: AppState,
    on_nav_change: Callable[[int], None],
) -> ft.NavigationRail:
    """Build the clean vertical navigation rail."""

    destinations = [
        ft.NavigationRailDestination(
            icon=ft.Icons.TABLE_CHART_OUTLINED,
            selected_icon=ft.Icons.TABLE_CHART,
            label="Сводка",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.ACCOUNT_BALANCE_OUTLINED,
            selected_icon=ft.Icons.ACCOUNT_BALANCE,
            label="РСЧ",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.DIFFERENCE_OUTLINED,
            selected_icon=ft.Icons.DIFFERENCE,
            label="Сверка",
        ),
        ft.NavigationRailDestination(
            icon=ft.Icons.AUTO_AWESOME_OUTLINED,
            selected_icon=ft.Icons.AUTO_AWESOME,
            label="Универсальный сверщик",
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
            label="Логи / Диагностика",
        ),
    ]

    return ft.NavigationRail(
        selected_index=state.active_nav_index,
        label_type=ft.NavigationRailLabelType.ALL,
        min_width=92,
        min_extended_width=180,
        destinations=destinations,
        on_change=lambda e: on_nav_change(e.control.selected_index),
        bgcolor=ft.Colors.SURFACE,
        indicator_color=ft.Colors.with_opacity(0.12, AppTheme.PRIMARY),
        indicator_shape=ft.RoundedRectangleBorder(radius=8),
    )
