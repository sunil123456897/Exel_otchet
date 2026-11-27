from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from core.shared.updater_manifest import CurrentVersion, UpdateResult

PRESERVED_DATA_FILES = (
    "config.yaml",
    "employees.yaml",
    "cache.db",
    "cache.db-wal",
    "cache.db-shm",
    "runtime_state.json",
)


def extract_archive(archive_path: Path, dest: Path) -> None:
    import zipfile

    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "r") as zf:
        zf.extractall(dest)


def unwrap_archive(staging: Path) -> None:
    """Strip wrapper <repo>-<branch>/ folder if present in GitHub zipball."""
    if (staging / "APP" / "main.py").is_file():
        return
    entries = [e for e in staging.iterdir() if e.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        wrapper = entries[0]
        if (wrapper / "APP" / "main.py").is_file():
            for child in wrapper.iterdir():
                shutil.move(str(child), str(staging / child.name))
            try:
                wrapper.rmdir()
            except OSError:
                pass


def run_self_check(staging: Path, result: UpdateResult, python_exe: str) -> None:
    """L1 + L2 self-check on the staged version."""
    if not (staging / "APP" / "main.py").is_file():
        raise RuntimeError(
            "L1: staging lacks canonical APP/main.py "
            "(archive has an unstripped wrapper directory or wrong layout)"
        )
    result.mark("L1", "canonical APP/main.py present")

    l2_ok, l2_detail = run_l2_smoke(staging, python_exe)
    if not l2_ok:
        raise RuntimeError(f"L2 smoke failed: {l2_detail}")
    result.mark("L2", f"smoke OK ({l2_detail})")


def run_l2_smoke(staging: Path, python_exe: str) -> tuple[bool, str]:
    """Run a tiny financial-rules smoke in a subprocess against staging."""
    app_dir = staging / "APP" if (staging / "APP").is_dir() else staging
    if not (app_dir / "core" / "domain" / "logic_service.py").is_file():
        return True, "no logic_service.py in staging; skipped"

    script = (
        "import sys\n"
        f"sys.path.insert(0, r'{app_dir}')\n"
        "from decimal import Decimal\n"
        "from core.domain.logic_service import LogicService\n"
        "class _S:\n"
        "    def get_consolidated_data(self, s): return []\n"
        "    def get_template_errors(self, s): return []\n"
        "logic = LogicService(_S(), config={'logic': {}})\n"
        "rows = [{'customer':'A','contractor':'B',\n"
        "  'amount':Decimal('100.00'),'total':Decimal('100.00'),\n"
        "  'commission':Decimal('0'),'filters':''}]\n"
        "out = logic.apply_financial_rules(rows)\n"
        "assert out, 'no output rows'\n"
        "r0 = out[0]\n"
        "inc = r0.get('сумма платежа ПРИХОД', Decimal('0'))\n"
        "assert isinstance(inc, Decimal), f'inc is {type(inc).__name__}'\n"
        "assert inc == Decimal('100.00'), f'inc={inc}'\n"
        "print('SMOKE_OK')\n"
    )
    try:
        proc = subprocess.run(
            [python_exe, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"subprocess error: {e}"
    if proc.returncode != 0:
        return False, f"rc={proc.returncode}, stderr={proc.stderr.strip()[:200]}"
    if "SMOKE_OK" not in proc.stdout:
        return False, f"no SMOKE_OK marker; stdout={proc.stdout.strip()[:200]}"
    return True, "apply_financial_rules produced correct Decimal output"


def backup_state(backups_dir: Path, current_json: Path, data_dir: Path, result: UpdateResult) -> None:
    """Copy current.json + data/ to backups/ with a timestamp."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bk = backups_dir / f"pre-update-{ts}"
    bk.mkdir(parents=True, exist_ok=True)
    if current_json.exists():
        shutil.copy2(current_json, bk / "current.json")
    if data_dir.exists():
        shutil.copytree(data_dir, bk / "data", dirs_exist_ok=True)
    result.mark("backup", str(bk))


def get_current_app_dir(
    root: Path,
    versions_dir: Path,
    current_ver: Optional[CurrentVersion],
) -> Path:
    if current_ver is not None:
        candidate = versions_dir / current_ver.version / "APP"
        if candidate.is_dir():
            return candidate
    return root / "APP"


def preserve_local_data(
    root: Path,
    versions_dir: Path,
    staging: Path,
    current_ver: Optional[CurrentVersion],
    result: UpdateResult,
) -> None:
    dst_app = staging / "APP"
    if not dst_app.is_dir():
        return
    src_app = get_current_app_dir(root, versions_dir, current_ver)
    carried: list[str] = []
    for name in PRESERVED_DATA_FILES:
        src = src_app / name
        if not src.exists():
            continue
        try:
            shutil.copy2(src, dst_app / name)
            carried.append(name)
        except OSError as e:
            result.mark("preserve-data", f"WARN: could not copy {name}: {e}")
    if carried:
        result.mark("preserve-data", f"carried over {', '.join(carried)}")


def write_current_json(current_json: Path, version: str) -> None:
    prev = ""
    if current_json.exists():
        try:
            prev = CurrentVersion.from_dict(
                json.loads(current_json.read_text(encoding="utf-8"))
            ).version
        except (json.JSONDecodeError, KeyError):
            pass
    new = CurrentVersion(
        version=version,
        installed_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        previous_version=prev,
    )
    tmp = current_json.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(new.to_dict(), indent=2), encoding="utf-8")
    os.replace(tmp, current_json)


def rollback_current_version(
    current_json: Path,
    current_ver: Optional[CurrentVersion],
    result: UpdateResult,
) -> None:
    if current_ver is None or current_ver.previous_version == "":
        result.rolled_back = False
        result.mark("rollback", "no previous version to restore")
        return
    new = CurrentVersion(
        version=current_ver.previous_version,
        installed_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        previous_version="",
    )
    tmp = current_json.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(new.to_dict(), indent=2), encoding="utf-8")
    os.replace(tmp, current_json)
    result.rolled_back = True
    result.mark("rollback", f"restored pointer to {current_ver.previous_version}")
