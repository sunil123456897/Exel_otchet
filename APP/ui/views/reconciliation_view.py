"""Reconciliation View (Discrepancy Analysis) - Swiss Financial Terminal."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any, Callable, cast
import flet as ft

from ui.bridge import BackendBridge
from ui.components.picker_helpers import get_or_create_file_pickers
from ui.components.primitives import page_header, primary_button, secondary_button
from ui.state import AppState
from ui.theme import MONO_FONT, AppTheme, card_container, status_badge
from ui.views.reconciliation_components import (
    build_reconciliation_kpi_strip,
    build_reconciliation_ref_card,
    build_results_section,
)


async def _pick_file_async(
    picker: Any,
    dialog_title: str,
    path_val: list[Path],
    text_control: ft.Text,
    state: AppState,
    page: ft.Page,
    success_msg: str,
    error_prefix: str,
    on_selected: Callable[[Path], None] | None = None,
) -> None:
    try:
        files = await picker.pick_files(
            dialog_title=dialog_title,
            allow_multiple=False,
            allowed_extensions=["xlsx", "xlsb"],
        )
        if files and len(files) > 0 and files[0].path:
            path_val[0] = Path(files[0].path)
            if on_selected is not None:
                on_selected(path_val[0])
            text_control.value = str(path_val[0])
            page.update()
            state.show_toast(success_msg, "info")
    except Exception as ex:
        state.show_toast(f"{error_prefix}: {ex}", "error")


def _execute_reconciliation(
    master_path: Path,
    rsch_path: Path,
    target_date: _dt.date,
    bridge: BackendBridge,
) -> None:
    out_dir = bridge.app_root / "output"
    master_dict = {"Общий": master_path}
    boris_out = out_dir / "boris_report.xlsx"
    ivan_out = out_dir / "ivan_report.xlsx"
    if boris_out.exists():
        master_dict["Борис"] = boris_out
    if ivan_out.exists():
        master_dict["Иван"] = ivan_out

    out_path = out_dir / f"Сверка_{target_date.strftime('%d.%m.%Y')}.xlsx"
    bridge.run_reconciliation(master_dict, rsch_path, out_path)


def _build_file_picker_row(
    title: str,
    icon: Any,
    icon_color: Any,
    text_control: ft.Control,
    badge_host: ft.Container,
    path_val: list[Path],
    bridge: BackendBridge,
    on_pick: Callable[[], object],
    dark_mode: bool,
) -> ft.Control:
    exists = path_val[0].exists() if hasattr(path_val[0], "exists") else False
    badge_host.content = status_badge(
        "Найден" if exists else "Файл не найден",
        "success" if exists else "warning",
        dark_mode=dark_mode,
    )
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Container(
                    content=ft.Icon(icon, color=icon_color, size=16),
                    padding=ft.Padding.all(6),
                    border_radius=6,
                    bgcolor=ft.Colors.with_opacity(0.10, icon_color),
                ),
                ft.Column(
                    controls=[
                        ft.Row(
                            controls=[
                                ft.Text(title, size=13, weight=ft.FontWeight.W_600, color=AppTheme.text(dark_mode)),
                                badge_host,
                            ],
                            spacing=8,
                        ),
                        text_control,
                    ],
                    expand=True,
                    spacing=2,
                ),
                ft.Row(
                    controls=[
                        ft.IconButton(
                            icon=ft.Icons.FOLDER_OPEN,
                            icon_size=16,
                            tooltip="Показать в проводнике",
                            on_click=lambda _e: bridge.open_folder(path_val[0]),
                        ),
                        secondary_button("Выбрать", lambda _e: on_pick(), icon=ft.Icons.FILE_OPEN),
                    ],
                    spacing=6,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border_radius=6,
        bgcolor=AppTheme.surface_alt(dark_mode) if dark_mode else AppTheme.LIGHT_SURFACE_VARIANT,
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
    )


def _build_suggestion_banner(
    sugg_master: Path | None,
    sugg_rsch: Path | None,
    on_use_latest: Callable[[], None],
) -> ft.Control:
    if not (sugg_master or sugg_rsch):
        return ft.Container()
    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.NEW_RELEASES_OUTLINED, size=15, color=AppTheme.PRIMARY),
                        ft.Text(
                            "Обнаружены свежие отчеты в папке output/",
                            size=12,
                            color=AppTheme.PRIMARY,
                            weight=ft.FontWeight.W_500,
                        ),
                    ],
                    spacing=6,
                ),
                ft.TextButton(
                    "Подставить последние отчеты",
                    icon=ft.Icons.RESTORE,
                    on_click=lambda _e: on_use_latest(),
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.Padding.symmetric(horizontal=12, vertical=4),
        border_radius=6,
        bgcolor=ft.Colors.with_opacity(0.08, AppTheme.PRIMARY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.16, AppTheme.PRIMARY)),
    )


def _build_date_action_row(
    state: AppState,
    page: ft.Page,
    date_picker: ft.DatePicker,
    on_run: Callable[[], None],
) -> ft.Control:
    return ft.Row(
        controls=[
            ft.Row(
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_LEFT,
                        tooltip="Предыдущий день (Alt+←)",
                        icon_size=18,
                        on_click=lambda _e: state.step_target_date(-1),
                    ),
                    ft.OutlinedButton(
                        content=f"Дата сверки: {state.target_date.strftime('%d.%m.%Y')}",
                        icon=ft.Icons.CALENDAR_MONTH,
                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=6)),
                        on_click=lambda _e: page.show_dialog(date_picker),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_RIGHT,
                        tooltip="Следующий день (Alt+→)",
                        icon_size=18,
                        on_click=lambda _e: state.step_target_date(1),
                    ),
                    ft.TextButton("Сегодня", on_click=lambda _e: state.set_today()),
                    ft.TextButton("Вчера", on_click=lambda _e: state.set_yesterday()),
                    secondary_button("Синонимы", lambda _e: _open_aliases(state), icon=ft.Icons.SYNC_ALT),
                ],
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                wrap=True,
            ),
            primary_button(
                "Запустить сверку" if not state.is_busy else "Сверка...",
                on_click=lambda _e: on_run(),
                icon=ft.Icons.DIFFERENCE if not state.is_busy else ft.Icons.HOURGLASS_EMPTY,
                hotkey="Ctrl+Enter",
                disabled=state.is_busy,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        wrap=True,
    )


def _build_file_picker_card(
    master_path_val: list[Path],
    rsch_path_val: list[Path],
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
    sugg_master: Path | None,
    sugg_rsch: Path | None,
    kpi_host: ft.Container | None = None,
) -> ft.Control:
    master_picker, rsch_picker = get_or_create_file_pickers(page, count=2)
    master_text = ft.Text(
        str(master_path_val[0]),
        size=12,
        font_family=MONO_FONT,
        color=AppTheme.text(state.dark_mode),
        overflow=ft.TextOverflow.ELLIPSIS,
        max_lines=1,
    )
    rsch_text = ft.Text(
        str(rsch_path_val[0]),
        size=12,
        font_family=MONO_FONT,
        color=AppTheme.text(state.dark_mode),
        overflow=ft.TextOverflow.ELLIPSIS,
        max_lines=1,
    )
    master_badge_host = ft.Container()
    rsch_badge_host = ft.Container()

    def _sync_badges_and_kpis() -> None:
        for p_val, host in ((master_path_val, master_badge_host), (rsch_path_val, rsch_badge_host)):
            exists = p_val[0].exists() if hasattr(p_val[0], "exists") else False
            host.content = status_badge(
                "Найден" if exists else "Файл не найден",
                "success" if exists else "warning",
                dark_mode=state.dark_mode,
            )
        if kpi_host is not None:
            kpi_host.content = build_reconciliation_kpi_strip(
                master_path_val[0],
                rsch_path_val[0],
                state.target_date.strftime("%d.%m.%Y"),
                dark_mode=state.dark_mode,
            )

    def _set_master_path(p: Path) -> None:
        state.reconciliation_master_path = p
        _sync_badges_and_kpis()

    def _set_rsch_path(p: Path) -> None:
        state.reconciliation_rsch_path = p
        _sync_badges_and_kpis()

    def _use_latest_files() -> None:
        m, r = bridge.get_suggested_reconciliation_files()
        if m:
            master_path_val[0] = m
            state.reconciliation_master_path = m
            master_text.value = str(m)
        if r:
            rsch_path_val[0] = r
            state.reconciliation_rsch_path = r
            rsch_text.value = str(r)
        _sync_badges_and_kpis()
        page.update()
        state.show_toast("Подставлены последние файлы отчетов из папки output/", "success")

    def _set_date(e: ft.Event[ft.DatePicker]) -> None:
        val = getattr(e.control, "value", None)
        if isinstance(val, (_dt.date, _dt.datetime)):
            state.target_date = val if isinstance(val, _dt.date) else val.date()
            state.notify()

    date_picker = ft.DatePicker(value=state.target_date, on_change=_set_date)
    suggestions_row = _build_suggestion_banner(sugg_master, sugg_rsch, _use_latest_files)

    master_row = _build_file_picker_row(
        title="Мастер-отчет (Сводный / кураторы)",
        icon=ft.Icons.TABLE_CHART,
        icon_color=AppTheme.PRIMARY,
        text_control=master_text,
        badge_host=master_badge_host,
        path_val=master_path_val,
        bridge=bridge,
        on_pick=lambda: page.run_task(
            _pick_file_async,
            master_picker,
            "Выберите файл Master-Report (Сводный отчет)",
            master_path_val,
            master_text,
            state,
            page,
            "Мастер-отчет выбран",
            "Ошибка выбора мастер-отчета",
            _set_master_path,
        )
        if hasattr(page, "run_task")
        else None,
        dark_mode=state.dark_mode,
    )

    rsch_row = _build_file_picker_row(
        title="Отчет РСЧ (Банковские выписки)",
        icon=ft.Icons.ACCOUNT_BALANCE,
        icon_color=AppTheme.SECONDARY,
        text_control=rsch_text,
        badge_host=rsch_badge_host,
        path_val=rsch_path_val,
        bridge=bridge,
        on_pick=lambda: page.run_task(
            _pick_file_async,
            rsch_picker,
            "Выберите файл отчета РСЧ",
            rsch_path_val,
            rsch_text,
            state,
            page,
            "Файл РСЧ выбран",
            "Ошибка выбора файла РСЧ",
            _set_rsch_path,
        )
        if hasattr(page, "run_task")
        else None,
        dark_mode=state.dark_mode,
    )

    date_action_row = _build_date_action_row(
        state,
        page,
        date_picker,
        lambda: _execute_reconciliation(
            master_path_val[0], rsch_path_val[0], state.target_date, bridge
        ),
    )

    return card_container(
        content=ft.Column(
            controls=[suggestions_row, master_row, rsch_row, date_action_row],
            spacing=10,
        ),
        title="Параметры сопоставления отчетов",
        icon=cast(str, ft.Icons.DIFFERENCE),
        subtitle="Сравнение сумм, исполнителей и заказчиков между мастер-отчетом и выписками РСЧ",
        dark_mode=state.dark_mode,
    )


def _open_aliases(state: AppState) -> None:
    state.active_nav_index = 5
    state.notify()


def _create_alias_for_item(state: AppState, cust_name: str) -> None:
    state.pending_alias_rsch = cust_name
    state.active_nav_index = 5
    state.notify()


def build_reconciliation_view(
    state: AppState,
    bridge: BackendBridge,
    page: ft.Page,
) -> ft.Control:
    """Build the modern reconciliation and discrepancy analysis view."""
    paths_cfg = bridge.get_paths_config()
    sugg_master, sugg_rsch = bridge.get_suggested_reconciliation_files()

    initial_master = (
        state.reconciliation_master_path
        or sugg_master
        or Path(paths_cfg.get("master_file", "Master_Report.xlsx"))
    )
    initial_rsch = (
        state.reconciliation_rsch_path
        or sugg_rsch
        or (bridge.app_root / "output" / "РСЧ.xlsx")
    )
    state.reconciliation_master_path = initial_master
    state.reconciliation_rsch_path = initial_rsch

    master_path_val = [initial_master]
    rsch_path_val = [initial_rsch]

    kpi_host = ft.Container(
        content=build_reconciliation_kpi_strip(
            master_path_val[0],
            rsch_path_val[0],
            state.target_date.strftime("%d.%m.%Y"),
            dark_mode=state.dark_mode,
        )
    )
    setup_card = _build_file_picker_card(
        master_path_val,
        rsch_path_val,
        state,
        bridge,
        page,
        sugg_master,
        sugg_rsch,
        kpi_host=kpi_host,
    )
    ref_card = build_reconciliation_ref_card(state.dark_mode)
    results_controls = build_results_section(
        state.reconciliation_results or [],
        state.dark_mode,
        lambda cust: _create_alias_for_item(state, cust),
        state=state,
        page=page,
    )

    return ft.Column(
        controls=[
            page_header(
                "Сверка отчетов",
                "Сопоставление мастер-отчета кураторов и банковских выписок РСЧ",
                dark_mode=state.dark_mode,
            ),
            kpi_host,
            setup_card,
            ref_card,
            *results_controls,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
