"""Regression and ergonomics tests for Master-Report UI overhaul."""

from __future__ import annotations

import ast
import datetime as dt
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import flet as ft

from ui.app import _is_rail_extended
from ui.components.command_palette import build_command_items, show_command_palette
from ui.components.header import build_header
from ui.components.paginated_grid import PaginationState, build_paginated_grid_controls
from ui.components.primitives import list_row_item, metric_strip
from ui.components.status_bar import build_status_bar
from ui.shortcuts import trigger_active_tab_action
from ui.state import AppState
from ui.theme import AppTheme, card_container, hotkey_badge
from ui.views.aliases_view import build_aliases_view
from ui.views.consolidation_view import build_consolidation_view
from ui.views.diagnostics_view import _filter_log_lines, build_diagnostics_view
from ui.views.employees_view import build_employees_view
from ui.views.reconciliation_components import build_results_section
from ui.views.reconciliation_view import build_reconciliation_view
from ui.views.settings_view import _parse_backup_keep, _parse_drives, build_settings_view
from ui.views.universal_mapper_view import build_universal_mapper_view


class _ErgonomicsMockPage:
    """Headless mock page supporting dialogs, services, updates, and theme props."""

    def __init__(self) -> None:
        self.overlay: list[Any] = []
        self.services: list[Any] = []
        self.controls: list[Any] = []
        self.theme_mode: ft.ThemeMode | None = None
        self.theme: ft.Theme | None = None
        self.dark_theme: ft.Theme | None = None
        self.theme_animation_style: ft.AnimationStyle | None = None
        self.bgcolor: str | None = None
        self.current_dialog: Any = None
        self.update_count: int = 0

    def update(self) -> None:
        self.update_count += 1

    def show_dialog(self, dialog: Any) -> None:
        self.current_dialog = dialog
        if hasattr(dialog, "open"):
            dialog.open = True

    def pop_dialog(self) -> None:
        if self.current_dialog is not None and hasattr(self.current_dialog, "open"):
            self.current_dialog.open = False
        self.current_dialog = None


class _StubErgonomicsBridge:
    """Minimal bridge spy isolating tests from filesystem and SQLite."""

    def __init__(self, state: AppState) -> None:
        self.state = state
        self.app_root = Path("APP")
        self.config_path = Path("APP/config.yaml")
        self.deleted_employees: list[str] = []
        self.deleted_aliases: list[int] = []
        self.consolidation_runs: int = 0
        self.suggested_master: Path | None = None
        self.suggested_rsch: Path | None = None
        self.saved_settings: list[tuple[str | None, str | None, int | None, list[str] | None]] = []
        self._aliases: list[dict[str, Any]] = [
            {"id": 10, "master_customer": "ООО Альфа", "rsch_customer": "АЛЬФА ООО", "notes": "n1"},
            {"id": 11, "master_customer": "ООО Бета", "rsch_customer": "БЕТА ООО", "notes": ""},
        ]

    def refresh_network_and_employees(self) -> None:
        pass

    def run_consolidation(self) -> None:
        self.consolidation_runs += 1

    def get_suggested_reconciliation_files(self) -> tuple[Path | None, Path | None]:
        return self.suggested_master, self.suggested_rsch

    def run_rsch(self, sources: list[Path]) -> None:
        pass

    def open_file(self, path: Path) -> None:
        pass

    def open_folder(self, path: Path | str) -> None:
        pass

    def add_employee_with_file(self, name: str, file_path: str) -> bool:
        return True

    def delete_employee(self, name: str) -> bool:
        self.deleted_employees.append(name)
        self.state.employees_map.pop(name, None)
        return True

    def get_all_aliases(self) -> list[dict[str, Any]]:
        return list(self._aliases)

    def search_aliases(self, q: str) -> list[dict[str, Any]]:
        low = q.lower()
        return [a for a in self._aliases if low in a["master_customer"].lower()]

    def delete_alias(self, alias_id: int) -> bool:
        self.deleted_aliases.append(alias_id)
        self._aliases = [a for a in self._aliases if a["id"] != alias_id]
        return True

    def get_paths_config(self) -> dict[str, Any]:
        return {"master_file": "Master_Report.xlsx", "output_dir": "output"}

    def get_network_config(self) -> dict[str, Any]:
        return {"drive_letters": ["Q", "Z"]}

    def get_backup_config(self) -> dict[str, Any]:
        return {"excel_keep": 10}

    def save_app_settings(
        self,
        master_file: str | None = None,
        output_dir: str | None = None,
        backup_keep: int | None = None,
        drive_letters: list[str] | None = None,
    ) -> bool:
        self.saved_settings.append((master_file, output_dir, backup_keep, drive_letters))
        return True


