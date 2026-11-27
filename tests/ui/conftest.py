"""Fixtures for Modern Flet UI testing."""

from __future__ import annotations

from typing import Any
import pytest
import flet as ft
from ui.state import AppState


class MockWindow:
    """Mirror of flet Page.window (flet >= 0.23 moved window props here)."""

    def __init__(self) -> None:
        self.width: int = 0
        self.height: int = 0
        self.min_width: int = 0
        self.min_height: int = 0


class MockPage:
    """Mock Flet Page for test fixtures."""

    def __init__(self) -> None:
        self.overlay: list[Any] = []
        self.services: list[Any] = []
        self.controls: list[Any] = []
        self.theme_mode: ft.ThemeMode | None = None
        self.theme: ft.Theme | None = None
        self.bgcolor: str | None = None
        self.title: str = ""
        self.padding: int = 0
        self.spacing: int = 0
        self.window = MockWindow()
        self.current_dialog: Any = None
        self.update_count: int = 0
        self.on_close: Any = None
        self.on_disconnect: Any = None
        self.on_keyboard_event: Any = None
        self.clipboard_data: str = ""

    def add(self, *controls: Any) -> None:
        self.controls.extend(controls)

    def update(self) -> None:
        self.update_count += 1

    def run_task(self, coro_func: Any, *args: Any) -> None:
        # Headless no-op: real flet schedules the coroutine on its loop.
        self.last_run_task = coro_func

    def show_dialog(self, dialog: Any) -> None:
        self.current_dialog = dialog
        if hasattr(dialog, "open"):
            dialog.open = True

    def close(self, dialog: Any) -> None:
        if hasattr(dialog, "open"):
            dialog.open = False
        self.update()

    def set_clipboard(self, text: str) -> None:
        self.clipboard_data = text


@pytest.fixture
def flet_state() -> AppState:
    return AppState()


@pytest.fixture
def flet_page() -> MockPage:
    return MockPage()
