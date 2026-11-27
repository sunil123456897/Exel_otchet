"""Tests for Universal Table Mapper and Reconciliation Engine."""

from decimal import Decimal
from pathlib import Path
import openpyxl

from core.infra.universal_mapper import (
    auto_detect_columns,
    inspect_table_headers,
    read_table_as_universal_rows,
    run_universal_reconciliation,
    export_universal_reconciliation_to_excel,
    UniversalRow,
)


def test_auto_detect_columns():
    headers_1 = ["Номер Заказа", "Контрагент", "Сумма с НДС", "Дата Платежа", "Комментарий"]
    detected_1 = auto_detect_columns(headers_1)
    assert detected_1["name_col"] == "Контрагент"
    assert detected_1["amount_col"] == "Сумма с НДС"
    assert detected_1["id_col"] == "Номер Заказа"
    assert detected_1["date_col"] == "Дата Платежа"

    headers_2 = ["ID", "Customer Name", "Total Amount", "Created At"]
    detected_2 = auto_detect_columns(headers_2)
    assert detected_2["name_col"] == "Customer Name"
    assert detected_2["amount_col"] == "Total Amount"
    assert detected_2["id_col"] == "ID"
    assert detected_2["date_col"] == "Created At"


def test_inspect_and_read_csv(tmp_path: Path):
    csv_file = tmp_path / "test_sales.csv"
    csv_file.write_text(
        "Заказ,Клиент,Выручка,Дата\n"
        "ORD-101,ООО 'Ромашка',15000.50,2026-08-01\n"
        "ORD-102,ИП Иванов,8200.00,2026-08-02\n",
        encoding="utf-8-sig",
    )

    sheets, headers, samples = inspect_table_headers(csv_file)
    assert headers == ["Заказ", "Клиент", "Выручка", "Дата"]
    assert len(samples) == 2

    rows = read_table_as_universal_rows(
        file_path=csv_file,
        sheet_name=None,
        name_col="Клиент",
        amount_col="Выручка",
        id_col="Заказ",
        date_col="Дата",
    )
    assert len(rows) == 2
    assert rows[0].id_val == "ORD-101"
    assert rows[0].name_val == "ООО 'Ромашка'"
    assert rows[0].amount_val == Decimal("15000.50")


def test_inspect_and_read_excel(tmp_path: Path):
    xlsx_file = tmp_path / "test_bank.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Выписка"
    ws.append(["№ п/п", "Плательщик", "Поступило", "Дата"])
    ws.append(["1", "ООО Ромашка", 15000.50, "01.08.2026"])
    ws.append(["2", "ООО Вектор", 4500.00, "02.08.2026"])
    wb.save(xlsx_file)

    sheets, headers, samples = inspect_table_headers(xlsx_file)
    assert "Выписка" in sheets
    assert "Плательщик" in headers
    assert "Поступило" in headers

    rows = read_table_as_universal_rows(
        file_path=xlsx_file,
        sheet_name="Выписка",
        name_col="Плательщик",
        amount_col="Поступило",
        id_col="№ п/п",
        date_col="Дата",
    )
    assert len(rows) == 2
    assert rows[0].name_val == "ООО Ромашка"
    assert rows[0].amount_val == Decimal("15000.50")
    assert rows[1].amount_val == Decimal("4500.00")


def test_run_universal_reconciliation_exact_and_discrepancies():
    rows_a = [
        UniversalRow(
            raw_index=2, id_val="101", name_val="ООО Ромашка", amount_val=Decimal("15000.00")
        ),
        UniversalRow(
            raw_index=3, id_val="102", name_val="ООО Ромашка Холдинг", amount_val=Decimal("8000.00")
        ),
        UniversalRow(
            raw_index=4, id_val="103", name_val="АО Альфа", amount_val=Decimal("50000.00")
        ),
        UniversalRow(
            raw_index=5, id_val="104", name_val="ООО ТолькоВА", amount_val=Decimal("1200.00")
        ),
    ]

    rows_b = [
        # Exact match
        UniversalRow(
            raw_index=2, id_val="101", name_val="ООО 'Ромашка'", amount_val=Decimal("15000.00")
        ),
        # Fuzzy Name match
        UniversalRow(raw_index=3, id_val="", name_val="ООО Ромашка", amount_val=Decimal("8000.00")),
        # Amount difference
        UniversalRow(
            raw_index=4, id_val="103", name_val="АО Альфа", amount_val=Decimal("48500.00")
        ),
        # Only in B
        UniversalRow(
            raw_index=5, id_val="999", name_val="ООО ТолькоВБ", amount_val=Decimal("7770.00")
        ),
    ]

    result = run_universal_reconciliation(
        rows_a=rows_a,
        rows_b=rows_b,
        file_a_name="Реестр1С.xlsx",
        file_b_name="ВыпискаСбер.xlsx",
    )

    assert result.total_rows_a == 4
    assert result.total_rows_b == 4
    assert result.matched_exact_count == 1
    assert result.matched_fuzzy_count == 1
    assert result.amount_diff_count == 1
    assert result.only_in_a_count == 1
    assert result.only_in_b_count == 1
    assert result.total_matched == 2