def _walk_controls(root: Any) -> list[Any]:
    found: list[Any] = []
    stack: list[Any] = [root]
    while stack:
        node = stack.pop()
        found.append(node)
        rows = getattr(node, "rows", None)
        if isinstance(rows, list):
            for row in reversed(rows):
                for cell in reversed(getattr(row, "cells", [])):
                    stack.append(cell)
        controls = getattr(node, "controls", None)
        if isinstance(controls, list):
            stack.extend(reversed(controls))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
        leading = getattr(node, "leading", None)
        if leading is not None:
            stack.append(leading)
    return found


def test_theme_helpers_and_on_primary_hotkey_badge() -> None:
    assert AppTheme.canvas(True) == AppTheme.DARK_BG
    assert AppTheme.canvas(False) == AppTheme.LIGHT_BG
    assert AppTheme.rail_bg(True) == AppTheme.DARK_RAIL
    assert AppTheme.text(True) == AppTheme.DARK_TEXT
    assert AppTheme.muted(False) == AppTheme.LIGHT_MUTED
    assert AppTheme.input_border(True) != AppTheme.input_border(False)

    f_dark = AppTheme.field_style(True)
    d_light = AppTheme.dropdown_style(False)
    assert f_dark["color"] == AppTheme.DARK_TEXT
    assert d_light["bgcolor"] == AppTheme.LIGHT_SURFACE

    page: Any = _ErgonomicsMockPage()
    AppTheme.apply_to_page(page, dark_mode=True)
    assert page.dark_theme is not None
    assert page.theme is not None
    assert page.theme.color_scheme.surface_container == AppTheme.DARK_SURFACE_VARIANT
    assert page.theme_animation_style == ft.AnimationStyle.no_animation()

    cta_badge = hotkey_badge("Ctrl+Enter", on_primary=True)
    cta_text = cta_badge.content
    assert isinstance(cta_text, ft.Text)
    assert cta_text.color == ft.Colors.WHITE

    neutral_badge = hotkey_badge("Ctrl+K", on_primary=False)
    neutral_text = neutral_badge.content
    assert isinstance(neutral_text, ft.Text)
    assert neutral_text.color == AppTheme.PRIMARY


