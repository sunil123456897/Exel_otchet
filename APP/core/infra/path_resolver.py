import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from core.infra.utils import path_exists_with_timeout

logger = logging.getLogger(__name__)


def _normalize_path_parts(path_str: str) -> List[str]:
    return [part for part in path_str.replace("\\", "/").split("/") if part not in ("", ".", "..")]


def _resolve_reports_alias(path_str: str, config_controller: Any) -> Optional[Path]:
    if not (config_controller and hasattr(config_controller, "get_paths")):
        return None

    parts = _normalize_path_parts(path_str)
    if not parts or parts[0].lower() != "reports" or len(parts) < 3:
        return None

    get_paths = config_controller.get_paths
    if not callable(get_paths):
        return None

    try:
        paths_cfg = get_paths() or {}
    except Exception:
        return None

    roots_raw = paths_cfg.get("source_roots") or paths_cfg.get("source_root") or []
    if isinstance(roots_raw, (str, Path)):
        roots = [Path(str(roots_raw))]
    else:
        roots = [Path(str(root)) for root in roots_raw]

    curator_root_name = parts[1]
    suffix_parts = parts[2:]

    for root in roots:
        root_parts = _normalize_path_parts(str(root))
        if not root_parts:
            continue
        if root_parts[-1].lower() != curator_root_name.lower():
            continue
        candidate = Path(root, *suffix_parts)
        if path_exists_with_timeout(candidate):
            return candidate

    return None


def _path_suffix_candidates(path_str: str) -> List[str]:
    norm = path_str.replace("\\", "/").lower().strip()
    if not norm:
        return []

    candidates = [norm]
    reports_marker = "/reports/"
    idx = norm.find(reports_marker)
    if idx != -1:
        candidates.append(norm[idx + len(reports_marker) :])

    parts = [part for part in norm.split("/") if part not in ("", ".", "..")]
    if parts:
        candidates.append("/".join(parts))
    if len(parts) >= 2:
        candidates.append("/".join(parts[-2:]))
    if parts:
        candidates.append(parts[-1])

    deduped = []
    seen = set()
    for candidate in candidates:
        if candidate and candidate not in seen:
            deduped.append(candidate)
            seen.add(candidate)
    return deduped


def _resolve_with_config_controller(path_str: str, config_controller: Any) -> Path:
    p_abs = Path(path_str)
    if not (config_controller and hasattr(config_controller, "resolve_path")):
        return p_abs

    reports_alias = _resolve_reports_alias(path_str, config_controller)
    if reports_alias is not None:
        return reports_alias

    resolver = config_controller.resolve_path
    if not callable(resolver):
        return p_abs

    try:
        candidate = resolver(path_str)
    except (TypeError, OSError) as e:
        logger.debug("resolve_path failed, using original path value: %s", e)
        return p_abs

    if isinstance(candidate, (str, Path)):
        return Path(candidate)
    return p_abs


def _find_discovered_meta(
    path_str: str,
    discovered_files: List[Dict[str, Any]],
    file_id: Any = None,
    file_hash: Any = None,
) -> Optional[Dict[str, Any]]:
    suffixes = _path_suffix_candidates(path_str)
    for df in discovered_files:
        df_norm = df["path"].replace("\\", "/").lower()
        if any(df_norm.endswith(suffix) for suffix in suffixes):
            return df

    if not (file_id or file_hash):
        return None

    for df in discovered_files:
        if file_id and df.get("id") == file_id:
            return df
        if file_hash and df.get("fp") and df.get("fp") == file_hash:
            return df
    return None


def _build_meta(path_value: str, file_id: Any = None, file_hash: Any = None) -> Dict[str, Any]:
    meta: Dict[str, Any] = {"path": path_value}
    if file_id is not None:
        meta["id"] = file_id
    if file_hash is not None:
        meta["fp"] = file_hash
    return meta


def _resolve_relative_from_config(p_abs: Path, config_controller: Any) -> Path:
    if p_abs.is_absolute():
        return p_abs
    if not (config_controller and hasattr(config_controller, "config_path")):
        return p_abs
    return (Path(config_controller.config_path).parent / p_abs).resolve()


def resolve_employee_path(
    path_str: str,
    file_id: Any = None,
    file_hash: Any = None,
    discovered_files: Optional[List[Dict[str, Any]]] = None,
    config_controller: Any = None,
) -> tuple[str, Optional[Dict[str, Any]], bool]:
    """Резолвит путь к файлу сотрудника с обнаружением переименований.

    Returns:
        (resolved_path_str, updated_meta, rename_detected)
    """
    discovered_files = discovered_files or []
    p_abs = _resolve_with_config_controller(path_str, config_controller)
    found_meta = _find_discovered_meta(path_str, discovered_files, file_id, file_hash)
    if found_meta:
        return found_meta["path"], found_meta, True

    if p_abs.is_absolute() and path_exists_with_timeout(p_abs):
        return str(p_abs), _build_meta(str(p_abs), file_id, file_hash), False

    alt_p = _resolve_relative_from_config(p_abs, config_controller)
    if path_exists_with_timeout(alt_p):
        p_abs = alt_p

    if path_exists_with_timeout(p_abs):
        return str(p_abs), _build_meta(str(p_abs), file_id, file_hash), False

    return path_str, None, False


def _pick_newer_report(candidate: Path, existing: Optional[Path]) -> Path:
    if existing is None or candidate.stat().st_mtime > existing.stat().st_mtime:
        return candidate
    return existing


def _classify_report_kind(name_lower: str) -> Optional[str]:
    if "master" in name_lower or "сводный" in name_lower:
        return "master"
    if "рсч" in name_lower or "rsch" in name_lower:
        return "rsch"
    return None


def find_suggested_reconciliation_files(
    search_dirs: Iterable[Path],
) -> tuple[Optional[Path], Optional[Path]]:
    """Find the most recently generated Master and RSCH reports across search directories."""
    master_candidate: Optional[Path] = None
    rsch_candidate: Optional[Path] = None

    for d in search_dirs:
        if not path_exists_with_timeout(d):
            continue
        try:
            for f in d.glob("*.xlsx"):
                if f.name.startswith("~$"):
                    continue
                kind = _classify_report_kind(f.name.lower())
                if kind == "master":
                    master_candidate = _pick_newer_report(f, master_candidate)
                elif kind == "rsch":
                    rsch_candidate = _pick_newer_report(f, rsch_candidate)
        except Exception as e:
            logger.debug("Error scanning directory %s: %s", d, e)

    return master_candidate, rsch_candidate
