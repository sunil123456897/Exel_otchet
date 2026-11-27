"""Customer Aliases View (Synonyms Mapping) - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Any, Callable, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.primitives import (
    close_dialog,
    confirm_dialog,
    metric_strip,
    page_header,
    primary_button,
)
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container


def _open_edit_dialog(
    page: ft.Page,
    state: AppState,
    bridge: BackendBridge,
    alias_item: dict[str, Any],
    on_saved: Callable[[], None],
) -> None:
    aid = alias_item.get("id")
    if aid is None:
        return

    edit_master = ft.TextField(
        label="Имя в Мастер-отчете",
        value=alias_item.get("master_customer", ""),
        dense=True,
        width=320,
    )
    edit_rsch = ft.TextField(
        label="Имя в РСЧ / Выписке",
        value=alias_item.get("rsch_customer", ""),
        dense=True,
        width=320,
    )
    edit_notes = ft.TextField(
        label="Примечание",
        value=alias_item.get("notes", "") or "",
        dense=True,
        width=320,
    )

    def _save_edit(_e: Any) -> None:
        m = edit_master.value.strip() if edit_master.value else ""
        r = edit_rsch.value.strip() if edit_rsch.value else ""
        n = edit_notes.value.strip() if edit_notes.value else ""
        if not m or not r:
            state.show_toast("Имена не могут быть пустыми", "warning")
            return
        if bridge.update_alias(aid, m, r, n):
            close_dialog(page, dlg)
            on_saved()

    dlg: ft.AlertDialog = ft.AlertDialog(
        title=ft.Text("Редактировать синоним", weight=ft.FontWeight.BOLD, size=15),
        content=ft.Column(
            controls=[edit_master, edit_rsch, edit_notes],
            tight=True,
            spacing=10,
        ),
        actions=[
            ft.TextButton("Отмена", on_click=lambda _e: close_dialog(page, dlg)),
            primary_button("Сохранить", _save_edit, icon=ft.Icons.SAVE),
        ],
    )
    page.show_dialog(dlg)


def _build_alias_row(
    idx: int,
    item: dict[str, Any],
    state: AppState,
    page: ft.Page,
    bridge: BackendBridge,
    on_refresh: Callable[[], None],
) -> ft.DataRow:
    alias_id = item.get("id")
    m_name = str(item.get("master_customer", ""))
    r_name = str(item.get("rsch_customer", ""))
    notes = str(item.get("notes", "") or "—")
    row_bg = AppTheme.surface_alt(state.dark_mode) if idx % 2 == 1 else ft.Colors.TRANSPARENT

    def _request_delete() -> None:
        if alias_id is None:
            return

        def _confirm_del() -> None:
            if bridge.delete_alias(alias_id):
                on_refresh()

        confirm_dialog(
            page,
            "Удалить синоним",
            f"Удалить связку '{m_name}'  ↔  '{r_name}'?",
            "Удалить",
            _confirm_del,
        )

    item_copy = dict(item)

    return ft.DataRow(
        color=row_bg,
        cells=[
            ft.DataCell(ft.Text(m_name, weight=ft.FontWeight.W_500, size=13, color=AppTheme.text(state.dark_mode))),
            ft.DataCell(ft.Icon(ft.Icons.COMPARE_ARROWS, size=14, color=AppTheme.PRIMARY)),
            ft.DataCell(ft.Text(r_name, weight=ft.FontWeight.W_500, size=13, color=AppTheme.text(state.dark_mode))),
            ft.DataCell(ft.Text(notes, size=12, color=AppTheme.muted(state.dark_mode))),
            ft.DataCell(
                ft.Row(
                    controls=[
                        ft.IconButton(
                            icon=ft.Icons.EDIT,
                            icon_size=16,
                            tooltip="Редактировать",
                            on_click=lambda _e: _open_edit_dialog(
                                page, state, bridge, item_copy, on_refresh
                            ),
                        ),
                        ft.IconButton(
                            icon=ft.Icons.DELETE_OUTLINE,
                            icon_size=16,
                            icon_color=AppTheme.ERROR,
                            tooltip="Удалить синоним",
                            on_click=lambda _e: _request_delete(),
                        ),
                    ],
                    spacing=2,
                    tight=True,
                )
            ),
        ],
    )


def _build_add_card(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
    on_added: Callable[[], None],
) -> ft.Control:
    f_style = AppTheme.field_style(state.dark_mode)
    master_input = ft.TextField(
        label="Имя в Мастер-отчете",
        hint_text="Например: ООО Ромашка",
        value=state.pending_alias_master or "",
        dense=True,
        width=240,
        **f_style,
    )
    rsch_input = ft.TextField(
        label="Имя в РСЧ / Выписке",
        hint_text="Например: РОМАШКА ООО",
        value=state.pending_alias_rsch or "",
        dense=True,
        width=240,
        **f_style,
    )
    notes_input = ft.TextField(
        label="Примечание",
        hint_text="Опционально",
        dense=True,
        width=200,
        **f_style,
    )

    def _save_new_alias(_e: Any = None) -> None:
        m_val = master_input.value.strip() if master_input.value else ""
        r_val = rsch_input.value.strip() if rsch_input.value else ""
        n_val = notes_input.value.strip() if notes_input.value else ""

        if not m_val or not r_val:
            state.show_toast("Заполните оба имени контрагента", "warning")
            return

        if bridge.save_alias(m_val, r_val, n_val):
            state.pending_alias_master = ""
            state.pending_alias_rsch = ""
            master_input.value = ""
            rsch_input.value = ""
            notes_input.value = ""
            on_added()

    def _focus_rsch(_e: Any = None) -> None:
        if hasattr(page, "run_task"):
            page.run_task(rsch_input.focus)

    master_input.on_submit = _focus_rsch
    rsch_input.on_submit = _save_new_alias
    notes_input.on_submit = _save_new_alias

    add_btn = primary_button("Добавить синоним", _save_new_alias, icon=ft.Icons.ADD)

    # Keep exact slot order [master_input, icon, rsch_input, notes_input, add_btn].
    return card_container(
        content=ft.Row(
            controls=[
                master_input,
                ft.Icon(ft.Icons.SYNC_ALT, color=AppTheme.PRIMARY, size=16),
                rsch_input,
                notes_input,
                add_btn,
            ],
            alignment=ft.MainAxisAlignment.START,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            spacing=10,
        ),
        title="Добавить синоним контрагента",
        icon=cast(str, ft.Icons.ADD_LINK),
        subtitle="Связывает разные варианты написания компании в мастер-отчете и банковских выписках",
        dark_mode=state.dark_mode,
    )


def build_aliases_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the customer aliases management view."""
    search_query = [""]
    aliases_list: list[dict[str, Any]] = bridge.get_all_aliases()
    count_text = ft.Text(
        f"Показано: {len(aliases_list)}",
        size=12,
        font_family=MONO_FONT,
        color=AppTheme.muted(state.dark_mode),
    )
    header_meta_host = ft.Container(
        content=metric_strip(
            [("Связок", len(aliases_list), AppTheme.PRIMARY)],
            dark_mode=state.dark_mode,
        )
    )
    table_container = ft.Container()

    def _render_rows() -> list[ft.DataRow]:
        count_text.value = f"Показано: {len(aliases_list)}"
        rows = [
            _build_alias_row(idx, item, state, page, bridge, _refresh_table)
            for idx, item in enumerate(aliases_list)
        ]
        if not rows:
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text("Синонимы не найдены", color=AppTheme.muted(state.dark_mode))),
                        ft.DataCell(ft.Text("—")),
                        ft.DataCell(ft.Text("—")),
                        ft.DataCell(ft.Text("—")),
                        ft.DataCell(ft.Text("—")),
                    ]
                )
            )
        return rows

    def _update_table_control() -> None:
        def _col(title: str) -> ft.DataColumn:
            return ft.DataColumn(label=cast(Any, ft.Text(title, weight=ft.FontWeight.BOLD, size=12, color=AppTheme.text(state.dark_mode))))

        table_container.content = ft.DataTable(
            columns=[
                _col("Имя в Мастер-отчете"),
                _col(""),
                _col("Имя в РСЧ / Выписке"),
                _col("Примечание"),
                _col("Действия"),
            ],
            rows=_render_rows(),
            heading_row_height=36,
            data_row_min_height=36,
            data_row_max_height=40,
            column_spacing=36,
        )

    def _refresh_table() -> None:
        nonlocal aliases_list
        q = search_query[0]
        all_aliases = bridge.get_all_aliases()
        aliases_list = bridge.search_aliases(q) if q.strip() else all_aliases
        header_meta_host.content = metric_strip(
            [("Связок", len(all_aliases), AppTheme.PRIMARY)],
            dark_mode=state.dark_mode,
        )
        _update_table_control()
        page.update()

    def _on_search(val: str) -> None:
        search_query[0] = val
        _refresh_table()

    _update_table_control()

    search_field = ft.TextField(
        hint_text="Поиск по контрагенту...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        on_change=lambda e: _on_search(e.control.value or ""),
        width=270,
        **AppTheme.field_style(state.dark_mode),
    )

    add_card = _build_add_card(state, bridge, page, _refresh_table)

    list_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[search_field, count_text],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    wrap=True,
                ),
                table_container,
            ],
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        title="Справочник соответствий контрагентов",
        icon=cast(str, ft.Icons.FORMAT_LIST_BULLETED),
        subtitle="Активные связки для автоматического сопоставления при сверке",
        dark_mode=state.dark_mode,
    )

    return ft.Column(
        controls=[
            page_header(
                "Справочник синонимов",
                "Соответствия названий контрагентов между мастер-отчетом и банковскими выписками",
                dark_mode=state.dark_mode,
                meta=header_meta_host,
            ),
            add_card,
            list_card,
        ],
        spacing=16,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