def test_command_palette_filtering_and_execution() -> None:
    state = AppState()
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)
    nav_calls: list[int] = []
    theme_toggles: list[int] = []
    shortcut_opens: list[int] = []

    items = build_command_items(
        state,
        bridge,
        on_nav_change=nav_calls.append,
        on_toggle_theme=lambda: theme_toggles.append(1),
        on_show_shortcuts=lambda: shortcut_opens.append(1),
    )
    assert len(items) >= 14

    dlg = show_command_palette(
        page,
        state,
        bridge,
        on_nav_change=nav_calls.append,
        on_toggle_theme=lambda: theme_toggles.append(1),
        on_show_shortcuts=lambda: shortcut_opens.append(1),
    )
    assert page.current_dialog is dlg
    col = dlg.content
    assert isinstance(col, ft.Column)
    search_box = col.controls[0]
    results_list = col.controls[2]
    assert isinstance(search_box, ft.TextField)
    assert isinstance(results_list, ft.ListView)

    # Filter for reconciliation item and trigger first match
    assert search_box.on_change is not None
    cast(Any, search_box.on_change)(SimpleNamespace(control=SimpleNamespace(value="сверка")))
    assert 1 <= len(results_list.controls) <= 4
    first_item = results_list.controls[0]
    assert isinstance(first_item, ft.Container) and first_item.on_click is not None
    cast(Any, first_item.on_click)(None)
    assert nav_calls == [2]
    assert dlg.open is False

    # Re-open and test zero-match empty message
    dlg2 = show_command_palette(
        page,
        state,
        bridge,
        on_nav_change=nav_calls.append,
        on_toggle_theme=lambda: theme_toggles.append(1),
        on_show_shortcuts=lambda: shortcut_opens.append(1),
    )
    col2 = dlg2.content
    assert isinstance(col2, ft.Column)
    sb2 = col2.controls[0]
    rl2 = col2.controls[2]
    assert isinstance(sb2, ft.TextField) and sb2.on_change is not None
    assert isinstance(rl2, ft.ListView)
    cast(Any, sb2.on_change)(SimpleNamespace(control=SimpleNamespace(value="несуществующая_команда_xyz")))
    assert len(rl2.controls) == 1
    empty_box = cast(ft.Container, rl2.controls[0])
    assert isinstance(empty_box.content, ft.Text)
    assert "Команды не найдены" in str(empty_box.content.value)


def test_consolidation_in_place_search_and_inverted_period_warning() -> None:
    state = AppState()
    state.employees_map = {
        "Александра П": [{"path": "Q:/a.xlsx"}],
        "Борис М": [],
    }
    rebuilds: list[int] = []
    state.add_listener(lambda: rebuilds.append(1))
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)

    view = build_consolidation_view(state, bridge, page)
    fields = [c for c in _walk_controls(view) if isinstance(c, ft.TextField)]
    assert len(fields) == 1
    search_field = fields[0]
    assert search_field.on_change is not None

    cast(Any, search_field.on_change)(SimpleNamespace(control=SimpleNamespace(value="Борис")))
    assert rebuilds == []
    texts = [c.value for c in _walk_controls(view) if isinstance(c, ft.Text) and c.value]
    assert any("Показано 1 из 2" in str(t) for t in texts)

    # Inverted date range disables primary launch button and shows warning
    state.period_mode = True
    state.start_date = dt.date(2026, 11, 20)
    state.end_date = dt.date(2026, 11, 10)
    view_bad = build_consolidation_view(state, bridge, page)
    bad_texts = [c.value for c in _walk_controls(view_bad) if isinstance(c, ft.Text) and c.value]
    assert any("позже даты окончания" in str(t) for t in bad_texts)
    buttons = [c for c in _walk_controls(view_bad) if isinstance(c, ft.Button)]
    assert any(b.disabled is True for b in buttons)


