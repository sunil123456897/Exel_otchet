"""Tests for ConfigController sync, AliasRepository guards, AppState listeners, and Views."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import flet as ft
import pytest

from core.infra.config_controller import ConfigController
from core.infra.customer_alias_repo import CustomerAliasRepository
from core.infra.db_connection import SQLiteConnectionManager
from ui.state import AppState
from ui.views.aliases_view import _build_add_card
from ui.views.diagnostics_view import _copy_logs_to_clipboard
from ui.views.universal_mapper_view import build_universal_mapper_view


class _MockViewPage:
    def __init__(self, with_sync_clipboard: bool = True) -> None:
        self.overlay: list[Any] = []
        self.services: list[Any] = []
        self.copied_text: str | None = None
        self.ran_tasks: list[Any] = []
        self.updated = 0
        if with_sync_clipboard:
            self.set_clipboard = self._sync_set_clipboard

    def _sync_set_clipboard(self, text: str) -> None:
        self.copied_text = text

    def update(self) -> None:
        self.updated += 1

    def run_task(self, coro_fn: Any, *args: Any, **kwargs: Any) -> None:
        self.ran_tasks.append(coro_fn)
        asyncio.run(coro_fn(*args, **kwargs))


class _FakeAliasBridge:
    def __init__(self, save_result: bool = True) -> None:
        self.save_result = save_result
        self.saved_calls: list[tuple[str, str, str]] = []

    def save_alias(self, master: str, rsch: str, notes: str = "") -> bool:
        self.saved_calls.append((master, rsch, notes))
        return self.save_result


def _make_schema_db(db_path: Path) -> SQLiteConnectionManager:
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"
    mgr = SQLiteConnectionManager(db_path, {})
    mgr.init_db(schema_path)
    return mgr


def test_config_controller_save_config_updates_self_config(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("paths:\n  master_file: old.xlsx\n", encoding="utf-8")
    ctl = ConfigController(str(cfg_file))

    new_cfg = {"paths": {"master_file": "new_master.xlsx"}}
    ctl.save_config(new_cfg)
    assert ctl.config == new_cfg

    # Calling save_config() again without arguments must keep new_cfg rather than stale data.
    ctl.save_config()
    reloaded = ConfigController(str(cfg_file))
    assert reloaded.config["paths"]["master_file"] == "new_master.xlsx"


def test_alias_repository_rejects_self_aliases_on_add_and_update(tmp_path: Path) -> None:
    mgr = _make_schema_db(tmp_path / "aliases.db")
    repo = CustomerAliasRepository(mgr)
    with pytest.raises(ValueError, match="идентичны"):
        repo.add_alias("ООО Ромашка", "  ооо ромашка ")

    aid = repo.add_alias("ООО Ромашка", "РОМАШКА ТРЕЙД", "ok")
    assert aid > 0

    with pytest.raises(ValueError, match="идентичны"):
        repo.update_alias(aid, "Альфа", "альфа")

    repo.update_alias(aid, "ООО Альфа", "АЛЬФА-РСЧ", "updated")
    assert repo.is_alias("ООО Альфа", "альфа-рсч") is True


def test_app_state_log_listener_does_not_trigger_view_rebuilds() -> None:
    state = AppState()
    view_rebuilds = [0]
    log_updates = [0]

    state.add_listener(lambda: view_rebuilds.__setitem__(0, view_rebuilds[0] + 1))
    state.set_log_listener(lambda: log_updates.__setitem__(0, log_updates[0] + 1))

    state.append_log("line 1")
    state.append_log("line 2")
    assert log_updates[0] == 2
    assert view_rebuilds[0] == 0

    state.remove_log_listener(state._log_listeners[0])
    state.append_log("line 3")
    assert log_updates[0] == 2


def test_aliases_add_card_preserves_pending_values_until_saved() -> None:
    state = AppState()
    state.pending_alias_master = "ООО Источник"
    state.pending_alias_rsch = "ООО Банк"
    page: Any = _MockViewPage()

    # 1. Failed save must keep pending values so the user doesn't lose input.
    fail_bridge: Any = _FakeAliasBridge(save_result=False)
    added_calls = [0]
    card_fail = _build_add_card(state, fail_bridge, page, lambda: added_calls.__setitem__(0, 1))
    row = card_fail.content.controls[-1]
    assert row.controls[0].value == "ООО Источник"
    assert row.controls[2].value == "ООО Банк"
    add_btn = row.controls[4]
    add_btn.on_click(None)
    assert state.pending_alias_master == "ООО Источник"
    assert state.pending_alias_rsch == "ООО Банк"
    assert added_calls[0] == 0

    # 2. Successful save clears pending values and refreshes table.
    ok_bridge: Any = _FakeAliasBridge(save_result=True)
    card_ok = _build_add_card(state, ok_bridge, page, lambda: added_calls.__setitem__(0, 1))
    row_ok = card_ok.content.controls[-1]
    row_ok.controls[4].on_click(None)
    assert state.pending_alias_master == ""
    assert state.pending_alias_rsch == ""
    assert added_calls[0] == 1


def test_universal_mapper_view_restores_saved_state(tmp_path: Path) -> None:
    state = AppState()
    state.universal_file_a = tmp_path / "a.xlsx"
    state.universal_sheets_a = ["Лист 1", "Продажи"]
    state.universal_sheet_a = "Продажи"
    state.universal_cols_a = ["Контрагент", "Сумма", "ID", "Дата"]
    state.universal_map_name_a = "Контрагент"
    state.universal_map_amount_a = "Сумма"
    state.universal_map_id_a = "ID"
    state.universal_map_date_a = "Дата"
    state.universal_tolerance = "5.00"

    page: Any = _MockViewPage()
    view: Any = build_universal_mapper_view(page, state, bridge=object())  # type: ignore[arg-type]
    cards_row = view.controls[1]
    card_a = cards_row.controls[0]
    card_col = card_a.content.controls[-1]
    sheet_dd = card_col.controls[0].controls[2]
    col_name_dd, col_amt_dd = card_col.controls[1].controls
    actions_col = view.controls[2].content.controls[-1]
    tolerance_input = actions_col.controls[2].controls[0]

    assert sheet_dd.value == "Продажи"
    assert col_name_dd.value == "Контрагент"
    assert col_amt_dd.value == "Сумма"
    assert tolerance_input.value == "5.00"


def test_diagnostics_copy_logs_supports_sync_and_async_clipboard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = AppState()
    sync_page: Any = _MockViewPage(with_sync_clipboard=True)
    _copy_logs_to_clipboard(sync_page, state, "sync log line")
    assert sync_page.copied_text == "sync log line"

    # Async Flet 0.86 path when page.set_clipboard is not provided.
    copied_async: list[str] = []

    class _FakeClipboard(ft.Clipboard):
        async def set(self, value: str) -> None:
            copied_async.append(value)

    async_page: Any = _MockViewPage(with_sync_clipboard=False)
    async_page.services.append(_FakeClipboard())
    _copy_logs_to_clipboard(async_page, state, "async log line")
    assert copied_async == ["async log line"]
