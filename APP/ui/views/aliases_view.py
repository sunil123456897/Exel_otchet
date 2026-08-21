"""Customer Aliases View (Synonyms Mapping) - Swiss Financial Terminal."""

from __future__ import annotations

from typing import Any, cast

import flet as ft
from ui.state import AppState
from ui.theme import AppTheme, card_container, stat_card
from ui.bridge import BackendBridge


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
        dense=True,
        width=250,
    )
    rsch_input = ft.TextField(
        label="Имя в РСЧ / Выписке",
        hint_text="Например: РОМАШКА ООО",
        dense=True,
        width=250,
    )
    notes_input = ft.TextField(
        label="Заметка / Примечание",
        hint_text="Опционально",
        dense=True,
        width=200,
    )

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
            color="#ffffff",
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
    count_text = ft.Text(f"Всего синонимов: {len(aliases_list)}", size=12, color=ft.Colors.GREY_500)

    search_field = ft.TextField(
        hint_text="Быстрый поиск по имени контрагента...",
        prefix_icon=ft.Icons.SEARCH,
        dense=True,
        on_change=lambda e: _on_search(e.control.value),
        width=280,
    )

    table_container = ft.Container()

    def _render_rows() -> list[ft.DataRow]:
        q = search_query[0].lower()
        filtered = [
            a
            for a in aliases_list
            if q in a.get("master_customer", "").lower()
            or q in a.get("rsch_customer", "").lower()
            or q in (a.get("notes", "") or "").lower()
        ]

        count_text.value = f"Показано: {len(filtered)} из {len(aliases_list)}"

        rows = []
        for idx, item in enumerate(filtered):
            alias_id = item.get("id")
            m_name = item.get("master_customer", "")
            r_name = item.get("rsch_customer", "")
            notes = item.get("notes", "") or "-"
            is_even = idx % 2 == 0
            row_bg = (
                ft.Colors.with_opacity(0.03, ft.Colors.ON_SURFACE)
                if not is_even
                else ft.Colors.TRANSPARENT
            )

            def _delete_handler(aid: int | None = alias_id) -> None:
                if aid is not None and bridge.delete_alias(aid):
                    _refresh_table()

            rows.append(
                ft.DataRow(
                    color=row_bg,
                    cells=[
                        ft.DataCell(ft.Text(m_name, weight=ft.FontWeight.W_500, size=13)),
                        ft.DataCell(
                            ft.Icon(ft.Icons.COMPARE_ARROWS, size=14, color=AppTheme.PRIMARY)
                        ),
                        ft.DataCell(ft.Text(r_name, weight=ft.FontWeight.W_500, size=13)),
                        ft.DataCell(ft.Text(notes, size=12, color=ft.Colors.GREY_500)),
                        ft.DataCell(
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE,
                                icon_size=16,
                                icon_color=AppTheme.ERROR,
                                tooltip="Удалить синоним",
                                on_click=lambda e, fn=_delete_handler: fn(),
                            )
                        ),
                    ],
                )
            )

        if not rows:
            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text("Синонимы не найдены", color=ft.Colors.GREY_500)),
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
        aliases_list = bridge.get_all_aliases()
        _update_table_control()
        page.update()

    def _on_search(val: str) -> None:
        search_query[0] = val
        _update_table_control()
        page.update()

    def _update_table_control() -> None:
        def _col(title: str) -> ft.DataColumn:
            # Runtime flet принимает Control в label (валидатор str_or_visible_control),
            # но стабы сужают до str | None — cast сохраняет жирный стиль заголовков.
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
                ft.Container(
                    content=ft.ListView(controls=[table_container], expand=True),
                    height=300,
                ),
            ],
            spacing=8,
        ),
        title="Таблица активных синонимов",
        icon=cast(str, ft.Icons.SYNC),
    )

    kpi_strip = ft.Row(
        controls=[
            stat_card(
                "Синонимов в базе",
                len(aliases_list),
                "Таблица customer_aliases",
                cast(str, ft.Icons.LINK),
                width=190,
            ),
            stat_card(
                "Скоринг сопоставления",
                "+50 баллов",
                "Мгновенное 100% сведение",
                cast(str, ft.Icons.STAR_BORDER),
                AppTheme.SUCCESS,
                width=190,
            ),
            stat_card(
                "Связь в обе стороны",
                "Да",
                "Мастер ↔ РСЧ",
                cast(str, ft.Icons.ALL_INCLUSIVE),
                AppTheme.INFO,
                width=190,
            ),
        ],
        spacing=10,
        wrap=True,
    )

    return ft.Column(
        controls=[
            kpi_strip,
            add_card,
            list_card,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