def test_reconciliation_results_chips_search_and_pagination() -> None:
    state = AppState()
    page: Any = _ErgonomicsMockPage()
    results = [
        {"customer": f"Клиент {i:02d}", "amount": f"{1000 + i}.00", "status": "EXACT"}
        for i in range(28)
    ]
    results.extend(
        [
            {"customer": "Неизвестный 1", "amount": "500.00", "status": "UNMAPPED"},
            {"customer": "Синоним 1", "amount": "750.00", "status": "ALIAS"},
        ]
    )

    alias_clicks: list[str] = []
    metrics_strip, results_card = build_results_section(
        results, dark_mode=False, on_create_alias=alias_clicks.append, state=state, page=page
    )
    assert isinstance(metrics_strip, ft.Row)
    pg_default = PaginationState(total_items=len(results), page_size=25, current_page=1)
    assert pg_default.total_pages == 2

    tables = [c for c in _walk_controls(results_card) if isinstance(c, ft.DataTable)]
    assert len(tables) == 1
    assert len(tables[0].rows) == 25

    chips = [c for c in _walk_controls(results_card) if isinstance(c, ft.Chip)]
    unmapped_chip = next(
        c for c in chips if isinstance(c.label, ft.Text) and c.label.value == "Не сопоставлено (1)"
    )
    assert unmapped_chip.on_click is None
    assert unmapped_chip.on_select is not None
    cast(Any, unmapped_chip.on_select)(None)
    assert state.recon_status_filter == "unmapped"
    tables_after = [c for c in _walk_controls(results_card) if isinstance(c, ft.DataTable)]
    assert len(tables_after[0].rows) == 1

    # Verify search narrowing in-place updates state and table
    search_box = next(c for c in _walk_controls(results_card) if isinstance(c, ft.TextField))
    all_chip = next(c for c in chips if isinstance(c.label, ft.Text) and c.label.value == "Все (30)")
    assert all_chip.on_click is None
    assert all_chip.on_select is not None
    cast(Any, all_chip.on_select)(None)
    assert search_box.on_change is not None
    cast(Any, search_box.on_change)(SimpleNamespace(control=SimpleNamespace(value="Синоним")))
    assert state.recon_search_query == "Синоним"
    tables_searched = [c for c in _walk_controls(results_card) if isinstance(c, ft.DataTable)]
    assert len(tables_searched[0].rows) == 1


def test_employees_and_aliases_delete_require_confirm_modal() -> None:
    state = AppState()
    state.employees_map = {"Тест Сотрудник": []}
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)

    emp_view = build_employees_view(state, bridge, page)
    del_emp_btns = [
        c
        for c in _walk_controls(emp_view)
        if isinstance(c, ft.IconButton) and "Удалить сотрудника" in str(c.tooltip or "")
    ]
    assert len(del_emp_btns) == 1
    assert del_emp_btns[0].on_click is not None
    cast(Any, del_emp_btns[0].on_click)(None)
    assert bridge.deleted_employees == []
    assert isinstance(page.current_dialog, ft.AlertDialog)
    confirm_btn = cast(ft.Button, page.current_dialog.actions[-1])
    assert confirm_btn.on_click is not None
    cast(Any, confirm_btn.on_click)(None)
    assert bridge.deleted_employees == ["Тест Сотрудник"]

    page.pop_dialog()
    alias_view = build_aliases_view(state, bridge, page)
    del_alias_btns = [
        c
        for c in _walk_controls(alias_view)
        if isinstance(c, ft.IconButton) and c.tooltip == "Удалить синоним"
    ]
    assert len(del_alias_btns) == 2
    assert del_alias_btns[0].on_click is not None
    cast(Any, del_alias_btns[0].on_click)(None)
    assert bridge.deleted_aliases == []
    assert isinstance(page.current_dialog, ft.AlertDialog)
    alias_confirm_btn = cast(ft.Button, page.current_dialog.actions[-1])
    assert alias_confirm_btn.on_click is not None
    cast(Any, alias_confirm_btn.on_click)(None)
    assert bridge.deleted_aliases == [10]


def test_settings_parsers_and_inline_validation_blocks_bad_saves() -> None:
    assert _parse_backup_keep("") == (10, None)
    assert _parse_backup_keep("15") == (15, None)
    assert _parse_backup_keep("0")[0] is None
    assert _parse_backup_keep("101")[0] is None
    assert _parse_backup_keep("abc")[0] is None

    assert _parse_drives("q, z:") == (["Q", "Z"], None)
    assert _parse_drives("Q, invalid1")[0] is None

    state = AppState()
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)
    view = build_settings_view(state, bridge, page)

    fields = [c for c in _walk_controls(view) if isinstance(c, ft.TextField)]
    keep_field = next(f for f in fields if "бэкап" in str(f.label or "").lower())
    drives_field = next(f for f in fields if "диски" in str(f.label or "").lower())
    save_btn = next(c for c in _walk_controls(view) if isinstance(c, ft.Button))

    keep_field.value = "0"
    drives_field.value = "BAD1"
    assert save_btn.on_click is not None
    cast(Any, save_btn.on_click)(None)
    assert keep_field.error is not None
    assert drives_field.error is not None
    assert bridge.saved_settings == []

    keep_field.value = "12"
    drives_field.value = "Q, R"
    cast(Any, save_btn.on_click)(None)
    assert keep_field.error is None
    assert drives_field.error is None
    assert bridge.saved_settings == [("Master_Report.xlsx", "output", 12, ["Q", "R"])]


