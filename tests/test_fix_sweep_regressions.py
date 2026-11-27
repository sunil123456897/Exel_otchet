"""Регрессионные тесты исправлений по итогам аудита проекта (2026-08).

Каждый класс соответствует одному исправлению; тесты написаны до правок
(TDD: сначала падают, затем проходят).
"""

from __future__ import annotations

import sqlite3
import threading
import time
from datetime import date
from pathlib import Path

import pytest


# ── Фикс 4: staging_repo.get_consolidated_data переживает битую JSON-строку


class TestStagingCorruptRowSkipped:
    def test_corrupt_json_row_is_skipped(self) -> None:
        from core.infra.staging_repo import StagingDataRepository

        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute(
            "CREATE TABLE staging_data (raw_content_json TEXT, employee_name TEXT,"
            " date_val TEXT, row_index INT, file_id INT)"
        )
        conn.execute("CREATE TABLE source_files (id INT, session_id TEXT, file_path TEXT)")
        conn.execute("INSERT INTO source_files VALUES (1, 's1', 'C:/x.xlsx')")
        conn.execute("INSERT INTO staging_data VALUES ('{broken json', 'Иван', '2026-01-01', 1, 1)")
        conn.execute(
            "INSERT INTO staging_data VALUES ('{\"ok\": true}', 'Пётр', '2026-01-02', 2, 1)"
        )

        class _Mgr:
            def get_connection(self):
                return conn

        repo = StagingDataRepository(_Mgr())
        try:
            results = repo.get_consolidated_data("s1")
        finally:
            repo.close()

        assert len(results) == 1
        assert results[0]["ok"] is True


# ── Фикс 5: export_writer — понятная ошибка вместо AssertionError


class TestExportWriterNoneWorkbook:
    def test_write_daily_data_raises_clear_error_when_workbook_unavailable(
        self, monkeypatch
    ) -> None:
        from core.infra.export_writer import ExportPreflightError, MasterWriter

        writer = MasterWriter(config={"paths": {"master_file": "x.xlsx"}})
        monkeypatch.setattr(writer, "_get_workbook", lambda *a, **k: None)

        with pytest.raises(ExportPreflightError):
            writer.write_daily_data(date(2026, 8, 1), [])


# ── Фикс 6: DnD-пути с пробелами в ui_employee_table


class TestParseDndPaths:
    def test_paths_with_spaces_kept_whole(self) -> None:
        from ui.views.employees_view import parse_dnd_paths

        raw = "{C:/Отчет кураторов 1/ф.xlsx} C:/plain.xlsx"
        assert parse_dnd_paths(raw) == [
            "C:/Отчет кураторов 1/ф.xlsx",
            "C:/plain.xlsx",
        ]

    def test_single_plain_path(self) -> None:
        from ui.views.employees_view import parse_dnd_paths

        assert parse_dnd_paths("C:/plain.xlsx") == ["C:/plain.xlsx"]

    def test_empty_and_whitespace(self) -> None:
        from ui.views.employees_view import parse_dnd_paths

        assert parse_dnd_paths("") == []
        assert parse_dnd_paths("   ") == []


# ── Фикс 7: rsch_service — не удалять прошлый отчёт при 0 строк


class TestRschZeroRowsKeepsPreviousReport:
    def test_previous_report_marked_partial_not_deleted(self, tmp_path: Path, monkeypatch) -> None:
        from core.services.rsch_service import RschService

        out = tmp_path / "РСЧ_отчет_01.08.2026.xlsx"
        out.write_bytes(b"previous report")

        monkeypatch.setattr(
            "core.services.rsch_service.build_rsch_report",
            lambda *a, **k: 0,
        )
        done: list[tuple[bool, str]] = []
        svc = RschService(
            start_thread_fn=lambda fn: fn(),
            get_drive_letters_fn=lambda: (),
        )
        svc.run_rsch_report_batch(
            [tmp_path / "src.xlsx"],
            [out],
            date(2026, 8, 1),
            on_complete=lambda ok, msg, _d: done.append((ok, msg)),
        )

        assert done and done[0][0] is False  # 0 строк — отчёт не собран
        assert not out.exists(), "старый отчёт не должен удаляться"
        partials = list(tmp_path.glob("*.partial.xlsx"))
        assert len(partials) == 1, "старый отчёт должен стать .partial"


# ── Фикс 8: шаблон РСЧ ищется от корня репозитория, а не от APP/


class TestRschTemplatePath:
    def test_default_template_path_points_at_repo_root(self) -> None:
        from core.infra.rsch import _build, _format, _template

        for mod in (_build, _format, _template):
            repo_root = Path(mod.__file__).resolve().parents[4]
            expected = repo_root / "РСЧ" / "шаблон отчета.xlsx"
            assert mod.DEFAULT_RSCH_TEMPLATE_PATH == expected, (
                f"{mod.__name__}: шаблон ищется не от корня репозитория"
            )


# ── Фикс 9: discovery_service — проверка кэша через таймаутный exists