def test_export_universal_reconciliation_to_excel(tmp_path: Path):
    rows_a = [
        UniversalRow(
            raw_index=2, id_val="1", name_val="ООО Ромашка", amount_val=Decimal("10000.00")
        ),
    ]
    rows_b = [
        UniversalRow(
            raw_index=2, id_val="1", name_val="ООО Ромашка", amount_val=Decimal("10000.00")
        ),
    ]
    result = run_universal_reconciliation(rows_a, rows_b, "A.xlsx", "B.xlsx")

    out_file = tmp_path / "reconciliation_report.xlsx"
    saved = export_universal_reconciliation_to_excel(result, out_file)
    assert saved.exists()

    wb = openpyxl.load_workbook(saved, data_only=True)
    assert "📊 Сводка сверки" in wb.sheetnames
    assert "🔍 Детальная сверка" in wb.sheetnames
    wb.close()


def test_empty_or_prefix_only_names_do_not_false_match():
    # Names that normalize to empty should not match even if amounts match
    rows_a = [
        UniversalRow(raw_index=2, id_val="", name_val="ООО", amount_val=Decimal("5000.00")),
        UniversalRow(raw_index=3, id_val="", name_val="   ", amount_val=Decimal("1000.00")),
    ]
    rows_b = [
        UniversalRow(raw_index=2, id_val="", name_val="ИП", amount_val=Decimal("5000.00")),
        UniversalRow(raw_index=3, id_val="", name_val="ЗАО", amount_val=Decimal("1000.00")),
    ]
    result = run_universal_reconciliation(rows_a, rows_b, "A.xlsx", "B.xlsx")
    assert result.matched_exact_count == 0
    assert result.matched_fuzzy_count == 0
    assert result.only_in_a_count == 2
    assert result.only_in_b_count == 2


def test_csv_semicolon_and_cp1251_reading(tmp_path: Path):
    csv_file = tmp_path / "bank_1c_cp1251.csv"
    content = "Номер;Контрагент;Сумма;Дата\n101;ООО «Берёзка»;25000,50;15.08.2026\n"
    csv_file.write_bytes(content.encode("cp1251"))

    sheets, headers, samples = inspect_table_headers(csv_file)
    assert headers == ["Номер", "Контрагент", "Сумма", "Дата"]

    rows = read_table_as_universal_rows(
        file_path=csv_file,
        sheet_name=None,
        name_col="Контрагент",
        amount_col="Сумма",
        id_col="Номер",
        date_col="Дата",
    )
    assert len(rows) == 1
    assert rows[0].id_val == "101"
    assert "Берёзка" in rows[0].name_val or "Березка" in rows[0].name_val
    assert rows[0].amount_val == Decimal("25000.50")


def test_fail_soft_corrupted_amount(tmp_path: Path):
    xlsx_file = tmp_path / "corrupted_formula.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["ID", "Name", "Amount"])
    ws.append(["1", "Valid Row", 1000.0])
    ws.append(["2", "Formula Error Row", "#VALUE!"])
    ws.append(["3", "Text in Amount Row", "ОШИБКА"])
    wb.save(xlsx_file)
    wb.close()

    rows = read_table_as_universal_rows(
        file_path=xlsx_file,
        sheet_name=None,
        name_col="Name",
        amount_col="Amount",
        id_col="ID",
    )
    assert len(rows) == 3
    assert rows[0].amount_val == Decimal("1000.00")
    assert rows[1].amount_val == Decimal("0.00")
    assert rows[2].amount_val == Decimal("0.00")