def test_diagnostics_filter_log_lines() -> None:
    sample = [
        "10:00:01 [INFO] Старт",
        "10:00:02 [WARNING] Диск Z недоступен",
        "10:00:03 [ERROR] Ошибка строки",
        "10:00:04 [CRITICAL] Сбой базы",
    ]
    assert len(_filter_log_lines(sample, "all", "")) == 4
    errs = _filter_log_lines(sample, "errors", "")
    assert len(errs) == 3
    assert "Старт" not in "\n".join(errs)
    assert _filter_log_lines(sample, "errors", "диск") == [sample[1]]


def test_no_expand_inside_wrap_row_structural_guard() -> None:
    """Prevent Flutter ParentDataWidget release ErrorWidget inside Row(wrap=True)."""
    ui_root = Path("APP/ui")
    violations: list[str] = []
    for py_path in sorted(ui_root.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), str(py_path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn_src = ast.unparse(node.func)
            kw = {k.arg: k.value for k in node.keywords if k.arg}
            if "Row" in fn_src and kw.get("wrap") is not None and ast.unparse(kw["wrap"]) == "True":
                ctrls = kw.get("controls") or (node.args[0] if node.args else None)
                if ctrls is not None and "expand=True" in ast.unparse(ctrls):
                    violations.append(f"{py_path}:{node.lineno}")
    assert violations == []


def test_responsive_rail_width_uses_event_before_stale_window_width() -> None:
    page_narrow = SimpleNamespace(window=SimpleNamespace(width=1260), width=900)
    assert _is_rail_extended(cast(ft.Page, page_narrow)) is False
    resize_narrow = SimpleNamespace(width=900)
    resize_wide = SimpleNamespace(width=1200)
    assert _is_rail_extended(cast(ft.Page, SimpleNamespace(window=SimpleNamespace(width=1260), width=1260)), resize_narrow) is False
    assert _is_rail_extended(cast(ft.Page, page_narrow), resize_wide) is True


def test_diagnostics_view_has_no_unbounded_expand_in_scroll_column() -> None:
    state = AppState()
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)
    view = build_diagnostics_view(state, bridge, page)
    assert isinstance(view, ft.Column)
    assert view.scroll == ft.ScrollMode.AUTO
    assert all(not getattr(ctrl, "expand", False) for ctrl in view.controls)
    fields = [c for c in _walk_controls(view) if isinstance(c, ft.TextField)]
    multiline_log = next(f for f in fields if f.multiline)
    assert not getattr(multiline_log, "expand", False)


def test_command_palette_and_shortcuts_cover_tabs_0_to_3_and_guard_period() -> None:
    state = AppState()
    bridge: Any = _StubErgonomicsBridge(state)
    for idx in (0, 1, 2, 3):
        state.active_nav_index = idx
        items = build_command_items(state, bridge, lambda _: None, lambda: None, lambda: None)
        assert any(i.shortcut == "Ctrl+Enter" for i in items)

    state.active_nav_index = 0
    state.period_mode = True
    state.start_date = dt.date(2026, 11, 25)
    state.end_date = dt.date(2026, 11, 10)
    trigger_active_tab_action(state, bridge)
    assert bridge.consolidation_runs == 0