class TestDiscoveryStaleCheckUsesTimeout:
    def test_stale_check_uses_timed_existence_probe(self, monkeypatch) -> None:
        from core.infra.discovery_service import DiscoveryService

        svc = DiscoveryService(config_controller=object(), ingestion=object())
        calls: list[tuple[str, float]] = []
        monkeypatch.setattr(
            "core.infra.discovery_service.path_exists_with_timeout",
            lambda p, timeout=3.0: calls.append((str(p), timeout)) or True,
        )
        cached = [{"path": r"\\net\a.xlsx"}, {"path": r"\\net\b.xlsx"}]

        assert svc._discovery_cache_is_stale(cached, sample_size=5) is False
        assert calls, "проверка существования должна идти через path_exists_with_timeout"
        assert calls[0] == (r"\\net\a.xlsx", 3.0)


# ── Фикс 10: воркеры executor'а — daemon, shutdown не блокирует


class TestDaemonThreadPoolExecutor:
    def test_workers_are_daemon(self) -> None:
        from core.app.performance import DaemonThreadPoolExecutor

        ex = DaemonThreadPoolExecutor(max_workers=1, thread_name_prefix="daemon-pool-test")
        ex.submit(time.sleep, 5)
        time.sleep(0.3)
        workers = [t for t in threading.enumerate() if t.name.startswith("daemon-pool-test")]
        assert workers, "воркер должен существовать"
        assert all(t.daemon for t in workers), (
            "воркеры должны быть daemon-потоками, иначе зависший сетевой "
            "диск заблокирует завершение приложения"
        )
        ex.shutdown(wait=False)


# ── Фикс 11: ConfigController — защита save_config от гонки потоков


class TestConfigConcurrentSave:
    def test_parallel_saves_do_not_corrupt_config(self, tmp_path: Path) -> None:
        from core.infra.config_controller import ConfigController

        cfg_path = tmp_path / "config.yaml"
        cfg_path.write_text("paths:\n  master_file: X\n", encoding="utf-8")
        cc = ConfigController(str(cfg_path))
        cc.config["logic"] = {"commission_is_percent": True}

        errors: list[Exception] = []

        def save() -> None:
            try:
                cc.save_config()
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=save) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        loaded = cc.load_config()
        assert "logic" in loaded


# ── Фикс 12: export_writer — дубликаты строк получают свои индексы


class TestExportDuplicateRowsGetOwnIndices:
    def test_duplicate_rows_get_distinct_data_indices(self) -> None:
        from openpyxl import Workbook

        from core.infra.export_writer import MasterWriter

        writer = MasterWriter(config={"paths": {"master_file": "x.xlsx"}})
        wb = Workbook()
        ws = wb.active
        base = {
            "Источник": "A",
            "сумма платежа ПРИХОД": 100,
            "сумма платежа РАСХОД": 0,
            "комиссия": 0,
            "ИТОГ": 100,
        }
        rows = [
            dict(base),
            dict(base),
            {
                "Источник": "B",
                "сумма платежа ПРИХОД": 200,
                "сумма платежа РАСХОД": 0,
                "комиссия": 0,
                "ИТОГ": 200,
            },
        ]
        _warnings, idx_map = writer._append_data_rows(ws, date(2026, 8, 1), rows, curator="boris")
        assert len(idx_map) == 3
        assert sorted(idx_map.values()) == [0, 1, 2], (
            f"дубликаты строк должны получать собственные индексы, "
            f"а не индекс первой равной строки: {idx_map}"
        )


# ── Фикс 13: reconciliation — понятная ошибка при отсутствии колонки РСЧ


class TestReconciliationRschMissingHeader:
    def test_missing_income_column_raises_clear_error(self) -> None:
        from openpyxl import Workbook

        from core.infra.reconciliation._collect import _collect_rsch_rows

        wb = Workbook()
        ws = wb.active
        ws.title = "рсч 01.08"
        ws.append(["Расход", "ЗАКАЗЧИК", "ИСПОЛНИТЕЛЬ", "Контрагент", "Комментарий"])
        ws.append([100, "А", "Б", "В", ""])

        with pytest.raises(ValueError) as exc_info:
            _collect_rsch_rows(ws)
        msg = str(exc_info.value)
        assert "Приход" in msg
        assert "рсч 01.08" in msg


# ── Фикс 14: bootstrap — префиксная проверка traversal с границей сегмента


class TestBootstrapPathSafetyBoundary:
    def test_sibling_dir_does_not_pass_prefix_check(self, monkeypatch) -> None:
        from core.bootstrap import _validate_path_safety

        def _resolve_raises(self):
            raise OSError("network unavailable")

        monkeypatch.setattr(Path, "resolve", _resolve_raises)

        with pytest.raises(ValueError):
            _validate_path_safety(Path("C:/app2/secret.txt"), Path("C:/app"))

    def test_child_dir_still_allowed(self, monkeypatch) -> None:
        from core.bootstrap import _validate_path_safety

        def _resolve_raises(self):
            raise OSError("network unavailable")

        monkeypatch.setattr(Path, "resolve", _resolve_raises)

        result = _validate_path_safety(Path("C:/app/sub/file.xlsx"), Path("C:/app"))
        assert str(result) == "C:\\app\\sub\\file.xlsx"


# ── Фикс 15: updater — GitHub-zipball с обёрткой принимается (см. test_updater)
