"""Universal Table Ingestion, Auto-Detection and Reconciliation Engine.

Enables matching ANY two tabular datasets (Excel / CSV) regardless of column naming.
Supports E-Commerce (Wildberries/Ozon vs 1C), Bank vs Accounting, Inventory vs Ledger.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.domain.utils_helpers import to_decimal
from core.infra.customer_alias_repo import CustomerAliasRepository


def clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


# ── Semantic Column Auto-Detection Keywords ─────────────────────────────────

_NAME_KEYWORDS = (
    "контрагент",
    "клиент",
    "покупатель",
    "плательщик",
    "получатель",
    "наименование",
    "партнер",
    "организация",
    "фио",
    "заказчик",
    "исполнитель",
    "customer",
    "client",
    "vendor",
    "name",
    "company",
    "counterparty",
    "товар",
    "номенклатура",
)

_AMOUNT_KEYWORDS = (
    "сумма",
    "amount",
    "итог",
    "total",
    "к оплате",
    "выручка",
    "дебет",
    "кредит",
    "стоимость",
    "цена",
    "цена_с_ндс",
    "руб",
    "rub",
    "sum",
    "price",
    "перечислено",
    "поступило",
)

_ID_KEYWORDS = (
    "номер",
    "номер_заказа",
    "номер_документа",
    "id",
    "order_id",
    "договор",
    "заказ",
    "инн",
    "счет",
    "код",
    "артикул",
    "number",
    "doc_no",
    "posting_number",
)

_DATE_KEYWORDS = (
    "дата",
    "date",
    "период",
    "время",
    "time",
    "created",
    "created_at",
    "дата_платежа",
    "дата_заказа",
    "datetime",
    "timestamp",
)


# ── Data Models ─────────────────────────────────────────────────────────────


@dataclass
class UniversalRow:
    raw_index: int
    id_val: str = ""
    name_val: str = ""
    amount_val: Decimal = Decimal("0.00")
    date_val: str = ""
    extra_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReconciliationMatch:
    status: str  # "EXACT", "FUZZY_NAME", "AMOUNT_DIFF", "ONLY_IN_A", "ONLY_IN_B"
    score: float
    row_a: Optional[UniversalRow] = None
    row_b: Optional[UniversalRow] = None
    delta_amount: Decimal = Decimal("0.00")
    comment: str = ""


@dataclass
class UniversalComparisonResult:
    file_a_name: str
    file_b_name: str
    total_rows_a: int
    total_rows_b: int
    total_amount_a: Decimal
    total_amount_b: Decimal
    matched_exact_count: int = 0
    matched_fuzzy_count: int = 0
    amount_diff_count: int = 0
    only_in_a_count: int = 0
    only_in_b_count: int = 0
    matches: List[ReconciliationMatch] = field(default_factory=list)

    @property
    def total_matched(self) -> int:
        return self.matched_exact_count + self.matched_fuzzy_count

    @property
    def total_discrepancies(self) -> int:
        return self.amount_diff_count + self.only_in_a_count + self.only_in_b_count

    @property
    def match_rate_percent(self) -> float:
        total = self.total_matched + self.total_discrepancies
        return round((self.total_matched / total * 100.0), 1) if total > 0 else 0.0


# ── File Header Inspection ──────────────────────────────────────────────────


def inspect_table_headers(
    file_path: Path, sheet_name: Optional[str] = None
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    """Inspect sheets and columns of an Excel / CSV file."""
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"Файл не найден: {p}")

    ext = p.suffix.lower()
    if ext == ".csv":
        return _inspect_csv(p)
    return _inspect_excel(p, sheet_name)


def _read_csv_lines(path: Path) -> Tuple[str, List[str]]:
    """Read CSV content with automatic encoding detection and fallback."""
    content: Optional[str] = None
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            with open(path, "r", encoding=enc) as f:
                content = f.read()
            break
        except (UnicodeDecodeError, OSError):
            continue
    if content is None:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            content = f.read()

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return ",", []

    first_line = lines[0]
    delim = (
        ";"
        if first_line.count(";") > first_line.count(",")
        else ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    )
    return delim, lines


def _inspect_csv(path: Path) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    delim, lines = _read_csv_lines(path)
    if not lines:
        return ["Лист 1"], [], []

    reader = csv.reader(lines, delimiter=delim)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return ["Лист 1"], [], []

    headers = [str(c).strip() for c in rows[0]]
    sample_rows: List[Dict[str, Any]] = []
    for r in rows[1:6]:
        sample_rows.append({headers[i]: r[i] if i < len(r) else "" for i in range(len(headers))})
    return ["Лист 1"], headers, sample_rows


def _inspect_excel(
    path: Path, sheet_name: Optional[str] = None
) -> Tuple[List[str], List[str], List[Dict[str, Any]]]:
    try:
        import python_calamine

        workbook = python_calamine.CalamineWorkbook.from_path(str(path))
        sheet_names = workbook.sheet_names
        target_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
        raw_rows = workbook.get_sheet_by_name(target_sheet).to_python()

        best_header_idx = 0
        max_valid_cells = 0
        for idx in range(min(6, len(raw_rows))):
            row = raw_rows[idx]
            valid_cells = sum(
                1 for c in row if c is not None and str(c).strip() and not _is_pure_num(c)
            )
            if valid_cells > max_valid_cells:
                max_valid_cells = valid_cells
                best_header_idx = idx

        if not raw_rows:
            return sheet_names, [], []

        raw_headers = raw_rows[best_header_idx]
        headers: List[str] = []
        for i, h in enumerate(raw_headers):
            h_str = str(h).strip() if h is not None else ""
            headers.append(h_str if h_str else f"Колонка {i + 1}")

        sample_rows: List[Dict[str, Any]] = []
        for r in raw_rows[best_header_idx + 1 : best_header_idx + 6]:
            sample_rows.append(
                {headers[i]: r[i] if i < len(r) else "" for i in range(len(headers))}
            )

        return sheet_names, headers, sample_rows
    except Exception:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            sheet_names = wb.sheetnames
            target_sheet = sheet_name if sheet_name in sheet_names else sheet_names[0]
            ws = wb[target_sheet]
            rows = list(ws.iter_rows(values_only=True))

            if not rows:
                return sheet_names, [], []

            raw_headers_row = rows[0]
            headers = [
                str(h).strip() if h is not None else f"Колонка {i + 1}"
                for i, h in enumerate(raw_headers_row)
            ]
            sample_rows = []
            for sample_row in rows[1:6]:
                sample_rows.append(
                    {
                        headers[i]: sample_row[i] if i < len(sample_row) else ""
                        for i in range(len(headers))
                    }
                )
            return sheet_names, headers, sample_rows
        finally:
            wb.close()


def _is_pure_num(val: Any) -> bool:
    if isinstance(val, (int, float, Decimal)):
        return True
    if isinstance(val, str):
        v = val.strip().replace(" ", "").replace(",", ".")
        try:
            float(v)
            return True
        except ValueError:
            return False
    return False


# ── Column Auto-Detection Heuristics ────────────────────────────────────────


def auto_detect_columns(columns: List[str]) -> Dict[str, Optional[str]]:
    """Automatically detect Name, Amount, ID, and Date columns from header names."""
    detected: Dict[str, Optional[str]] = {
        "name_col": None,
        "amount_col": None,
        "id_col": None,
        "date_col": None,
    }

    for col in columns:
        c_norm = col.lower().replace("_", " ").replace("-", " ").strip()

        # Amount Column
        if not detected["amount_col"]:
            for kw in _AMOUNT_KEYWORDS:
                if kw in c_norm:
                    detected["amount_col"] = col
                    break

        # Counterparty / Name Column
        if not detected["name_col"]:
            for kw in _NAME_KEYWORDS:
                if kw in c_norm:
                    detected["name_col"] = col
                    break

        # ID / Order No Column
        if not detected["id_col"]:
            for kw in _ID_KEYWORDS:
                if kw in c_norm:
                    detected["id_col"] = col
                    break

        # Date Column
        if not detected["date_col"]:
            for kw in _DATE_KEYWORDS:
                if kw in c_norm:
                    detected["date_col"] = col
                    break

    return detected


# ── Ingestion Helper ────────────────────────────────────────────────────────


def read_table_as_universal_rows(
    file_path: Path,
    sheet_name: Optional[str],
    name_col: Optional[str],
    amount_col: str,
    id_col: Optional[str] = None,
    date_col: Optional[str] = None,
) -> List[UniversalRow]:
    """Read any table into standardized UniversalRow objects with fail-safe error handling."""
    p = Path(file_path)
    ext = p.suffix.lower()
    raw_data: List[Dict[str, Any]] = []

    if ext == ".csv":
        delim, lines = _read_csv_lines(p)
        if lines:
            reader = csv.DictReader(lines, delimiter=delim)
            raw_data = [dict(row) for row in reader]
    else:
        # Excel read
        _, headers, _ = inspect_table_headers(p, sheet_name)
        try:
            import python_calamine

            wb_cal = python_calamine.CalamineWorkbook.from_path(str(p))
            target_sheet = sheet_name if sheet_name in wb_cal.sheet_names else wb_cal.sheet_names[0]
            raw_matrix = wb_cal.get_sheet_by_name(target_sheet).to_python()

            header_idx = 0
            for idx in range(min(6, len(raw_matrix))):
                if (
                    sum(1 for c in raw_matrix[idx] if c is not None and str(c).strip())
                    >= len(headers) // 2
                ):
                    header_idx = idx
                    break
            for row in raw_matrix[header_idx + 1 :]:
                row_dict = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
                raw_data.append(row_dict)
        except Exception:
            wb_ox = openpyxl.load_workbook(p, read_only=True, data_only=True)
            try:
                target_sheet = sheet_name if sheet_name in wb_ox.sheetnames else wb_ox.sheetnames[0]
                ws_ox = wb_ox[target_sheet]
                rows_ox = list(ws_ox.iter_rows(values_only=True))
                headers = [
                    str(h).strip() if h is not None else f"Колонка {i + 1}"
                    for i, h in enumerate(rows_ox[0])
                ]
                for r_ox in rows_ox[1:]:
                    raw_data.append(
                        {headers[i]: r_ox[i] if i < len(r_ox) else "" for i in range(len(headers))}
                    )
            finally:
                wb_ox.close()

    universal_rows: List[UniversalRow] = []
    for idx, r in enumerate(raw_data, start=2):
        # Extract Amount safely
        raw_amt = r.get(amount_col) if amount_col else "0"
        try:
            amt = to_decimal(raw_amt)
        except Exception:
            amt = Decimal("0.00")

        # Extract Name
        raw_name = r.get(name_col) if name_col else ""
        name = clean_str(raw_name)

        # Extract ID
        raw_id = r.get(id_col) if id_col else ""
        id_str = clean_str(raw_id)

        # Extract Date
        raw_date = r.get(date_col) if date_col else ""
        date_str = str(raw_date)[:10] if raw_date else ""

        # Skip completely empty rows
        if not id_str and not name and amt == Decimal("0.00"):
            continue

        universal_rows.append(
            UniversalRow(
                raw_index=idx,
                id_val=id_str,
                name_val=name,
                amount_val=amt,
                date_val=date_str,
                extra_data=r,
            )
        )

    return universal_rows


# ── String Normalization & Similarity ───────────────────────────────────────


def _normalize_token(text: str) -> str:
    """Normalize text by removing legal prefixes, accents, punctuation, and extra spaces."""
    if not text:
        return ""
    t = str(text).replace("\xa0", " ").lower().replace("ё", "е")
    t = re.sub(r'["\'«»()_.,\-/\\#№]', " ", t)
    tokens = [
        w
        for w in t.split()
        if w not in ("ооо", "ип", "зао", "пао", "ао", "нао", "ooo", "llc", "ltd") and len(w) > 1
    ]
    return "".join(tokens)


def _string_similarity(s1: str, s2: str) -> float:
    """Compute string similarity using bigram Jaccard and length-guarded substring checks."""
    t1, t2 = _normalize_token(s1), _normalize_token(s2)
    if not t1 or not t2:
        return 0.0
    if t1 == t2:
        return 1.0
    if len(t1) >= 4 and len(t2) >= 4 and (t1 in t2 or t2 in t1):
        return 0.85
    if len(t1) < 2 or len(t2) < 2:
        return 0.0
    # Jaccard bigram similarity
    b1 = {t1[i : i + 2] for i in range(len(t1) - 1)}
    b2 = {t2[i : i + 2] for i in range(len(t2) - 1)}
    if not b1 or not b2:
        return 0.0
    return len(b1 & b2) / len(b1 | b2)


# ── Universal Reconciliation Engine ─────────────────────────────────────────


def run_universal_reconciliation(
    rows_a: List[UniversalRow],
    rows_b: List[UniversalRow],
    file_a_name: str = "Файл А",
    file_b_name: str = "Файл Б",
    tolerance: str | float | Decimal = Decimal("0.00"),
    alias_repo: Optional[CustomerAliasRepository] = None,
) -> UniversalComparisonResult:
    """Execute high-speed multi-strategy reconciliation with hash indexing."""
    tol_dec = to_decimal(tolerance)
    total_amt_a = sum((r.amount_val for r in rows_a), Decimal("0.00"))
    total_amt_b = sum((r.amount_val for r in rows_b), Decimal("0.00"))

    result = UniversalComparisonResult(
        file_a_name=file_a_name,
        file_b_name=file_b_name,
        total_rows_a=len(rows_a),
        total_rows_b=len(rows_b),
        total_amount_a=total_amt_a,
        total_amount_b=total_amt_b,
    )

    used_b_indices = set()
    matches: List[ReconciliationMatch] = []

    # Build Hash Index for Rows B (O(1) lookups)
    id_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    norm_name_to_b_idx: Dict[str, List[int]] = defaultdict(list)
    for idx_b, r_b in enumerate(rows_b):
        if r_b.id_val:
            id_to_b_idx[r_b.id_val.lower()].append(idx_b)
        norm_b = _normalize_token(r_b.name_val)
        if norm_b:
            norm_name_to_b_idx[norm_b].append(idx_b)

    # 1. Exact Match Strategy: Exact (ID + Amount) or Exact (Normalized Name + Amount)
    for r_a in rows_a:
        best_b_idx: Optional[int] = None

        # 1A. Fast lookup by ID
        if r_a.id_val:
            cand_indices = id_to_b_idx.get(r_a.id_val.lower(), [])
            for idx_b in cand_indices:
                if idx_b not in used_b_indices:
                    r_b = rows_b[idx_b]
                    if abs(r_a.amount_val - r_b.amount_val) <= tol_dec:
                        best_b_idx = idx_b
                        break

        # 1B. Fast lookup by Normalized Name
        if best_b_idx is None:
            norm_a = _normalize_token(r_a.name_val)
            if norm_a:
                cand_indices = norm_name_to_b_idx.get(norm_a, [])
                for idx_b in cand_indices:
                    if idx_b not in used_b_indices:
                        r_b = rows_b[idx_b]
                        if abs(r_a.amount_val - r_b.amount_val) <= tol_dec:
                            best_b_idx = idx_b
                            break

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
            matches.append(
                ReconciliationMatch(
                    status="EXACT",
                    score=100.0,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=r_a.amount_val - r_b.amount_val,
                    comment="Полное совпадение суммы и идентификатора/названия",
                )
            )
            result.matched_exact_count += 1

    # 2. Fuzzy Match Strategy: Alias match or String similarity >= 0.75 + Amount Match
    for r_a in rows_a:
        if any(m.row_a is r_a for m in matches):
            continue

        best_b_idx = None
        best_score = 0.0

        for idx_b, r_b in enumerate(rows_b):
            if idx_b in used_b_indices:
                continue

            amt_diff = abs(r_a.amount_val - r_b.amount_val)
            if amt_diff > tol_dec:
                continue

            is_alias = False
            if alias_repo and r_a.name_val and r_b.name_val:
                is_alias = alias_repo.is_alias(r_a.name_val, r_b.name_val)

            sim = _string_similarity(r_a.name_val, r_b.name_val) if not is_alias else 1.0

            if (is_alias or sim >= 0.75) and sim > best_score:
                best_score = sim
                best_b_idx = idx_b

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
            matches.append(
                ReconciliationMatch(
                    status="FUZZY_NAME",
                    score=round(best_score * 100.0, 1),
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=r_a.amount_val - r_b.amount_val,
                    comment=f"Сумма совпала, неточное совпадение имени ({int(best_score * 100)}%)",
                )
            )
            result.matched_fuzzy_count += 1

    # 3. Discrepancy Matching: Same ID or Name, but differing amount
    for r_a in rows_a:
        if any(m.row_a is r_a for m in matches):
            continue

        best_b_idx = None
        norm_a = _normalize_token(r_a.name_val)

        # Lookup by ID
        if r_a.id_val:
            for idx_b in id_to_b_idx.get(r_a.id_val.lower(), []):
                if idx_b not in used_b_indices:
                    best_b_idx = idx_b
                    break

        # Lookup by Name
        if best_b_idx is None and norm_a:
            for idx_b in norm_name_to_b_idx.get(norm_a, []):
                if idx_b not in used_b_indices:
                    best_b_idx = idx_b
                    break

        if best_b_idx is not None:
            used_b_indices.add(best_b_idx)
            r_b = rows_b[best_b_idx]
            delta = r_a.amount_val - r_b.amount_val
            matches.append(
                ReconciliationMatch(
                    status="AMOUNT_DIFF",
                    score=50.0,
                    row_a=r_a,
                    row_b=r_b,
                    delta_amount=delta,
                    comment=f"Контрагент совпал, расхождение суммы: {delta:+,.2f} ₽",
                )
            )
            result.amount_diff_count += 1

    # 4. Items present only in File A
    for r_a in rows_a:
        if not any(m.row_a is r_a for m in matches):
            matches.append(
                ReconciliationMatch(
                    status="ONLY_IN_A",
                    score=0.0,
                    row_a=r_a,
                    row_b=None,
                    delta_amount=r_a.amount_val,
                    comment=f"Запись найдена только в {file_a_name}",
                )
            )
            result.only_in_a_count += 1

    # 5. Items present only in File B
    for idx_b, r_b in enumerate(rows_b):
        if idx_b not in used_b_indices:
            matches.append(
                ReconciliationMatch(
                    status="ONLY_IN_B",
                    score=0.0,
                    row_a=None,
                    row_b=r_b,
                    delta_amount=-r_b.amount_val,
                    comment=f"Запись найдена только в {file_b_name}",
                )
            )
            result.only_in_b_count += 1

    result.matches = matches
    return result


# ── Excel Exporter ──────────────────────────────────────────────────────────


def export_universal_reconciliation_to_excel(
    result: UniversalComparisonResult,
    output_path: Path,
) -> Path:
    """Generate structured, colored Excel workbook of universal reconciliation."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    try:
        # Sheet 1: Summary KPI
        ws_summary = wb.active
        assert ws_summary is not None
        ws_summary.title = "📊 Сводка сверки"

        # Sheet 2: Detailed Reconciliation Table
        ws_details = wb.create_sheet(title="🔍 Детальная сверка")

        # Styling Tokens
        f_title = Font(name="Segoe UI", size=14, bold=True, color="0F172A")
        f_header = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        f_body = Font(name="Segoe UI", size=10, color="0F172A")
        f_mono = Font(name="Consolas", size=10, color="0F172A")

        fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        fill_ok = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
        fill_warn = PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid")
        fill_err = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

        thin_border = Border(
            left=Side(style="thin", color="E2E8F0"),
            right=Side(style="thin", color="E2E8F0"),
            top=Side(style="thin", color="E2E8F0"),
            bottom=Side(style="thin", color="E2E8F0"),
        )

        # 1. Populate Summary Sheet
        ws_summary["A1"] = "СВОДНЫЙ АКТ УНИВЕРСАЛЬНОЙ СВЕРКИ ТАБЛИЦ"
        ws_summary["A1"].font = f_title
        ws_summary.row_dimensions[1].height = 28

        kpis: List[Tuple[str, Any]] = [
            ("Файл А (Исходный)", result.file_a_name),
            ("Файл Б (Контрольный)", result.file_b_name),
            ("Всего строк в Файле А", result.total_rows_a),
            ("Всего строк в Файле Б", result.total_rows_b),
            ("Общая сумма Файла А", float(result.total_amount_a)),
            ("Общая сумма Файла Б", float(result.total_amount_b)),
            ("Процент сходимости (Match Rate)", f"{result.match_rate_percent}%"),
            ("Полностью сопоставлено (100%)", result.matched_exact_count),
            ("Сопоставлено неточно (Проверить)", result.matched_fuzzy_count),
            ("Расхождения в сумме", result.amount_diff_count),
            ("Строк только в Файле А", result.only_in_a_count),
            ("Строк только в Файле Б", result.only_in_b_count),
        ]

        for row_idx, (k, v) in enumerate(kpis, start=3):
            ws_summary[f"A{row_idx}"] = k
            ws_summary[f"A{row_idx}"].font = Font(name="Segoe UI", size=10, bold=True)
            ws_summary[f"B{row_idx}"] = v
            ws_summary[f"B{row_idx}"].font = f_mono if isinstance(v, (int, float)) else f_body
            ws_summary[f"A{row_idx}"].border = thin_border
            ws_summary[f"B{row_idx}"].border = thin_border

        ws_summary.column_dimensions["A"].width = 38
        ws_summary.column_dimensions["B"].width = 30

        # 2. Populate Detailed Sheet
        headers_details = [
            "Статус",
            "Комментарий",
            "А: Идентификатор",
            "А: Наименование",
            "А: Сумма",
            "А: Дата",
            "Б: Идентификатор",
            "Б: Наименование",
            "Б: Сумма",
            "Б: Дата",
            "Расхождение (Дельта)",
        ]

        for col_idx, h in enumerate(headers_details, start=1):
            cell = ws_details.cell(row=1, column=col_idx, value=h)
            cell.font = f_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws_details.row_dimensions[1].height = 24

        for row_idx, m in enumerate(result.matches, start=2):
            status_label = {
                "EXACT": "Сверено",
                "FUZZY_NAME": "Проверить",
                "AMOUNT_DIFF": "Расхождение суммы",
                "ONLY_IN_A": "Только в А",
                "ONLY_IN_B": "Только в Б",
            }.get(m.status, m.status)

            fill_color = (
                fill_ok
                if m.status == "EXACT"
                else (fill_warn if m.status == "FUZZY_NAME" else fill_err)
            )

            id_a = m.row_a.id_val if m.row_a else ""
            name_a = m.row_a.name_val if m.row_a else ""
            amt_a = float(m.row_a.amount_val) if m.row_a else None
            date_a = m.row_a.date_val if m.row_a else ""

            id_b = m.row_b.id_val if m.row_b else ""
            name_b = m.row_b.name_val if m.row_b else ""
            amt_b = float(m.row_b.amount_val) if m.row_b else None
            date_b = m.row_b.date_val if m.row_b else ""

            delta_val = float(m.delta_amount)

            row_vals = [
                status_label,
                m.comment,
                id_a,
                name_a,
                amt_a,
                date_a,
                id_b,
                name_b,
                amt_b,
                date_b,
                delta_val,
            ]

            for col_idx, val in enumerate(row_vals, start=1):
                cell = ws_details.cell(row=row_idx, column=col_idx, value=val)
                cell.font = f_body
                cell.border = thin_border
                if col_idx == 1:
                    cell.fill = fill_color
                    cell.font = Font(name="Segoe UI", size=10, bold=True)
                    cell.alignment = Alignment(horizontal="center")
                elif col_idx in (5, 9, 11):
                    cell.font = f_mono
                    cell.alignment = Alignment(horizontal="right")
                    if val is not None:
                        cell.number_format = "#,##0.00"

        # Auto-fit column widths
        for col in ws_details.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws_details.column_dimensions[col_letter].width = max(12, min(max_len + 4, 45))

        ws_details.auto_filter.ref = ws_details.dimensions

        wb.save(out)
    finally:
        wb.close()

    return out