def test_reconciliation_use_latest_syncs_badges_and_kpi_and_mapper_preset_updates_state(tmp_path: Path) -> None:
    master_f = tmp_path / "Master_Report.xlsx"
    rsch_f = tmp_path / "РСЧ.xlsx"
    master_f.write_bytes(b"ok")
    rsch_f.write_bytes(b"ok")

    state = AppState()
    state.reconciliation_master_path = tmp_path / "missing_m.xlsx"
    state.reconciliation_rsch_path = tmp_path / "missing_r.xlsx"
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)
    bridge.suggested_master = master_f
    bridge.suggested_rsch = rsch_f

    rec_view = build_reconciliation_view(state, bridge, page)
    latest_btn = next(
        c for c in _walk_controls(rec_view)
        if isinstance(c, ft.TextButton) and "Подставить" in str(c.content or "")
    )
    assert latest_btn.on_click is not None
    cast(Any, latest_btn.on_click)(None)
    texts_after = [str(c.value) for c in _walk_controls(rec_view) if isinstance(c, ft.Text) and c.value]
    assert "Найден" in texts_after
    assert any("Готов" in t for t in texts_after)

    state.universal_cols_a = ["Контрагент", "К перечислению"]
    state.universal_cols_b = ["Получатель", "Итого", "Дата"]
    uni_view: Any = build_universal_mapper_view(page, state, bridge)
    wb_chip = next(
        c for c in _walk_controls(uni_view)
        if isinstance(c, ft.Chip) and isinstance(c.label, ft.Text) and "Wildberries" in c.label.value
    )
    assert wb_chip.on_click is not None
    cast(Any, wb_chip.on_click)(None)
    assert state.universal_tolerance == "1.00"
    assert state.universal_map_amount_a == "К перечислению"
    assert state.universal_map_amount_b == "Итого"


def test_antislop_graphite_and_archival_stone_design_invariants() -> None:
    """Guard against regression into generic blue-slate AI dashboard tropes."""
    assert AppTheme.DARK_BG == "#111214"
    assert AppTheme.DARK_SURFACE == "#181a1e"
    assert AppTheme.LIGHT_BG == "#f6f5f1"
    assert AppTheme.LIGHT_SURFACE == "#fcfbf9"

    # card_container header must not wrap icons inside decorative tinted square boxes
    card = card_container(
        content=ft.Text("Body"),
        title="Title",
        icon=cast(str, ft.Icons.STORAGE),
        dark_mode=True,
    )
    col = cast(ft.Column, card.content)
    header_row = cast(ft.Row, col.controls[0])
    title_group = cast(ft.Row, header_row.controls[0])
    assert isinstance(title_group.controls[0], ft.Icon)

    # metric_strip renders unboxed typographic hairline-separated readouts
    strip = metric_strip([("Сотрудников", 12, None), ("Готово", 10, AppTheme.SUCCESS)], dark_mode=True)
    bordered_boxes = [c for c in _walk_controls(strip) if isinstance(c, ft.Container) and c.border is not None]
    assert bordered_boxes == []

    # list_row_item uses bottom hairline separator only, cleared on last row
    mid_row = list_row_item(ft.Text("Row 1"), dark_mode=False, is_last=False)
    last_row = list_row_item(ft.Text("Row 2"), dark_mode=False, is_last=True)
    assert mid_row.border is not None
    assert last_row.border is None

    # Header drive indicators are unboxed (no bordered pill cages around Q:/Z:)
    state = AppState()
    state.dark_mode = True
    state.network_drive_status = {"Q": True, "Z": False}
    state.last_output_path = Path("Master_Report.xlsx")
    hdr = build_header(state, on_toggle_theme=lambda: None, version="5.6")
    q_containers = [
        c
        for c in _walk_controls(hdr)
        if isinstance(c, ft.Container) and "Сетевой диск Q:" in str(c.tooltip or "")
    ]
    assert len(q_containers) == 1
    assert q_containers[0].border is None

    # Status bar Excel trigger is a restrained OutlinedButton, not a competing solid Button
    bar = build_status_bar(state, on_cancel=lambda: None, on_open_file=lambda _: None)
    outlined = [c for c in _walk_controls(bar) if isinstance(c, ft.OutlinedButton)]
    solid_primary = [c for c in _walk_controls(bar) if isinstance(c, ft.Button)]
    assert any("Открыть в Excel" in str(b.content or "") for b in outlined)
    assert solid_primary == []


