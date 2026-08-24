"""Thread-Safe Worker Event Queue for UI Progress & Telemetry."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, List, Optional

logger = logging.getLogger("EventQueue")


@dataclass(frozen=True)
class PipelineProgressEvent:
    percentage: float  # 0.0 to 1.0
    message: str = ""
    current_file: str = ""
    step: int = 0
    total_steps: int = 0


@dataclass(frozen=True)
class LogMessageEvent:
    level: str
    message: str
    timestamp: float = 0.0

    def __post_init__(self) -> None:
        if self.timestamp == 0.0:
            object.__setattr__(self, "timestamp", time.time())


@dataclass(frozen=True)
class StatusChangedEvent:
    is_busy: bool
    operation_name: str = ""
    status_message: str = ""


@dataclass(frozen=True)
class OperationCompletedEvent:
    success: bool
    message: str = ""
    output_path: Optional[Path] = None


class WorkerEventQueue:
    """Thread-safe event channel for background worker telemetry to UI."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._listeners: List[Callable[[Any], None]] = []

    def subscribe(self, listener: Callable[[Any], None]) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[Any], None]) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def publish(self, event: Any) -> None:
        with self._lock:
            subscribers = list(self._listeners)
        for sub in subscribers:
            try:
                sub(event)
            except Exception as e:
                logger.debug("Error in event subscriber %s: %s", sub, e)
