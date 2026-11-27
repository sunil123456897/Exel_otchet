"""Smoke tests for entrypoints, license marker, PII filter, and bootstrap path guard."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

import core.bootstrap as bs
from core.infra.ingestion.constants import DEFAULT_SH1_MARKERS
from core.infra.ingestion_engine import IngestionEngine
import core.license as lic
import headless_run
import main as app_main


def test_license_dev_marker_points_to_ui_app() -> None:
    assert lic._DEV_MARKER.name == "app.py"
    assert lic._DEV_MARKER.parent.name == "ui"
    assert lic._DEV_MARKER.exists()
    assert lic.is_development_mode() is True


def test_main_preflight_gui_imports_and_pii_filter() -> None:
    entry = app_main.preflight_gui_imports()
    assert callable(entry)

    pii_filter = app_main._PiiScrubFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=r"Reading C:\Users\ivan\Desktop\secret.xlsx",
        args=(),
        exc_info=None,
    )
    assert pii_filter.filter(record) is True
    assert "ivan" not in record.msg


def test_headless_run_help_and_none_controller_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.argv", ["headless_run.py", "--help"])
    with pytest.raises(SystemExit) as exc_help:
        headless_run.main()
    assert exc_help.value.code == 0

    closed_db = [False]

    class _FakeDB:
        def close(self) -> None:
            closed_db[0] = True

    monkeypatch.setattr("sys.argv", ["headless_run.py", "--date", "01.03.2026"])
    monkeypatch.setattr(headless_run.signal, "signal", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        headless_run.Bootstrap,
        "setup",
        staticmethod(lambda *_a, **_kw: (object(), None, _FakeDB())),
    )
    with pytest.raises(SystemExit) as exc_fail:
        headless_run.main()
    assert exc_fail.value.code == 1
    assert closed_db[0] is True


def test_bootstrap_validate_path_safety_blocks_traversal(tmp_path: Path) -> None:
    root = tmp_path / "app"
    root.mkdir()
    inside = bs._validate_path_safety(root / "cache.db", root, allow_external=False)
    assert inside == (root / "cache.db").resolve()

    outside = root.parent / "secret.db"
    with pytest.raises(ValueError, match="Path traversal detected"):
        bs._validate_path_safety(outside, root, allow_external=False)

    allowed_external = bs._validate_path_safety(outside, root, allow_external=True)
    assert allowed_external == outside.resolve()


def test_ingestion_engine_empty_markers_fallback() -> None:
    eng = IngestionEngine({})
    assert eng.markers == DEFAULT_SH1_MARKERS
    assert eng.reader._header_search_terms
