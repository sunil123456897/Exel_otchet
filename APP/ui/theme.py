"""Modern Swiss Financial Terminal Design System for Master-Report UI.

Principles:
- Swiss Modernist aesthetics: extreme clarity, restrained typography, crisp hairline grid.
- Eye-friendly: zero harsh glare, AA-compliant slate surfaces and muted tones.
- High-utility financial components: tabular monospace figures, semantic pills, zebra tables.
"""

from __future__ import annotations

from typing import Any, Optional, cast
import flet as ft

MONO_FONT = "Consolas"
SANS_FONT = "Segoe UI"


def _as_icon(name: str | ft.IconData) -> ft.IconData:
    """Flet accepts icon values dynamically at runtime; stubs expect IconData."""
    return cast(ft.IconData, name)


class AppTheme:
    """Refined Swiss Financial Terminal design tokens and color palette."""

    # Primary Branding (Royal Blue / Indigo - crisp, authoritative, restrained)
    PRIMARY = "#3b82f6"
    PRIMARY_HOVER = "#2563eb"
    PRIMARY_CONTAINER = "#1e293b"
    PRIMARY_LIGHT = "#dbeafe"
    SECONDARY = "#0ea5e9"
    ACCENT = "#10b981"

    # Semantic Status Colors (Accounting grade - restrained, non-neon)
    SUCCESS = "#10b981"
    SUCCESS_BG = "#e7f6ee"
    SUCCESS_DARK_BG = "#0d3326"
    SUCCESS_DARK_FG = "#6ee7b7"

    WARNING = "#f59e0b"
    WARNING_BG = "#fef6dc"
    WARNING_DARK_BG = "#3b270b"
    WARNING_DARK_FG = "#fcd34d"

    ERROR = "#f43f5e"
    ERROR_BG = "#fdeaea"
    ERROR_DARK_BG = "#3f151b"
    ERROR_DARK_FG = "#fda4af"

    INFO = "#0284c7"
    INFO_BG = "#e6f2fc"

    # Light Theme (Archival Warm Stone & Carbon Ink — zero sterile blue/white glare)
    LIGHT_BG = "#f6f5f1"
    LIGHT_RAIL = "#eceae3"
    LIGHT_SURFACE = "#fcfbf9"
    LIGHT_SURFACE_VARIANT = "#f1efe9"
    LIGHT_TEXT = "#18181b"
    LIGHT_MUTED = "#57534e"
    LIGHT_BORDER = "#dfdcd3"
    LIGHT_DIVIDER = "#e5e2d9"
    LIGHT_HOVER = "#f1efe9"

    # Dark Theme (Machined Neutral Graphite — zero generic Tailwind blue-slate tint)
    DARK_BG = "#111214"
    DARK_RAIL = "#0c0d0f"
    DARK_SURFACE = "#181a1e"
    DARK_SURFACE_VARIANT = "#202329"
    DARK_TEXT = "#f3f4f6"
    DARK_MUTED = "#9ca3af"
    DARK_BORDER = "#272a31"
    DARK_DIVIDER = "#23262c"
    DARK_HOVER = "#23262d"

    # Universal aliases
    TEXT_MUTED = "#57534e"
    BORDER = "#dfdcd3"

    @classmethod
    def canvas(cls, dark_mode: bool) -> str:
        return cls.DARK_BG if dark_mode else cls.LIGHT_BG

    @classmethod
    def rail_bg(cls, dark_mode: bool) -> str:
        return cls.DARK_RAIL if dark_mode else cls.LIGHT_RAIL

    @classmethod
    def surface(cls, dark_mode: bool) -> str:
        return cls.DARK_SURFACE if dark_mode else cls.LIGHT_SURFACE

    @classmethod
    def surface_alt(cls, dark_mode: bool) -> str:
        return cls.DARK_SURFACE_VARIANT if dark_mode else cls.LIGHT_SURFACE_VARIANT

    @classmethod
    def border(cls, dark_mode: bool) -> str:
        return cls.DARK_BORDER if dark_mode else cls.LIGHT_BORDER

    @classmethod
    def divider(cls, dark_mode: bool) -> str:
        return cls.DARK_DIVIDER if dark_mode else cls.LIGHT_DIVIDER

    @classmethod
    def text(cls, dark_mode: bool) -> str:
        return cls.DARK_TEXT if dark_mode else cls.LIGHT_TEXT

    @classmethod
    def muted(cls, dark_mode: bool) -> str:
        return cls.DARK_MUTED if dark_mode else cls.LIGHT_MUTED

    @classmethod
    def input_border(cls, dark_mode: bool) -> str:
        return "#353944" if dark_mode else "#c9c4b8"

    @classmethod
    def field_style(cls, dark_mode: bool) -> dict[str, Any]:
        return {
            "color": cls.text(dark_mode),
            "border_color": cls.input_border(dark_mode),
            "focused_border_color": cls.PRIMARY,
            "border_radius": 6,
            "hint_style": ft.TextStyle(color=cls.muted(dark_mode), font_family=SANS_FONT),
            "label_style": ft.TextStyle(color=cls.muted(dark_mode), font_family=SANS_FONT),
        }

    @classmethod
    def dropdown_style(cls, dark_mode: bool) -> dict[str, Any]:
        return {
            "color": cls.text(dark_mode),
            "bgcolor": cls.surface(dark_mode),
            "border_color": cls.input_border(dark_mode),
            "focused_border_color": cls.PRIMARY,
            "border_radius": 6,
            "text_style": ft.TextStyle(color=cls.text(dark_mode), font_family=SANS_FONT, size=13),
            "label_style": ft.TextStyle(color=cls.muted(dark_mode), font_family=SANS_FONT),
            "hint_style": ft.TextStyle(color=cls.muted(dark_mode), font_family=SANS_FONT),
        }

    @classmethod
    def _build_theme(cls, dark_mode: bool) -> ft.Theme:
        text_col = cls.DARK_TEXT if dark_mode else cls.LIGHT_TEXT
        muted_col = cls.DARK_MUTED if dark_mode else cls.LIGHT_MUTED
        surface_col = cls.DARK_SURFACE if dark_mode else cls.LIGHT_SURFACE
        variant_col = cls.DARK_SURFACE_VARIANT if dark_mode else cls.LIGHT_SURFACE_VARIANT
        border_col = cls.DARK_BORDER if dark_mode else cls.LIGHT_BORDER
        divider_col = cls.DARK_DIVIDER if dark_mode else cls.LIGHT_DIVIDER

        scrollbar = ft.ScrollbarTheme(
            thumb_visibility=True,
            thickness=6,
            radius=6,
            interactive=True,
            thumb_color="#353944" if dark_mode else "#c9c4b8",
        )
        base_style = ft.TextStyle(color=text_col, font_family=SANS_FONT)
        text_theme = ft.TextTheme(
            body_large=base_style,
            body_medium=base_style,
            body_small=ft.TextStyle(color=muted_col, font_family=SANS_FONT),
            title_large=ft.TextStyle(color=text_col, font_family=SANS_FONT, weight=ft.FontWeight.BOLD),
            title_medium=ft.TextStyle(color=text_col, font_family=SANS_FONT, weight=ft.FontWeight.W_600),
            title_small=ft.TextStyle(color=text_col, font_family=SANS_FONT, weight=ft.FontWeight.W_600),
            label_large=ft.TextStyle(color=text_col, font_family=SANS_FONT, weight=ft.FontWeight.W_600),
            label_medium=base_style,
            label_small=ft.TextStyle(color=muted_col, font_family=SANS_FONT),
        )
        data_table_theme = ft.DataTableTheme(
            heading_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=12, weight=ft.FontWeight.BOLD),
            data_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=13),
            divider_thickness=1,
        )
        segmented_theme = ft.SegmentedButtonTheme(
            style=ft.ButtonStyle(
                color=text_col,
                shape=ft.RoundedRectangleBorder(radius=6),
            )
        )
        nav_rail_theme = ft.NavigationRailTheme(
            bgcolor=cls.rail_bg(dark_mode),
            indicator_color=ft.Colors.with_opacity(0.10, cls.PRIMARY),
            selected_label_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, weight=ft.FontWeight.W_600, size=13),
            unselected_label_text_style=ft.TextStyle(color=muted_col, font_family=SANS_FONT, size=13),
        )
        outlined_theme = ft.OutlinedButtonTheme(
            style=ft.ButtonStyle(
                color=text_col,
                side=ft.BorderSide(1, cls.input_border(dark_mode)),
                shape=ft.RoundedRectangleBorder(radius=6),
            )
        )
        text_btn_theme = ft.TextButtonTheme(
            style=ft.ButtonStyle(color=cls.PRIMARY)
        )
        dropdown_theme = ft.DropdownTheme(
            text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=13)
        )
        chip_theme = ft.ChipTheme(
            bgcolor=cls.rail_bg(dark_mode),
            selected_color=ft.Colors.with_opacity(0.18, cls.PRIMARY),
            label_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=11),
            border_side=ft.BorderSide(1, border_col),
        )
        dialog_theme = ft.DialogTheme(
            bgcolor=surface_col,
            title_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=15, weight=ft.FontWeight.BOLD),
            content_text_style=ft.TextStyle(color=text_col, font_family=SANS_FONT, size=13),
        )
        return ft.Theme(
            font_family=SANS_FONT,
            color_scheme=ft.ColorScheme(
                primary=cls.PRIMARY,
                primary_container=cls.PRIMARY_CONTAINER,
                secondary=cls.SECONDARY,
                surface=surface_col,
                surface_container=variant_col,
                error=cls.ERROR,
                on_primary="#ffffff",
                on_surface=text_col,
                on_surface_variant=muted_col,
                outline=border_col,
                outline_variant=divider_col,
            ),
            card_bgcolor=surface_col,
            scaffold_bgcolor=cls.canvas(dark_mode),
            divider_color=divider_col,
            hint_color=muted_col,
            text_theme=text_theme,
            data_table_theme=data_table_theme,
            segmented_button_theme=segmented_theme,
            navigation_rail_theme=nav_rail_theme,
            outlined_button_theme=outlined_theme,
            text_button_theme=text_btn_theme,
            dropdown_theme=dropdown_theme,
            chip_theme=chip_theme,
            dialog_theme=dialog_theme,
            scrollbar_theme=scrollbar,
            visual_density=ft.VisualDensity.COMPACT,
        )

    @classmethod
    def apply_to_page(cls, page: ft.Page, dark_mode: bool = False) -> None:
        """Apply the Swiss Financial Terminal theme (including explicit dark_theme) to Page."""
        page.theme_mode = ft.ThemeMode.DARK if dark_mode else ft.ThemeMode.LIGHT
        page.theme_animation_style = ft.AnimationStyle.no_animation()
        page.bgcolor = cls.canvas(dark_mode)
        dark_theme = cls._build_theme(True)
        light_theme = cls._build_theme(False)
        page.dark_theme = dark_theme
        page.theme = dark_theme if dark_mode else light_theme


