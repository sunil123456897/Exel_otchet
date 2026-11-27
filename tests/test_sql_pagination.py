"""Tests for Server-Side SQL LIMIT/OFFSET Pagination and Alias Search (Ticket 10)."""

from pathlib import Path

from core.infra.db_connection import SQLiteConnectionManager
from core.infra.staging_repo import StagingDataRepository
from core.infra.customer_alias_repo import CustomerAliasRepository


def test_staging_repo_sql_limit_offset(tmp_path: Path) -> None:
    """Verify StagingDataRepository.fetch_paginated_staging executes SQL pagination correctly."""
    db_path = tmp_path / "staging_test.db"
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"

    conn_mgr = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    conn_mgr.init_db(schema_path)

    # Insert sample session & file
    conn = conn_mgr.get_connection()
    conn.execute("INSERT INTO sessions (session_id, status) VALUES ('sess_01', 'done')")
    cur = conn.execute(
        "INSERT INTO source_files (session_id, file_path, status) VALUES ('sess_01', 'curator.xlsx', 'processed')"
    )
    file_id = cur.lastrowid

    # Insert 15 sample rows
    for i in range(15):
        raw_json = f'{{"customer": "Customer {i}", "amount": "{i * 1000}.00"}}'
        conn.execute(
            "INSERT INTO staging_data (file_id, row_index, raw_content_json, date_val, amount, employee_name, source_type) "
            "VALUES (?, ?, ?, '2026-08-24', ?, 'Иванов', 'income')",
            (file_id, i + 1, raw_json, str(i * 1000) + ".00"),
        )
    conn.commit()
    conn.close()

    staging_repo = StagingDataRepository(conn_mgr)

    # Page 1 (limit 5, offset 0)
    page1, total1 = staging_repo.fetch_paginated_staging(session_id="sess_01", limit=5, offset=0)
    assert total1 == 15
    assert len(page1) == 5
    assert page1[0]["customer"] == "Customer 0"
    assert page1[4]["customer"] == "Customer 4"

    # Page 2 (limit 5, offset 5)
    page2, total2 = staging_repo.fetch_paginated_staging(session_id="sess_01", limit=5, offset=5)
    assert total2 == 15
    assert len(page2) == 5
    assert page2[0]["customer"] == "Customer 5"

    # Search filter
    filtered, f_total = staging_repo.fetch_paginated_staging(
        session_id="sess_01", search_query="Customer 10"
    )
    assert f_total == 1
    assert filtered[0]["customer"] == "Customer 10"


def test_alias_repo_sql_search(tmp_path: Path) -> None:
    """Verify CustomerAliasRepository.search_aliases executes parameterized SQL search."""
    db_path = tmp_path / "alias_test.db"
    schema_path = Path(__file__).resolve().parents[1] / "APP" / "db_schema.sql"

    conn_mgr = SQLiteConnectionManager(db_path, {"database": {"timeout": 5.0}})
    conn_mgr.init_db(schema_path)

    alias_repo = CustomerAliasRepository(conn_mgr)
    alias_repo.add_alias("ООО Альфа", "Альфа Трейд")
    alias_repo.add_alias("ООО Бета", "Бета Логистик")
    alias_repo.add_alias("ПАО Гамма", "Гамма Групп")

    # Search query
    res = alias_repo.search_aliases(query="Бета")
    assert len(res) == 1
    assert res[0].master_customer == "ООО Бета"
    assert res[0].rsch_customer == "Бета Логистик"

    # Empty query with pagination
    all_res = alias_repo.search_aliases(query="", limit=2, offset=0)
    assert len(all_res) == 2