def test_auditor_flutter_safety_contrast_design_parity_and_live_alias_counter() -> None:
    """Lock in zero non-uniform border_radius, zero negative padding, AA pager, DESIGN.md parity, live alias count."""
    state = AppState()
    state.dark_mode = True
    page: Any = _ErgonomicsMockPage()
    bridge: Any = _StubErgonomicsBridge(state)

    # 1. Command palette rows must not combine border_radius with non-uniform Border.only
    dlg = show_command_palette(page, state, bridge, lambda _: None, lambda: None, lambda: None)
    rows = cast(ft.ListView, cast(ft.Column, dlg.content).controls[2]).controls
    first_row = cast(ft.Container, rows[0])
    assert first_row.border_radius is None
    assert first_row.border is not None

    # 2. card_container with subtitle must never emit negative EdgeInsets padding
    sub_card = card_container(ft.Text("Body"), title="Title", subtitle="Sub", dark_mode=True)
    for node in _walk_controls(sub_card):
        pad = getattr(node, "padding", None)
        if isinstance(pad, ft.Padding):
            assert pad.top >= 0 and pad.bottom >= 0 and pad.left >= 0 and pad.right >= 0

    # 3. DESIGN.md documents exact AppTheme hex constants (zero stale values)
    doc = Path("DESIGN.md").read_text(encoding="utf-8").lower()
    for val in (
        AppTheme.LIGHT_BG,
        AppTheme.LIGHT_RAIL,
        AppTheme.LIGHT_SURFACE,
        AppTheme.LIGHT_BORDER,
        AppTheme.LIGHT_DIVIDER,
        AppTheme.DARK_BG,
        AppTheme.DARK_RAIL,
        AppTheme.DARK_SURFACE,
        AppTheme.DARK_BORDER,
        AppTheme.DARK_DIVIDER,
        AppTheme.SUCCESS_BG,
        AppTheme.SUCCESS_DARK_BG,
        AppTheme.SUCCESS_DARK_FG,
        AppTheme.WARNING_BG,
        AppTheme.WARNING_DARK_BG,
        AppTheme.WARNING_DARK_FG,
        AppTheme.ERROR_BG,
        AppTheme.ERROR_DARK_BG,
        AppTheme.ERROR_DARK_FG,
        AppTheme.INFO_BG,
    ):
        assert val.lower() in doc, f"DESIGN.md missing {val}"

    # 4. Paginated grid footer respects dark_mode AA contrast
    pager_dark = cast(
        ft.Container,
        build_paginated_grid_controls(PaginationState(total_items=30, page_size=25, current_page=1), lambda _: None, dark_mode=True),
    )
    pager_row = cast(ft.Row, pager_dark.content)
    assert cast(ft.Text, pager_row.controls[0]).color == AppTheme.muted(True)

    # 5. Aliases header metric_strip updates immediately on delete
    alias_view = cast(ft.Column, build_aliases_view(state, bridge, page))
    del_btn = next(
        c
        for c in _walk_controls(alias_view)
        if isinstance(c, ft.IconButton) and c.tooltip == "Удалить синоним"
    )
    assert del_btn.on_click is not None
    cast(Any, del_btn.on_click)(None)
    confirm_btn = cast(ft.Button, page.current_dialog.actions[-1])
    assert confirm_btn.on_click is not None
    cast(Any, confirm_btn.on_click)(None)
    header_vals = [c.value for c in _walk_controls(alias_view.controls[0]) if isinstance(c, ft.Text)]
    assert "1" in header_vals and "2" not in header_vals
