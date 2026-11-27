import sys
import logging
import logging.handlers
import ctypes
from pathlib import Path
from typing import Any, Callable

app_root = Path(__file__).parent.absolute()
repo_root = app_root.parent.absolute()
if str(app_root) not in sys.path:
    sys.path.insert(0, str(app_root))
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from core.shared.path_scrub import scrub_path  # noqa: E402


class _PiiScrubFilter(logging.Filter):
    """Redact Windows user names / SMB shares from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_path(record.msg)
        return True


def preflight_gui_imports() -> Callable[[Any], None]:
    """Verify that GUI dependencies can be imported cleanly."""
    import flet as ft  # noqa: F401
    from ui.app import main as flet_main

    entry: Callable[[Any], None] = flet_main
    return entry


def _enable_dpi_awareness() -> None:
    """Enable per-monitor DPI awareness so the UI is crisp on HiDPI displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            logging.debug("DPI awareness setup unavailable", exc_info=True)


def main() -> None:
    log_file = app_root / "startup_log.txt"
    handlers: list[logging.Handler] = []
    try:
        handlers.append(
            logging.handlers.RotatingFileHandler(
                log_file,
                encoding="utf-8",
                maxBytes=10 * 1024 * 1024,  # 10 MB
                backupCount=5,
                delay=True,
            )
        )
    except Exception:
        logging.debug("Startup file logging disabled", exc_info=True)
    handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )
    logger = logging.getLogger("Main")
    _pii_filter = _PiiScrubFilter()
    for _handler in logging.getLogger().handlers:
        _handler.addFilter(_pii_filter)
    logger.info(f"--- STARTING Master-Report: {app_root} ---")
    _enable_dpi_awareness()

    try:
        from core.license import check_license

        view_only = check_license()
    except Exception:
        view_only = False
    if view_only:
        logger.warning("License expired — starting in view-only mode")

    try:
        import flet as ft
        from ui.app import main as flet_main

        logger.info("Launching Modern Flet UI...")
        ft.run(flet_main)
    except Exception as e:
        logger.critical(f"Failed to launch Modern Flet UI: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
