"""Modern Swiss Financial Terminal Design System for Master-Report UI.

Principles:
- Swiss Modernist aesthetics: extreme clarity, restrained typography, crisp grid.
- Eye-friendly: zero harsh glare, low-fatigue slate backgrounds.
- High-utility financial components: tabular numbers, semantic status badges, zebra tables.
"""

from __future__ import annotations

from typing import Optional, cast
import flet as ft


def _as_icon(name: str | ft.IconData) -> ft.IconData:
    """Flet принимает строковые имена иконок в рантайме; стабы требуют IconData."""
    return cast(ft.IconData, name)


class AppTheme:
    """Refined Swiss Financial Terminal design tokens and color palette."""

    # Primary Branding (Royal Blue / Indigo - crisp, authoritative, non-distracting)
    PRIMARY = "#3b82f6"  # Blue 500
    PRIMARY_HOVER = "#2563eb"  # Blue 600
    PRIMARY_CONTAINER = "#1e293b"  # Deep Slate Container
    PRIMARY_LIGHT = "#dbeafe"  # Blue 100
    SECONDARY = "#0ea5e9"  # Sky 500
    ACCENT = "#10b981"  # Emerald 500

    # Semantic Status Colors (Accounting grade - soft, high-contrast, not neon)
    SUCCESS = "#10b981"  # Emerald 500
    SUCCESS_BG = "#dcfce7"  # Green 100
    SUCCESS_DARK_BG = "#064e3b"  # Dark Green 900
    SUCCESS_DARK_FG = "#a7f3d0"  # Light Green 200

    WARNING = "#f59e0b"  # Amber 500
    WARNING_BG = "#fef9c3"  # Amber 100
    WARNING_DARK_BG = "#78350f"  # Dark Amber 900
    WARNING_DARK_FG = "#fde68a"  # Light Amber 200

    ERROR = "#f43f5e"  # Rose 500
    ERROR_BG = "#fee2e2"  # Red 100
    ERROR_DARK_BG = "#7f1d1d"  # Dark Red 900
    ERROR_DARK_FG = "#fecaca"  # Light Red 200

    INFO = "#0284c7"  # Sky 600
    INFO_BG = "#e0f2fe"  # Sky 100

    # Light Theme (Swiss Terminal Light: Clean Slate / Soft Ice Gray)
    LIGHT_BG = "#f8fafc"  # Slate 50 — zero eye strain, not blinding white
    LIGHT_SURFACE = "#ffffff"  # Crisp pure white cards
    LIGHT_SURFACE_VARIANT = "#f1f5f9"  # Slate 100 for zebra rows & inputs
    LIGHT_TEXT = "#0f172a"  # Slate 900 — maximum contrast & readability
    LIGHT_MUTED = "#64748b"  # Slate 500 — secondary annotations
    LIGHT_BORDER = "#e2e8f0"  # Slate 200 — subtle, hairline boundaries
    LIGHT_HOVER = "#f8fafc"

    # Dark Theme (Deep Charcoal Focus: Slate 950 — zero harsh blue glow)
    DARK_BG = "#0b0f19"  # Dark Slate 950
    DARK_SURFACE = "#111827"  # Gray 900 cards
    DARK_SURFACE_VARIANT = "#1e293b"  # Slate 800 inputs & zebra
    DARK_TEXT = "#f8fafc"  # Slate 50 crisp typography
    DARK_MUTED = "#94a3b8"  # Slate 400 secondary text
    DARK_BORDER = "#1f2937"  # Gray 800 hairline borders
    DARK_HOVER = "#1f293d"

    # Universal aliases
    TEXT_MUTED = "#64748b"  # Slate 500
    BORDER = "#e2e8f0"  # Slate 200

    @classmethod
    def apply_to_page(cls, page: ft.Page, dark_mode: bool = False) -> None:
        """Apply the Swiss Financial Terminal theme to the Flet Page."""
        page.theme_mode = ft.ThemeMode.DARK if dark_mode else ft.ThemeMode.LIGHT
        page.fonts = {
            "Inter": "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap",
            "JetBrains Mono": "https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&display=swap",
        }

        if dark_mode:
            page.bgcolor = cls.DARK_BG
            page.theme = ft.Theme(
                font_family="Segoe UI, Inter, sans-serif",
                color_scheme=ft.ColorScheme(
                    primary=cls.PRIMARY,
                    primary_container=cls.PRIMARY_CONTAINER,
                    secondary=cls.SECONDARY,
                    surface=cls.DARK_SURFACE,
                    surface_container=cls.DARK_SURFACE_VARIANT,
                    error=cls.ERROR,
                    on_primary="#ffffff",
                    on_surface=cls.DARK_TEXT,
                    outline=cls.DARK_BORDER,
                ),
                visual_density=ft.VisualDensity.COMPACT,
            )
        else:
            page.bgcolor = cls.LIGHT_BG
            page.theme = ft.Theme(
                font_family="Segoe UI, Inter, sans-serif",
                color_scheme=ft.ColorScheme(
                    primary=cls.PRIMARY,
                    primary_container=cls.PRIMARY_CONTAINER,
                    secondary=cls.SECONDARY,
                    surface=cls.LIGHT_SURFACE,
                    surface_container=cls.LIGHT_SURFACE_VARIANT,
                    error=cls.ERROR,
                    on_primary="#ffffff",
                    on_surface=cls.LIGHT_TEXT,
                    outline=cls.LIGHT_BORDER,
                ),
                visual_density=ft.VisualDensity.COMPACT,
            )


