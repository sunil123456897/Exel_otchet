from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class VersionManifest:
    """A release manifest (from GitHub or embedded in an offline ZIP)."""

    version: str
    sha256: str
    size: int
    asset: str = ""
    channel: str = "stable"
    product: str = "MasterReport"
    min_updater_version: str = "1.0.0"
    config_schema: int = 1
    database_schema: int = 1
    published_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "product": self.product,
            "version": self.version,
            "channel": self.channel,
            "asset": self.asset,
            "sha256": self.sha256,
            "size": self.size,
            "min_updater_version": self.min_updater_version,
            "config_schema": self.config_schema,
            "database_schema": self.database_schema,
            "published_utc": self.published_utc,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "VersionManifest":
        return cls(
            version=str(d["version"]),
            sha256=str(d["sha256"]),
            size=int(d["size"]),
            asset=str(d.get("asset", "")),
            channel=str(d.get("channel", "stable")),
            product=str(d.get("product", "MasterReport")),
            min_updater_version=str(d.get("min_updater_version", "1.0.0")),
            config_schema=int(d.get("config_schema", 1)),
            database_schema=int(d.get("database_schema", 1)),
            published_utc=str(d.get("published_utc", "")),
        )


@dataclass
class CurrentVersion:
    """The current.json file at the install root."""

    version: str
    installed_utc: str = ""
    previous_version: str = ""
    updater_version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "installed_utc": self.installed_utc,
            "previous_version": self.previous_version,
            "updater_version": self.updater_version,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CurrentVersion":
        return cls(
            version=str(d["version"]),
            installed_utc=str(d.get("installed_utc", "")),
            previous_version=str(d.get("previous_version", "")),
            updater_version=str(d.get("updater_version", "1.0.0")),
        )


def _windows_pid_exists(pid: int) -> bool:
    """Windows-only side-effect-free process-existence probe."""
    import ctypes
    from ctypes import wintypes

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    ERROR_ACCESS_DENIED = 5

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return ctypes.get_last_error() == ERROR_ACCESS_DENIED


class UpdateLock:
    """Cross-process advisory lock to prevent two updaters running at once."""

    LOCK_NAME = "update.lock"

    def __init__(self, root: Path):
        self.root = root
        self.path = root / ".update_state" / self.LOCK_NAME
        self._acquired = False

    def acquire(self) -> bool:
        if self._acquired:
            return True
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                pid = int(self.path.read_text(encoding="utf-8").strip())
                if self._is_process_alive(pid):
                    return False
            except (ValueError, OSError):
                pass
        self.path.write_text(str(os.getpid()), encoding="utf-8")
        self._acquired = True
        return True

    def release(self) -> None:
        if self._acquired:
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass
            self._acquired = False

    @staticmethod
    def _is_process_alive(pid: int) -> bool:
        if pid < 1 or pid > 4194304:
            return False
        if os.name == "nt":
            return _windows_pid_exists(pid)
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except (OSError, OverflowError):
            return False

    def __enter__(self) -> "UpdateLock":
        if not self.acquire():
            raise RuntimeError("another updater is already running")
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


@dataclass
class UpdateResult:
    """Outcome of an update attempt — always serialisable, never throws."""

    ok: bool = False
    stage: str = ""
    version: str = ""
    rolled_back: bool = False
    message: str = ""
    log_lines: list[str] = field(default_factory=list)

    def mark(self, stage: str, msg: str = "") -> None:
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.log_lines.append(f"[{ts}] {stage}: {msg}")


def wait_for_startup_ok_marker(
    version_dir: Path,
    timeout_sec: int,
    marker_name: str = ".startup-ok",
) -> bool:
    """Wait for the launched version to drop a .startup-ok file."""
    deadline = time.monotonic() + timeout_sec
    marker = version_dir / marker_name
    while time.monotonic() < deadline:
        if marker.exists():
            return True
        time.sleep(0.5)
    return False
