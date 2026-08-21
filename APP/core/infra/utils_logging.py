"""Module: utils_logging
Description: Logging and PII scrubbing utilities for Master-Report.
Maintained for high modularity, testability, and structural integrity.
"""

from __future__ import annotations

import logging
import re

# Path-scrubbing helpers live in core.shared.path_scrub.
# Re-exported here for backward compatibility.
from core.shared.path_scrub import scrub_path, safe_file_label  # noqa: F401

WINDOWS_USER_RE = re.compile(r"C:\\Users\\[^\\]+", re.IGNORECASE)
SMB_RE = re.compile(r"\\\\[^\\]+\\[^\\]+")


class MemoryLogHandler(logging.Handler):
    """General in-memory log buffer handler."""

    def __init__(self, max_records: int = 1000) -> None:
        super().__init__()
        self.max_records = max_records
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        self.records.append(msg)
        if len(self.records) > self.max_records:
            self.records = self.records[-self.max_records :]
