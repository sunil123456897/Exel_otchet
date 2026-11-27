"""Stage 4 / MR-0401..0406 — atomic versioned updater (offline-first)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path
from typing import Callable

from core.shared.updater_installer import (
    PRESERVED_DATA_FILES as PRESERVED_DATA_FILES,
    backup_state,
    extract_archive,
    preserve_local_data,
    rollback_current_version,
    run_self_check,
    unwrap_archive,
    write_current_json,
)
from core.shared.updater_manifest import (
    CurrentVersion as CurrentVersion,
    UpdateLock as UpdateLock,
    UpdateResult as UpdateResult,
    VersionManifest as VersionManifest,
    wait_for_startup_ok_marker as wait_for_startup_ok_marker,
)


class Updater:
    """Coordinates the staged atomic update."""

    _PRESERVED_DATA_FILES = PRESERVED_DATA_FILES

    def __init__(
        self,
        install_root: Path,
        python_exe: str,
        fetch_fn: Callable[[VersionManifest, Path], Path] | None = None,
    ):
        self.root = Path(install_root)
        self.python_exe = python_exe
        self.fetch_fn = fetch_fn or self._default_fetch
        self.versions_dir = self.root / "versions"
        self.data_dir = self.root / "data"
        self.backups_dir = self.root / "backups"
        self.logs_dir = self.root / "logs"
        self.current_json = self.root / "current.json"

    @staticmethod
    def sha256_of(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def check_archive_path_safety(zip_path: Path) -> list[str]:
        bad: list[str] = []
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for name in zf.namelist():
                    norm = name.replace("\\", "/")
                    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
                        bad.append(name)
                    parts = norm.split("/")
                    if ".." in parts:
                        bad.append(name)
                    info = zf.getinfo(name)
                    if (info.external_attr >> 16) & 0o170000 == 0o120000:
                        bad.append(name + " (symlink)")
        except zipfile.BadZipFile:
            bad.append("(bad zip)")
        return bad

    def _default_fetch(self, manifest: VersionManifest, dest_dir: Path) -> Path:
        raise NotImplementedError("production fetcher not wired; tests inject a local stub")

    def current_version(self) -> CurrentVersion | None:
        if not self.current_json.exists():
            return None
        try:
            return CurrentVersion.from_dict(
                json.loads(self.current_json.read_text(encoding="utf-8"))
            )
        except (json.JSONDecodeError, KeyError):
            return None

    def _verify_archive(self, archive_path: Path, manifest: VersionManifest, result: UpdateResult) -> None:
        actual_size = archive_path.stat().st_size
        if actual_size != manifest.size:
            raise RuntimeError(f"size mismatch: {actual_size} != {manifest.size}")
        actual_sha = self.sha256_of(archive_path)
        if actual_sha != manifest.sha256:
            raise RuntimeError(
                f"sha256 mismatch: {actual_sha[:12]}… != {manifest.sha256[:12]}…"
            )
        bad = self.check_archive_path_safety(archive_path)
        if bad:
            raise RuntimeError(f"unsafe archive members: {bad[:3]}")
        with zipfile.ZipFile(archive_path) as zf:
            corrupt_member = zf.testzip()
        if corrupt_member is not None:
            raise RuntimeError(
                f"corrupt archive (bad CRC in {corrupt_member}) — "
                "the download was likely interrupted; re-run the update"
            )
        result.mark("L0", "size+sha+path+zip-integrity OK")

    def _extract(self, archive_path: Path, dest: Path) -> None:
        extract_archive(archive_path, dest)

    def _unwrap_archive(self, staging: Path) -> None:
        unwrap_archive(staging)

    def _run_self_check(self, staging: Path, result: UpdateResult) -> None:
        run_self_check(staging, result, self.python_exe)

    def _backup_state(self, result: UpdateResult) -> None:
        backup_state(self.backups_dir, self.current_json, self.data_dir, result)

    def _preserve_local_data(self, staging: Path, result: UpdateResult) -> None:
        preserve_local_data(self.root, self.versions_dir, staging, self.current_version(), result)

    def _write_current_json(self, version: str) -> None:
        write_current_json(self.current_json, version)

    def _rollback(self, result: UpdateResult) -> None:
        rollback_current_version(self.current_json, self.current_version(), result)

    def _stage_archive(self, archive_path: Path, manifest: VersionManifest, result: UpdateResult) -> Path:
        staging = self.versions_dir / f"{manifest.version}.staging"
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        self._extract(archive_path, staging)
        self._unwrap_archive(staging)
        result.mark("staging", str(staging))
        return staging

    def update(
        self,
        manifest: VersionManifest,
        *,
        max_startup_wait_sec: int = 30,
        min_free_space_mb: int = 500,
        launch_fn: Callable[[Path], None] | None = None,
        wait_for_startup_ok_fn: Callable[[Path, int], bool] | None = None,
    ) -> UpdateResult:
        result = UpdateResult(version=manifest.version)
        self.versions_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

        lock = UpdateLock(self.root)
        if not lock.acquire():
            result.ok = False
            result.stage = "lock"
            result.message = "another updater is already running"
            return result
        result.mark("lock", "acquired")

        try:
            free_mb = self._free_space_mb(self.root)
            if free_mb < min_free_space_mb:
                raise RuntimeError(
                    f"insufficient free space: {free_mb}MB < {min_free_space_mb}MB"
                )
            result.mark("preflight", f"free_space={free_mb}MB")

            archive_path = self.fetch_fn(manifest, self.root / ".update_state")
            result.mark("fetch", str(archive_path))

            self._verify_archive(archive_path, manifest, result)
            staging = self._stage_archive(archive_path, manifest, result)

            self._run_self_check(staging, result)
            self._backup_state(result)
            self._preserve_local_data(staging, result)

            final = self.versions_dir / manifest.version
            if final.exists():
                backup_name = f"{manifest.version}.prev"
                shutil.move(str(final), str(self.versions_dir / backup_name))
            os.replace(staging, final)
            result.mark("switch", f"renamed {staging.name} → {final.name}")

            self._write_current_json(manifest.version)
            result.mark("current.json", f"now points at {manifest.version}")

            if launch_fn is not None:
                launch_fn(final)
                if wait_for_startup_ok_fn is not None:
                    ok = wait_for_startup_ok_fn(final, max_startup_wait_sec)
                    if not ok:
                        result.mark("startup-ok", "TIMEOUT — rolling back")
                        self._rollback(result)
                        return result
                    result.mark("startup-ok", "received within timeout")

            result.ok = True
            result.stage = "complete"
            result.message = f"updated to {manifest.version}"
            return result

        except Exception as e:
            result.ok = False
            result.stage = result.stage or "unknown"
            result.message = f"{type(e).__name__}: {e}"
            result.mark("error", result.message)
            self._rollback(result)
            return result
        finally:
            lock.release()

    @staticmethod
    def _free_space_mb(path: Path) -> int:
        try:
            usage = shutil.disk_usage(str(path))
            return usage.free // (1024 * 1024)
        except OSError:
            return 1 << 30
