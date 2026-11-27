"""Регрессионные тесты блокирующе-безопасных утилит core.infra.utils.

Покрывает:
* UNC-пути не должны отбрасываться быстрой проверкой буквы диска —
  на Python 3.12+ у ``Path("\\\\server\\share\\f.xlsx").drive`` значение
  ``\\server\\share``, которого никогда нет в ``os.listdrives()``; из-за
  этого живая сетевая шара считалась несуществующей и ломала авто-поиск
  файлов (discovery_service, bootstrap).
* ``_run_io_with_timeout`` бросает таймаут, не блокируя вызывающий поток,
  и оставляет воркер daemon-потоком, чтобы зависший сетевой диск не
  вешал завершение интерпретатора (non-daemon потоки дожидаются при
  выходе).
"""
from __future__ import annotations

import concurrent.futures
import threading
import time
from pathlib import Path

import pytest
from core.infra.utils import _run_io_with_timeout, path_exists_with_timeout


class TestPathExistsWithTimeoutUnc:
    def test_unc_path_not_rejected_by_drive_shortcut(self, monkeypatch):
        # os.listdrives() видит только локальные буквы; UNC-шара
        # \\server\share там никогда не значится.
        monkeypatch.setattr("os.listdrives", lambda: ["C:\\", "D:\\"])
        monkeypatch.setattr(Path, "exists", lambda self: True)

        assert path_exists_with_timeout(r"\\server\share\reports\file.xlsx") is True

    def test_unc_variant_with_forward_slashes_not_rejected(self, monkeypatch):
        monkeypatch.setattr("os.listdrives", lambda: ["C:\\"])
        monkeypatch.setattr(Path, "exists", lambda self: True)

        assert path_exists_with_timeout("//server/share/reports/file.xlsx") is True

    def test_missing_drive_letter_still_rejected_without_exists(self, monkeypatch):
        exists_called = {"value": False}
        monkeypatch.setattr("os.listdrives", lambda: ["C:\\"])

        def _exists(self) -> bool:
            exists_called["value"] = True
            return True

        monkeypatch.setattr(Path, "exists", _exists)

        assert path_exists_with_timeout("Z:\\reports\\file.xlsx") is False
        assert exists_called["value"] is False

    def test_present_drive_letter_checks_existence(self, monkeypatch):
        monkeypatch.setattr("os.listdrives", lambda: ["C:\\", "Z:\\"])
        monkeypatch.setattr(Path, "exists", lambda self: True)

        assert path_exists_with_timeout("Z:\\reports\\file.xlsx") is True


class TestIoTimeoutWorkerIsDaemon:
    def test_timeout_raises_and_abandoned_worker_is_daemon(self):
        def slow_block() -> None:
            time.sleep(5)

        with pytest.raises(concurrent.futures.TimeoutError):
            _run_io_with_timeout(slow_block, timeout=0.1)

        time.sleep(0.2)  # дать брошенному воркеру появиться в enumerate()
        leftovers = [
            t
            for t in threading.enumerate()
            if t is not threading.main_thread() and not t.daemon
        ]
        assert leftovers == [], (
            f"брошенный воркер должен быть daemon-потоком, иначе он "
            f"заблокирует завершение процесса: {leftovers}"
        )

    def test_fast_call_returns_result(self):
        assert _run_io_with_timeout(lambda: 42, timeout=1.0) == 42

    def test_exception_propagates_to_caller(self):
        def boom() -> None:
            raise ValueError("boom")

        with pytest.raises(ValueError, match="boom"):
            _run_io_with_timeout(boom, timeout=1.0)
