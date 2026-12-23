"""Host system diagnostics and application catalog discovery utilities.

Uses native Win32 GlobalMemoryStatusEx (replacing deprecated wmic) to report
accurate RAM metrics without spawning subprocesses, and discovers modular apps
and their 1-level extras under apps/.
"""

import ctypes
import json
import os
import platform
import shutil
from typing import Dict, List, Optional, Tuple

from src.core.logger import Logger, get_logger

VALID_CATEGORIES = {
    "ux_ui",
    "ides",
    "frameworks",
    "herramientas",
    "vms",
    "agil",
    "navegadores",
    "utilidades",
    "juegos",
}


class _MemoryStatusEx(ctypes.Structure):
    """Win32 MEMORYSTATUSEX structure for kernel32.GlobalMemoryStatusEx."""

    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _query_system_memory_gb() -> Tuple[str, str]:
    """Query total and available physical RAM in GB via Win32 GlobalMemoryStatusEx."""
    try:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            total_gb = round(status.ullTotalPhys / (1024**3), 2)
            avail_gb = round(status.ullAvailPhys / (1024**3), 2)
            return f"{total_gb}", f"{avail_gb}"
    except (AttributeError, OSError):
        # Non-Windows hosts or restricted environments report N/A honestly
        pass
    return "N/A", "N/A"


def get_system_diagnostics(drives_map: Optional[Dict[str, str]] = None) -> Dict:
    """Collect OS, CPU, RAM, target drive free space, and admin privilege status."""
    # Query Windows admin privilege token via shell32.IsUserAnAdmin
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin() != 0)
    except (AttributeError, OSError):
        is_admin = False

    # Collect OS release, build string, and CPU identifier
    os_name = f"{platform.system()} {platform.release()}"
    os_ver = platform.version()
    cpu_name = platform.processor() or "AMD64 / x86_64 Processor"

    resolved_drives = drives_map or {"apps": "C:"}
    target_drive = resolved_drives.get("apps", "C:")
    drive_letter = f"{target_drive[0].upper()}:"

    # Compute available disk space on the primary applications volume
    free_disk_gb = 0.0
    try:
        _total, _used, free = shutil.disk_usage(f"{drive_letter}\\")
        free_disk_gb = round(free / (1024**3), 2)
    except OSError:
        free_disk_gb = 0.0

    ram_total_gb, ram_free_gb = _query_system_memory_gb()

    return {
        "OSName": os_name,
        "OSVersion": os_ver,
        "CPUName": cpu_name,
        "TotalRAM_GB": ram_total_gb,
        "FreeRAM_GB": ram_free_gb,
        "TargetDrive": drive_letter,
        "DrivesMap": resolved_drives,
        "FreeDiskSpaceGB": free_disk_gb,
        "IsAdmin": is_admin,
    }


def _discover_extras(app_dir: str, app_id: str, log: Logger) -> List[Dict]:
    """Discover 1-level modular extras inside an application's extras/ folder."""
    extras: List[Dict] = []
    extras_dir = os.path.join(app_dir, "extras")
    if not (os.path.exists(extras_dir) and os.path.isdir(extras_dir)):
        return extras

    for extra_name in sorted(os.listdir(extras_dir)):
        extra_folder = os.path.join(extras_dir, extra_name)
        manifest_path = os.path.join(extra_folder, "manifest.json")
        if not (os.path.isdir(extra_folder) and os.path.exists(manifest_path)):
            continue
        try:
            with open(manifest_path, "r", encoding="utf-8") as handle:
                extra_manifest = json.load(handle)
            extras.append(
                {
                    "folder_path": extra_folder,
                    "manifest": extra_manifest,
                    "parent_app_id": app_id,
                    "is_extra": True,
                }
            )
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("Failed to parse extra manifest", path=manifest_path, error=str(exc))
    return extras


def discover_applications(
    script_root: str,
    log: Optional[Logger] = None,
) -> List[Dict]:
    """Scan apps/<category>/<app>/ for manifests and attach their nested extras."""
    active_logger = log or get_logger()
    apps_base_dir = os.path.abspath(os.path.join(script_root, "..", "apps"))
    discovered: List[Dict] = []
    if not os.path.exists(apps_base_dir):
        return discovered

    # Walk valid category folders and load each app manifest + nested extras
    for cat in os.listdir(apps_base_dir):
        cat_dir = os.path.join(apps_base_dir, cat)
        if not os.path.isdir(cat_dir) or cat not in VALID_CATEGORIES:
            continue
        for app in os.listdir(cat_dir):
            app_dir = os.path.join(cat_dir, app)
            manifest_path = os.path.join(app_dir, "manifest.json")
            if not (os.path.isdir(app_dir) and os.path.exists(manifest_path)):
                continue
            try:
                with open(manifest_path, "r", encoding="utf-8") as handle:
                    manifest = json.load(handle)
                app_id = manifest.get("id", app)
                extras = _discover_extras(app_dir, app_id, active_logger)
                discovered.append(
                    {
                        "folder_path": app_dir,
                        "manifest": manifest,
                        "extras": extras,
                        "is_extra": False,
                    }
                )
            except (OSError, json.JSONDecodeError) as exc:
                active_logger.warning("Failed to parse app manifest", path=manifest_path, error=str(exc))

    # Sort alphabetically by display name for deterministic TUI presentation
    discovered.sort(key=lambda item: item["manifest"].get("name", "").lower())
    return discovered


def flatten_all_catalog_items(discovered: List[Dict]) -> List[Dict]:
    """Flatten parent applications and their nested extras into a single list."""
    flat: List[Dict] = []
    for item in discovered:
        flat.append(item)
        for extra in item.get("extras", []):
            flat.append(extra)
    return flat
