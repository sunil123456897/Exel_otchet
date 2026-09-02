"""Swiss Financial Terminal styling palette and openpyxl formatting rules.

Completely encapsulates openpyxl styling primitives (PatternFill, Font, Border, Side, Alignment)
behind declarative style application functions.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from core.infra.excel.spec import CellStyleKind

# ---------------------------------------------------------------------------
# Colors (Swiss Financial Terminal Palette)
# ---------------------------------------------------------------------------
COLOR_SLATE_HEADER = "FF1E293B"  # Deep Slate (header bg)
COLOR_WHITE = "FFFFFFFF"  # Pure White
COLOR_SLATE_50 = "FFF8FAFC"  # Soft Slate 50 (odd zebra rows)
COLOR_SLATE_200 = "FFE2E8F0"  # Slate 200 (hairline borders, total fill)
COLOR_SLATE_300 = "FFCBD5E1"  # Slate 300 (total top border)
COLOR_SLATE_700 = "FF334155"  # Slate 700 (total bottom double border)
COLOR_SLATE_900 = "FF0F172A"  # Slate 900 (primary readable text)

# Semantic Status Pill Colors (Pastel fills + high contrast text)
COLOR_EMERALD_BG = "FFDCFCE7"  # Green 100
COLOR_EMERALD_TEXT = "FF065F46"  # Dark Green 900
COLOR_AMBER_BG = "FFFEF3C7"  # Amber 100
COLOR_AMBER_TEXT = "FF92400E"  # Dark Amber 900
COLOR_ROSE_BG = "FFFEE2E2"  # Red 100
COLOR_ROSE_TEXT = "FF991B1B"  # Dark Red 900
COLOR_HYPERLINK = "FF0563C1"  # Excel link blue

# ---------------------------------------------------------------------------
# Pre-instantiated Fonts
# ---------------------------------------------------------------------------
FONT_HEADER = Font(name="Calibri", size=11, bold=True, color=COLOR_WHITE)
FONT_REGULAR = Font(name="Calibri", size=10, color=COLOR_SLATE_900)
FONT_BOLD = Font(name="Calibri", size=10, bold=True, color=COLOR_SLATE_900)
FONT_TOTAL = Font(name="Calibri", size=11, bold=True, color=COLOR_SLATE_900)
FONT_STATUS_MATCHED = Font(name="Calibri", size=10, bold=True, color=COLOR_EMERALD_TEXT)
FONT_STATUS_DISCREPANCY = Font(name="Calibri", size=10, bold=True, color=COLOR_AMBER_TEXT)
FONT_STATUS_UNMATCHED = Font(name="Calibri", size=10, bold=True, color=COLOR_ROSE_TEXT)
FONT_HYPERLINK = Font(name="Calibri", size=10, color=COLOR_HYPERLINK, underline="single")

# ---------------------------------------------------------------------------
# Pre-instantiated Fills
# ---------------------------------------------------------------------------
FILL_HEADER = PatternFill(
    start_color=COLOR_SLATE_HEADER,
    end_color=COLOR_SLATE_HEADER,
    fill_type="solid",
)
FILL_ZEBRA_EVEN = PatternFill(
    start_color=COLOR_WHITE,
    end_color=COLOR_WHITE,
    fill_type="solid",
)
FILL_ZEBRA_ODD = PatternFill(
    start_color=COLOR_SLATE_50,
    end_color=COLOR_SLATE_50,
    fill_type="solid",
)
FILL_TOTAL = PatternFill(
    start_color=COLOR_SLATE_200,
    end_color=COLOR_SLATE_200,
    fill_type="solid",
)
FILL_STATUS_MATCHED = PatternFill(
    start_color=COLOR_EMERALD_BG,
    end_color=COLOR_EMERALD_BG,
    fill_type="solid",
)
FILL_STATUS_DISCREPANCY = PatternFill(
    start_color=COLOR_AMBER_BG,
    end_color=COLOR_AMBER_BG,
    fill_type="solid",
)
FILL_STATUS_UNMATCHED = PatternFill(
    start_color=COLOR_ROSE_BG,
    end_color=COLOR_ROSE_BG,
    fill_type="solid",
)

# ---------------------------------------------------------------------------
# Pre-instantiated Borders
# ---------------------------------------------------------------------------
_SIDE_HAIRLINE = Side(style="thin", color=COLOR_SLATE_200)
BORDER_HAIRLINE = Border(
    left=_SIDE_HAIRLINE,
    right=_SIDE_HAIRLINE,
    top=_SIDE_HAIRLINE,
    bottom=_SIDE_HAIRLINE,
)

_SIDE_TOTAL_TOP = Side(style="thin", color=COLOR_SLATE_300)
_SIDE_TOTAL_BOTTOM = Side(style="double", color=COLOR_SLATE_700)
BORDER_TOTAL = Border(
    left=_SIDE_HAIRLINE,
    right=_SIDE_HAIRLINE,
    top=_SIDE_TOTAL_TOP,
    bottom=_SIDE_TOTAL_BOTTOM,
)

# ---------------------------------------------------------------------------
# Pre-instantiated Alignments
# ---------------------------------------------------------------------------
ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")
ALIGN_CENTER = Alignment(horizontal="center", vertical="center")


def apply_header_cell_style(cell: Cell | MergedCell) -> None:
    """Style an individual header cell with Slate background and bold white text."""
    cell.fill = FILL_HEADER
    cell.font = FONT_HEADER
    cell.alignment = ALIGN_HEADER
    cell.border = BORDER_HAIRLINE


def apply_cell_style(
    cell: Cell | MergedCell,
    style_kind: CellStyleKind,
    *,
    is_odd_row: bool = False,
    custom_format: Optional[str] = None,
    hyperlink: Optional[str] = None,
) -> None:
    """Apply Swiss Financial typography, borders, fills, and alignments to a cell."""
    base_fill = FILL_ZEBRA_ODD if is_odd_row else FILL_ZEBRA_EVEN

    if style_kind == CellStyleKind.HEADER:
        apply_header_cell_style(cell)
        return

    if style_kind == CellStyleKind.STATUS_MATCHED:
        cell.fill = FILL_STATUS_MATCHED
        cell.font = FONT_STATUS_MATCHED
        cell.alignment = ALIGN_CENTER
        cell.border = BORDER_HAIRLINE
    elif style_kind == CellStyleKind.STATUS_DISCREPANCY:
        cell.fill = FILL_STATUS_DISCREPANCY
        cell.font = FONT_STATUS_DISCREPANCY
        cell.alignment = ALIGN_CENTER
        cell.border = BORDER_HAIRLINE
    elif style_kind == CellStyleKind.STATUS_UNMATCHED:
        cell.fill = FILL_STATUS_UNMATCHED
        cell.font = FONT_STATUS_UNMATCHED
        cell.alignment = ALIGN_CENTER
        cell.border = BORDER_HAIRLINE
    elif style_kind == CellStyleKind.BOLD_TOTAL:
        cell.fill = FILL_TOTAL
        cell.font = FONT_TOTAL
        cell.border = BORDER_TOTAL
        cell.alignment = (
            ALIGN_RIGHT if isinstance(cell.value, (int, float, Decimal)) else ALIGN_LEFT
        )
        if custom_format:
            cell.number_format = custom_format
        elif isinstance(cell.value, (int, float, Decimal)):
            cell.number_format = "#,##0.00"
    elif style_kind == CellStyleKind.CURRENCY:
        cell.fill = base_fill
        cell.font = FONT_REGULAR
        cell.alignment = ALIGN_RIGHT
        cell.border = BORDER_HAIRLINE
        cell.number_format = custom_format or "#,##0.00"
    elif style_kind == CellStyleKind.NUMBER:
        cell.fill = base_fill
        cell.font = FONT_REGULAR
        cell.alignment = ALIGN_RIGHT
        cell.border = BORDER_HAIRLINE
        cell.number_format = custom_format or (
            "#,##0" if isinstance(cell.value, int) else "#,##0.00"
        )
    elif style_kind == CellStyleKind.PERCENT:
        cell.fill = base_fill
        cell.font = FONT_REGULAR
        cell.alignment = ALIGN_RIGHT
        cell.border = BORDER_HAIRLINE
        cell.number_format = custom_format or "0.00%"
    else:  # CellStyleKind.DEFAULT
        cell.fill = base_fill
        cell.font = FONT_REGULAR
        cell.border = BORDER_HAIRLINE
        if isinstance(cell.value, (int, float, Decimal)):
            cell.alignment = ALIGN_RIGHT
        elif isinstance(cell.value, (bool, date, datetime)):
            cell.alignment = ALIGN_CENTER
        else:
            cell.alignment = ALIGN_LEFT
        if custom_format:
            cell.number_format = custom_format

    if hyperlink:
        cell.hyperlink = hyperlink
        cell.font = FONT_HYPERLINK


def apply_total_row_cell_style(
    cell: Cell | MergedCell,
    *,
    is_formula: bool = False,
    custom_format: Optional[str] = None,
) -> None:
    """Style a cell inside the bottom summary / total row."""
    cell.fill = FILL_TOTAL
    cell.font = FONT_TOTAL
    cell.border = BORDER_TOTAL
    if is_formula or isinstance(cell.value, (int, float, Decimal)):
        cell.alignment = ALIGN_RIGHT
        cell.number_format = custom_format or "#,##0.00"
    else:
        cell.alignment = ALIGN_LEFT
