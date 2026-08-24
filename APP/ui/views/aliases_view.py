"""Customer Aliases View (Synonyms Mapping) - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Any, cast

import flet as ft
from ui.bridge import BackendBridge
from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card


def build_aliases_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the customer aliases management view."""

    search_query = [""]
    aliases_list = bridge.get_all_aliases()

    # Form inputs for new alias
    master_input = ft.TextField(
        label="Имя в Мастер-отчете",
        hint_text="Например: ООО Ромашка",
        value=state.pending_alias_master or "",
        dense=True,
        width=250,
    )
    rsch_input = ft.TextField(
        label="Имя в РСЧ / Выписке",
        hint_text="Например: РОМАШКА ООО",
        value=state.pending_alias_rsch or "",
        dense=True,
        width=250,
    )
    notes_input = ft.TextField(
        label="Заметка / Примечание",
        hint_text="Опционально",
        dense=True,
        width=200,
    )

    # Clear pending state once consumed
    state.pending_alias_master = ""
    state.pending_alias_rsch = ""

    def _save_new_alias() -> None:
        m_val = master_input.value.strip() if master_input.value else ""
        r_val = rsch_input.value.strip() if rsch_input.value else ""
        n_val = notes_input.value.strip() if notes_input.value else ""

        if not m_val or not r_val:
            state.show_toast("Заполните оба имени контрагента", "warning")
            return

        if bridge.save_alias(m_val, r_val, n_val):
            master_input.value = ""
            rsch_input.value = ""
            notes_input.value = ""
            _refresh_table()

    def _focus_rsch() -> None:
        if hasattr(page, "run_task"):
            page.run_task(rsch_input.focus)

    master_input.on_submit = _focus_rsch
    rsch_input.on_submit = _save_new_alias
    notes_input.on_submit = _save_new_alias

    add_btn = ft.Button(
        content="Добавить синоним",
        icon=ft.Icons.ADD,
        style=ft.ButtonStyle(
            color=ft.Colors.WHITE,
            bgcolor=AppTheme.PRIMARY,
            padding=ft.Padding.symmetric(horizontal=16, vertical=10),
            shape=ft.RoundedRectangleBorder(radius=6),
        ),
        on_click=_save_new_alias,
    )

    add_card = card_container(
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
        subtitle="Связывает разные варианты написания одной компании в Мастер-отчете и банковских выписках",
    )

    # Search bar & counter
    count_text = ft.Text(
        f"Всего синонимов: {len(aliases_list)}", size=12, color=AppTheme.TEXT_MUTED
    )

    def _on_search(val: str) -> None:
        search_query[0] = val
        nonlocal aliases_list
        aliases_list = bridge.search_aliases(val) if val.strip() else bridge.get_all_aliases()
        _update_table_control()
        page.update()

    search_field = ft.TextField(
        hint_text="Быстрый поиск по имени контрагента...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        on_change=lambda e: _on_search(e.control.value or ""),
        width=280,
    )

    table_container = ft.Container()

    def _open_edit_dialog(alias_item: dict[str, Any]) -> None:
        aid = alias_item.get("id")
        if aid is None:
            return

        edit_master = ft.TextField(
            label="Имя в Мастер-отчете",
            value=alias_item.get("master_customer", ""),
            dense=True,
            width=300,
        )
        edit_rsch = ft.TextField(
            label="Имя в РСЧ / Выписке",
            value=alias_item.get("rsch_customer", ""),
            dense=True,
            width=300,
        )
        edit_notes = ft.TextField(
            label="Примечание",
            value=alias_item.get("notes", "") or "",
            dense=True,
            width=300,
        )

        def _save_edit(e: Any) -> None:
            m = edit_master.value.strip() if edit_master.value else ""
            r = edit_rsch.value.strip() if edit_rsch.value else ""
            n = edit_notes.value.strip() if edit_notes.value else ""
            if not m or not r:
                state.show_toast("Имена не могут быть пустыми", "warning")
                return
            if bridge.update_alias(aid, m, r, n):
                page.pop_dialog()
                _refresh_table()

        dlg = ft.AlertDialog(
            title=ft.Text("Редактировать синоним", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                controls=[edit_master, edit_rsch, edit_notes],
                tight=True,
                spacing=10,
            ),
            actions=[
                ft.TextButton("Отмена", on_click=lambda e: page.pop_dialog()),
                ft.Button(
                    content="Сохранить",
                    style=ft.ButtonStyle(
                        color=ft.Colors.WHITE,
                        bgcolor=AppTheme.PRIMARY,
                    ),
                    on_click=_save_edit,
                ),
            ],
        )
        page.show_dialog(dlg)

    def _render_rows() -> list[ft.DataRow]:
        count_text.value = f"Показано: {len(aliases_list)}"

        rows = []
        for idx, item in enumerate(aliases_list):
            alias_id = item.get("id")
            m_name = item.get("master_customer", "")
            r_name = item.get("rsch_customer", "")
            notes = item.get("notes", "") or "-"
            is_even = idx % 2 == 0
            row_bg = (
                (
                    AppTheme.DARK_SURFACE_VARIANT
                    if state.dark_mode
                    else AppTheme.LIGHT_SURFACE_VARIANT
                )
                if not is_even
                else ft.Colors.TRANSPARENT
            )

            def _delete_handler(aid: int | None = alias_id) -> None:
                if aid is not None and bridge.delete_alias(aid):
                    _refresh_table()

            item_copy = dict(item)

            rows.append(
                ft.DataRow(
                    color=row_bg,
                    cells=[
                        ft.DataCell(ft.Text(m_name, weight=ft.FontWeight.W_500, size=13)),
                        ft.DataCell(
                            ft.Icon(ft.Icons.COMPARE_ARROWS, size=14, color=AppTheme.PRIMARY)
                        ),
                        ft.DataCell(ft.Text(r_name, weight=ft.FontWeight.W_500, size=13)),
                        ft.DataCell(ft.Text(notes, size=12, color=AppTheme.TEXT_MUTED)),
                        ft.DataCell(
                            ft.Row(
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.EDIT,
                                        icon_size=16,
                                        tooltip="Редактировать",
                                        on_click=lambda e, it=item_copy: _open_edit_dialog(it),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE,
                                        icon_size=16,
                                        icon_color=AppTheme.ERROR,
                                        tooltip="Удалить синоним",
                                        on_click=lambda e, fn=_delete_handler: fn(),
                                    ),
                                ],
                                spacing=2,
                                tight=True,
                            )
                        ),
                    ],
                )
            )

        if not rows:
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text("Синонимы не найдены", color=AppTheme.TEXT_MUTED)),
                        ft.DataCell(ft.Text("-")),
                        ft.DataCell(ft.Text("-")),
                        ft.DataCell(ft.Text("-")),
                        ft.DataCell(ft.Text("-")),
                    ]
                )
            )

        return rows

    def _refresh_table() -> None:
        nonlocal aliases_list
        q = search_query[0]
        aliases_list = bridge.search_aliases(q) if q.strip() else bridge.get_all_aliases()
        _update_table_control()
        page.update()

    def _update_table_control() -> None:
        def _col(title: str) -> ft.DataColumn:
            return ft.DataColumn(
                label=cast(Any, ft.Text(title, weight=ft.FontWeight.BOLD, size=12))
            )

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
            column_spacing=16,
        )

    _update_table_control()

    list_card = card_container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[search_field, count_text],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                table_container,
            ],
            spacing=10,
        ),
        title="Справочник соответствий контрагентов",
        icon=cast(str, ft.Icons.FORMAT_LIST_BULLETED),
        subtitle="Список настроенных синонимов для автоматического распознавания при сверке",
    )

    stats_strip = ft.Row(
        controls=[
            stat_card(
                "Всего синонимов",
                str(len(aliases_list)),
                "Активных связок",
                cast(str, ft.Icons.LINK),
                AppTheme.PRIMARY,
                width=180,
            ),
            stat_card(
                "Режим автосверки",
                "Включен",
                "Fuzzy + Алиасы",
                cast(str, ft.Icons.CHECK_CIRCLE_OUTLINE),
                AppTheme.SUCCESS,
                width=180,
            ),
        ],
        spacing=10,
    )

    return ft.Column(
        controls=[
            stats_strip,
            add_card,
            list_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