# ── Financial UI Helper Components ──────────────────────────────────────────


def card_container(
    content: ft.Control,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    icon: str | ft.IconData | None = None,
    actions: Optional[list[ft.Control]] = None,
    expand: bool = False,
    padding: int = 16,
) -> ft.Container:
    """Wrap content in a polished card with hairline border and header."""
    header_controls: list[ft.Control] = []
    if icon:
        header_controls.append(
            ft.Container(
                content=ft.Icon(_as_icon(icon), size=16, color=AppTheme.PRIMARY),
                padding=ft.Padding.all(6),
                border_radius=6,
                bgcolor=ft.Colors.with_opacity(0.1, AppTheme.PRIMARY),
            )
        )
    if title:
        header_controls.append(ft.Text(title, size=14, weight=ft.FontWeight.W_600))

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
        card_items.append(header_row)
        if subtitle:
            card_items.append(
                ft.Container(
                    content=ft.Text(subtitle, size=12, color=ft.Colors.GREY_500),
                    padding=ft.Padding.only(left=2, top=-4),
                )
            )
        card_items.append(
            ft.Divider(height=1, color=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE))
        )

    card_items.append(content)

    return ft.Container(
        content=ft.Column(controls=card_items, spacing=10, expand=expand),
        padding=padding,
        border_radius=10,
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.12, ft.Colors.OUTLINE)),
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
) -> ft.Container:
    """Render a KPI metric tile."""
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
                            title, size=12, weight=ft.FontWeight.W_500, color=ft.Colors.GREY_500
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
                    font_family="JetBrains Mono, Segoe UI, sans-serif",
                    no_wrap=True,
                ),
                ft.Text(subtitle or "", size=11, color=ft.Colors.GREY_500, no_wrap=True)
                if subtitle
                else ft.Container(height=0),
            ],
            spacing=4,
        ),
        padding=ft.Padding.all(14),
        border_radius=8,
        bgcolor=ft.Colors.SURFACE,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.12, ft.Colors.OUTLINE)),
        width=width,
    )


def hotkey_badge(key_text: str) -> ft.Container:
    """Render a clean keyboard shortcut hint chip."""
    return ft.Container(
        content=ft.Text(key_text, size=10, weight=ft.FontWeight.BOLD, color=AppTheme.PRIMARY),
        padding=ft.Padding.symmetric(horizontal=6, vertical=2),
        border_radius=4,
        bgcolor=ft.Colors.with_opacity(0.08, AppTheme.PRIMARY),
        border=ft.Border.all(1, ft.Colors.with_opacity(0.15, AppTheme.PRIMARY)),
    )
