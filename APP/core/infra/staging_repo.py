import json
import logging
import decimal
import threading
import queue
import time
from typing import Any, Callable, Dict, List, Optional
from pathlib import Path
from core.infra.db_connection import SQLiteConnectionManager, sanitize_data


class DBWriterThread(threading.Thread):
    """Background thread that batches staging data writes to SQLite."""

    BATCH_SIZE = 500
    BATCH_TIMEOUT = 0.5

    def __init__(
        self,
        connection_manager: SQLiteConnectionManager,
        q: "queue.Queue[Any]",
        error_callback: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        super().__init__(name="DBWriterThread", daemon=True)
        self.connection_manager = connection_manager
        self.q = q
        self.running = True
        self.logger = logging.getLogger(__name__)
        self.error_callback = error_callback

    _WRITE_RETRIES = 1  # One retry on transient failure before giving up

    def _collect_batch(self, first_item: Any) -> tuple[List[Any], bool]:
        batch: List[Any] = [first_item]
        while len(batch) < self.BATCH_SIZE:
            try:
                next_item = self.q.get_nowait()
            except queue.Empty:
                break
            if next_item is None:
                self.q.task_done()
                return batch, True
            batch.append(next_item)
        return batch, False

    def _acknowledge_batch(self, batch: List[Any]) -> None:
        for _ in batch:
            try:
                self.q.task_done()
            except ValueError:
                self.logger.debug("task_done called on already drained batch item")

    def run(self) -> None:
        while self.running or not self.q.empty():
            batch: List[Any] = []
            try:
                item = self.q.get(timeout=self.BATCH_TIMEOUT)
                if item is None:
                    self.q.task_done()
                    break
                batch, should_stop = self._collect_batch(item)
                if batch:
                    self._process_batch_with_retry(batch)
                    self._acknowledge_batch(batch)
                if should_stop:
                    return
            except queue.Empty:
                continue
            except Exception as e:
                self.logger.error(f"Error in DBWriterThread: {e}", exc_info=True)
                if self.error_callback is not None:
                    self.error_callback(e)
                self._acknowledge_batch(batch)

    def _process_batch_with_retry(self, batch: List[Any]) -> None:
        """Try to process a batch, retrying once on transient errors.

        Previously a single _process_batch failure silently dropped the
        entire batch — rows were lost even though task_done() was called,
        making wait_for_writes() return as if everything succeeded.
        The retry gives transient SQLite lock errors a second chance before
        the data is declared lost.
        """
        try:
            self._process_batch(batch)
            return
        except Exception as first_err:
            self.logger.warning(
                "Batch write failed (attempt 1/%d): %s. Retrying...",
                self._WRITE_RETRIES + 1,
                first_err,
            )
        # Retry once
        try:
            self._process_batch(batch)
            self.logger.info("Batch write succeeded on retry.")
            return
        except Exception as retry_err:
            self.logger.critical(
                "Batch write failed on retry too. %d rows LOST: %s",
                sum(len(rows) for _, rows in batch),
                retry_err,
                exc_info=True,
            )
            if self.error_callback is not None:
                self.error_callback(retry_err)
            raise

    def _process_batch(self, batch: List[Any]) -> None:
        sql = "INSERT INTO staging_data (file_id, row_index, raw_content_json, date_val, amount, employee_name, source_type) VALUES (?, ?, ?, ?, ?, ?, ?)"
        all_data: List[Any] = []
        for file_id, rows in batch:
            for r in rows:
                amt_raw = r.get("amount", 0)
                try:
                    amt_val = decimal.Decimal(str(amt_raw))
                except (decimal.InvalidOperation, TypeError, ValueError):
                    amt_val = decimal.Decimal("0.00")
                    try:
                        from core.domain.data_loss_log import record_loss

                        record_loss(
                            source=f"staging_repo:file_id={file_id}",
                            kind="numeric_coercion",
                            reason=f"amount field could not be parsed: {amt_raw!r}",
                            row_index=r.get("_row_index"),
                            field="amount",
                            original_value=amt_raw,
                        )
                    except Exception:
                        self.logger.debug("Failed to record numeric coercion loss", exc_info=True)

                all_data.append(
                    (
                        file_id,
                        r.get("_row_index"),
                        json.dumps(sanitize_data(r), ensure_ascii=False),
                        r.get("date"),
                        amt_val,
                        r.get("employee_name"),
                        r.get("source_type"),
                    )
                )

        if not all_data:
            return

        def _save() -> None:
            conn = self.connection_manager.get_connection()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.executemany(sql, all_data)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

        self.connection_manager.execute_with_retry(_save)

    def stop(self) -> None:
        self.running = False
        self.q.put(None)


class StagingDataRepository:
    def __init__(self, connection_manager: SQLiteConnectionManager):
        self.connection_manager = connection_manager
        self.write_queue: queue.Queue[Any] = queue.Queue()
        self._write_error: Optional[Exception] = None
        self._write_error_lock = threading.Lock()
        self.writer_thread = DBWriterThread(
            self.connection_manager,
            self.write_queue,
            error_callback=self._record_write_error,
        )
        self.writer_thread.start()

    def _record_write_error(self, error: Exception) -> None:
        with self._write_error_lock:
            if self._write_error is None:
                self._write_error = error

    def save_staging_data(self, file_id: int, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            return
        self.write_queue.put((file_id, rows))

    def save_parsed_rsch_rows(self, session_id: str, rows: List[Dict[str, Any]]) -> None:
        """Save normalized RSCH rows into staging_data and source_files under session_id."""
        if not rows:
            return
        conn = self.connection_manager.get_connection()
        try:
            with conn:
                conn.execute(
                    "INSERT OR IGNORE INTO sessions (session_id, status) VALUES (?, 'in_progress')",
                    (session_id,),
                )
                file_id_map: Dict[str, int] = {}
                for r in rows:
                    fn = str(r.get("file_name", "unknown"))
                    if fn not in file_id_map:
                        cur = conn.execute(
                            "INSERT INTO source_files (session_id, file_path, status) VALUES (?, ?, 'processed')",
                            (session_id, fn),
                        )
                        file_id_map[fn] = cur.lastrowid or 0

                    f_id = file_id_map[fn]
                    raw_json = json.dumps(
                        {
                            k: str(v) if isinstance(v, decimal.Decimal) else v
                            for k, v in r.items()
                            if k != "date_obj"
                        },
                        ensure_ascii=False,
                    )
                    conn.execute(
                        "INSERT INTO staging_data (file_id, row_index, raw_content_json, date_val, amount, employee_name, source_type) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            f_id,
                            r.get("row_idx", 0),
                            raw_json,
                            r.get("date_str", ""),
                            str(r.get("total", "0.00")),
                            r.get("curator", "RSCH"),
                            "RSCH",
                        ),
                    )
        finally:
            conn.close()

    def get_consolidated_data(self, session_id: str) -> List[Dict[str, Any]]:
        sql = """
            SELECT staging_data.raw_content_json, staging_data.employee_name,
                   staging_data.date_val, staging_data.row_index, source_files.file_path
            FROM staging_data
            JOIN source_files ON staging_data.file_id = source_files.id
            WHERE source_files.session_id = ?
            ORDER BY staging_data.employee_name, staging_data.date_val
        """
        results = []
        conn = self.connection_manager.get_connection()
        try:
            for row in conn.execute(sql, (session_id,)):
                try:
                    data = json.loads(row["raw_content_json"])
                except (json.JSONDecodeError, TypeError):
                    # Одна битая запись (обрыв при жёстком выключении) не
                    # должна ронять всю консолидацию — пропускаем и логируем.
                    logging.warning(
                        "Staging row %s (%s) has corrupt raw_content_json — skipped",
                        row["row_index"],
                        row["employee_name"],
                    )
                    continue
                data.update(
                    {
                        "employee_name": row["employee_name"],
                        "date": row["date_val"],
                        "_source_info": f"{Path(row['file_path']).name} : Строка {row['row_index']}",
                    }
                )
                results.append(data)
        finally:
            conn.close()
        return results

    def fetch_paginated_staging(
        self,
        session_id: str,
        limit: int = 50,
        offset: int = 0,
        search_query: str = "",
        status_filter: str = "",
    ) -> tuple[List[Dict[str, Any]], int]:
        """Fetch a paginated chunk of staging data with total count via SQL LIMIT / OFFSET."""
        conn = self.connection_manager.get_connection()
        try:
            pattern = f"%{search_query.strip()}%" if search_query else None
            eff_filter = status_filter if (status_filter and status_filter.lower() != "all") else None
            base_params: List[Any] = [
                session_id,
                pattern,
                pattern,
                pattern,
                eff_filter,
                eff_filter,
            ]

            count_sql = """
                SELECT COUNT(*) FROM staging_data
                JOIN source_files ON staging_data.file_id = source_files.id
                WHERE source_files.session_id = ?
                  AND (? IS NULL OR staging_data.raw_content_json LIKE ? OR staging_data.employee_name LIKE ?)
                  AND (? IS NULL OR staging_data.source_type = ?)
            """
            cur = conn.execute(count_sql, base_params)
            row = cur.fetchone()
            total_count = row[0] if row else 0

            fetch_sql = """
                SELECT staging_data.raw_content_json, staging_data.employee_name,
                       staging_data.date_val, staging_data.row_index, source_files.file_path
                FROM staging_data
                JOIN source_files ON staging_data.file_id = source_files.id
                WHERE source_files.session_id = ?
                  AND (? IS NULL OR staging_data.raw_content_json LIKE ? OR staging_data.employee_name LIKE ?)
                  AND (? IS NULL OR staging_data.source_type = ?)
                ORDER BY staging_data.id ASC
                LIMIT ? OFFSET ?
            """
            page_params = base_params + [limit, offset]
            results: List[Dict[str, Any]] = []
            for r in conn.execute(fetch_sql, page_params):
                try:
                    d = json.loads(r["raw_content_json"])
                except Exception:
                    logging.debug("Skipping corrupt paginated staging row", exc_info=True)
                    continue
                d.update(
                    {
                        "employee_name": r["employee_name"],
                        "date": r["date_val"],
                        "_source_info": f"{Path(r['file_path']).name} : Строка {r['row_index']}",
                    }
                )
                results.append(d)

            return results, total_count
        finally:
            conn.close()

    def close(self) -> None:
        self.writer_thread.stop()
        self.writer_thread.join(timeout=5.0)

    def wait_for_writes(self, timeout: float = 30.0) -> None:
        """Дождаться завершения очереди записи (не дольше ``timeout``).

        queue.join() без таймаута может зависнуть навсегда при
        зависшем/медленном локальном диске или антивирусе — при закрытии
        приложения это заморозило бы окно (вызов идёт из UI-потока).
        Опрашиваем очередь с ограничением по времени; необработанные
        записи при этом теряются осознанно (приложение всё равно
        завершается).
        """
        deadline = time.monotonic() + timeout
        while self.write_queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.05)
        with self._write_error_lock:
            if self._write_error is not None:
                err = self._write_error
                self._write_error = None
                raise err
