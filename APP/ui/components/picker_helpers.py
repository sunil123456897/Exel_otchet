"""Reusable FilePicker Service Helpers for Flet views."""

from __future__ import annotations

from typing import List
import flet as ft


def get_or_create_clipboard(page: ft.Page) -> ft.Clipboard:
    """Retrieve existing Clipboard service from page or instantiate and register it."""
    for svc in getattr(page, "services", []):
        if isinstance(svc, ft.Clipboard):
            return svc
    clipboard = ft.Clipboard()
    if hasattr(page, "services"):
        page.services.append(clipboard)
    return clipboard


def get_or_create_file_pickers(page: ft.Page, count: int = 2) -> List[ft.FilePicker]:
    """Retrieve existing FilePicker services from page or instantiate and register them."""
    existing_pickers = [s for s in getattr(page, "services", []) if isinstance(s, ft.FilePicker)]
    pickers: List[ft.FilePicker] = list(existing_pickers)

    while len(pickers) < count:
        new_picker = ft.FilePicker()
        if hasattr(page, "services"):
            page.services.append(new_picker)
        pickers.append(new_picker)

    return pickers[:count]