def card_container(
    content: ft.Control,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    icon: str | ft.IconData | None = None,
    actions: Optional[list[ft.Control]] = None,
    expand: bool = False,
    padding: int = 18,
    dark_mode: bool = False,
) -> ft.Container:
    """Wrap content in a flat hairline surface without decorative icon-box clutter."""
    header_controls: list[ft.Control] = []
    if icon:
        header_controls.append(
            ft.Icon(_as_icon(icon), size=15, color=AppTheme.muted(dark_mode))
        )
    if title:
        header_controls.append(
            ft.Text(title, size=14, weight=ft.FontWeight.W_600, color=AppTheme.text(dark_mode))
        )

    header_row = None
    if header_controls or actions:
        header_row = ft.Row(
            controls=[
                ft.Row(
                    controls=header_controls,
                    spacing=8,
                    alignment=ft.MainAxisAlignment.START,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    controls=actions or [],
                    spacing=8,
                    alignment=ft.MainAxisAlignment.END,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

    card_items: list[ft.Control] = []
    if header_row:
        if subtitle:
            card_items.append(
                ft.Column(
                    controls=[
                        header_row,
                        ft.Text(subtitle, size=12, color=AppTheme.muted(dark_mode)),
                    ],
                    spacing=3,
                    tight=True,
                )
            )
        else:
            card_items.append(header_row)
        card_items.append(ft.Divider(height=1, color=AppTheme.divider(dark_mode)))

    card_items.append(content)

    return ft.Container(
        content=ft.Column(
            controls=card_items,
            spacing=12,
            expand=expand,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        padding=padding,
        border_radius=8,
        bgcolor=AppTheme.surface(dark_mode),
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
        expand=expand,
    )


_BADGE_VARIANTS: tuple[
    tuple[tuple[str, ...], str, str, str, str, ft.IconData], ...
] = (
    (
        ("success", "verified", "ok"),
        AppTheme.SUCCESS_BG,
        "#166534",
        AppTheme.SUCCESS_DARK_BG,
        AppTheme.SUCCESS_DARK_FG,
        ft.Icons.CHECK_CIRCLE_OUTLINE,
    ),
    (
        ("warning", "review"),
        AppTheme.WARNING_BG,
        "#854d0e",
        AppTheme.WARNING_DARK_BG,
        AppTheme.WARNING_DARK_FG,
        ft.Icons.HELP_OUTLINE,
    ),
    (
        ("error", "mismatch", "failed"),
        AppTheme.ERROR_BG,
        "#991b1b",
        AppTheme.ERROR_DARK_BG,
        AppTheme.ERROR_DARK_FG,
        ft.Icons.ERROR_OUTLINE,
    ),
    (
        ("info",),
        AppTheme.INFO_BG,
        "#0369a1",
        "#1e3a8a",
        "#bfdbfe",
        ft.Icons.INFO_OUTLINE,
    ),
)


def _resolve_badge_style(
    status_type: str, dark_mode: bool
) -> tuple[str, str, ft.IconData | None]:
    for keys, l_bg, l_fg, d_bg, d_fg, icon in _BADGE_VARIANTS:
        if status_type in keys:
            return (d_bg if dark_mode else l_bg, d_fg if dark_mode else l_fg, icon)
    return (
        ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE),
        ft.Colors.ON_SURFACE,
        None,
    )


def status_badge(
    text: str,
    status_type: str = "success",
    icon: str | ft.IconData | None = None,
    dark_mode: bool = False,
) -> ft.Container:
    """Render a compact accounting status pill badge."""
    bg, fg, default_icon = _resolve_badge_style(status_type, dark_mode)
    chosen_icon = icon if icon is not None else default_icon

    row_controls: list[ft.Control] = []
    if chosen_icon:
        row_controls.append(ft.Icon(_as_icon(chosen_icon), size=12, color=fg))
    row_controls.append(ft.Text(text, size=11, weight=ft.FontWeight.W_600, color=fg))

    return ft.Container(
        content=ft.Row(controls=row_controls, spacing=4, tight=True),
        padding=ft.Padding.symmetric(horizontal=8, vertical=3),
        border_radius=6,
        bgcolor=bg,
    )


def stat_card(
    title: str,
    value: str | int,
    subtitle: Optional[str] = None,
    icon: str | ft.IconData | None = None,
    color: Optional[str] = None,
    width: Optional[int] = None,
    dark_mode: bool = False,
) -> ft.Container:
    """Render a restrained KPI metric tile with tabular numerals."""
    accent_color = color or AppTheme.PRIMARY
    val_str = str(value)
    val_size = 20
    if len(val_str) > 12:
        val_size = 13
    elif len(val_str) > 8:
        val_size = 15

    return ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(
                            title, size=12, weight=ft.FontWeight.W_500, color=AppTheme.muted(dark_mode)
                        ),
                        ft.Icon(_as_icon(icon), size=16, color=accent_color)
                        if icon
                        else ft.Container(),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Text(
                    val_str,
                    size=val_size,
                    weight=ft.FontWeight.BOLD,
                    font_family=MONO_FONT,
                    color=AppTheme.text(dark_mode),
                    no_wrap=True,
                ),
                ft.Text(subtitle or "", size=11, color=AppTheme.muted(dark_mode), no_wrap=True)
                if subtitle
                else ft.Container(height=0),
            ],
            spacing=4,
        ),
        padding=ft.Padding.all(14),
        border_radius=8,
        bgcolor=AppTheme.surface(dark_mode),
        border=ft.Border.all(1, AppTheme.border(dark_mode)),
        width=width,
    )


def hotkey_badge(key_text: str, on_primary: bool = False) -> ft.Container:
    """Render a clean keyboard shortcut hint chip (with high-contrast white variant for CTAs)."""
    if on_primary:
        return ft.Container(
            content=ft.Text(key_text, size=10, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
            border_radius=4,
            bgcolor=ft.Colors.with_opacity(0.20, ft.Colors.WHITE),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.35, ft.Colors.WHITE)),
        )
    return ft.Container(
        content=ft.Text(key_text, size=10, weight=ft.FontWeight.BOLD, color=AppTheme.PRIMARY),
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=4,
        bgcolor=ft.Colors.with_opacity(0.10, AppTheme.PRIMARY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.22, AppTheme.PRIMARY)),
    )
