"""Filesystem scaffolder for modular application and extra packages.

Pure non-interactive logic separated from TUI wizards (SRP) so package creation
and catalog discovery can be unit-tested in isolation without terminal I/O.
"""

import json
import os
import shutil
from typing import Dict, List, Optional, Tuple

# Ordered category definitions exposed in interactive wizards
CATEGORIES: List[Tuple[str, str]] = [
    ("ux_ui", "UX/UI & Terminal Customization"),
    ("ides", "IDEs & Code Editors"),
    ("frameworks", "Languages, SDKs & Frameworks"),
    ("herramientas", "Developer Tools & DevOps"),
    ("vms", "Virtualization & Subsystems (WSL/VMware)"),
    ("agil", "Productivity & Agile Management"),
    ("navegadores", "Web Browsers"),
    ("utilidades", "System Tools & Utilities"),
    ("juegos", "Games, Launchers & Emulators"),
]

# Suggested default installation phase priority per category
DEFAULT_CATEGORY_PRIORITIES: Dict[str, int] = {
    "ux_ui": 0,
    "frameworks": 1,
    "herramientas": 2,
    "ides": 2,
    "vms": 2,
    "agil": 3,
    "navegadores": 3,
    "utilidades": 3,
    "juegos": 3,
}


def get_existing_apps(apps_base_dir: str) -> List[Dict]:
    """Scan apps_base_dir and return metadata summaries for all registered manifests."""
    discovered: List[Dict] = []
    if not os.path.exists(apps_base_dir):
        return discovered

    # Walk the catalog directory tree and collect valid manifest summaries
    for root, _dirs, files in os.walk(apps_base_dir):
        if "manifest.json" not in files:
            continue
        manifest_path = os.path.join(root, "manifest.json")
        # Ignore malformed manifests so one broken entry cannot break discovery
        try:
            with open(manifest_path, "r", encoding="utf-8") as handle:
                manifest = json.load(handle)
                discovered.append(
                    {
                        "id": manifest.get("id"),
                        "name": manifest.get("name"),
                        "category": manifest.get("category"),
                        "folder_path": root,
                    }
                )
        except (OSError, json.JSONDecodeError):
            continue
    return discovered


def _build_manifest_dict(
    app_id: str,
    name: str,
    category: str,
    install_type: str,
    resolved_pkg_id: Optional[str],
    resolved_args: Optional[str],
    check_command: Optional[str],
    check_paths: Optional[List[str]],
    priority: int,
    depends_on: Optional[List[str]],
    target_location: str,
    min_ram_gb: float,
    min_disk_gb: float,
    has_direct_config: bool,
    config_files: Optional[List[Dict]],
    config_commands: Optional[List[str]],
    environment_vars: Optional[Dict[str, str]],
    is_extra: bool,
    parent_app_id: Optional[str],
) -> Dict:
    """Assemble the normalized manifest.json dictionary for an app or extra."""
    # Script/manual apps omit package_id and check_command by design
    is_script_like = install_type in ("script", "none", "manual")
    raw_install = {
        "type": install_type,
        "package_id": None if is_script_like else resolved_pkg_id,
        "args": resolved_args,
        "check_command": check_command or (None if is_script_like else app_id),
        "check_paths": check_paths or [],
        "target_drive_supported": True,
        "refresh_env_after": priority <= 1,
    }
    # Strip optional None keys and empty check_paths to keep manifests compact
    install_block = {
        key: val
        for key, val in raw_install.items()
        if val is not None and (val != [] if key == "check_paths" else True)
    }

    manifest: Dict = {
        "id": app_id,
        "name": name,
        "category": category,
        "priority": priority,
        "target_location": target_location,
        "depends_on": list(depends_on or []),
        "install": install_block,
        "requirements": {
            "MinRAM_GB": min_ram_gb,
            "MinDisk_GB": min_disk_gb,
            "RequireAdmin": False,
        },
        "config": {
            "has_direct_config": has_direct_config,
            "files": config_files or [],
            "commands": config_commands or [],
            "environment_vars": environment_vars or {},
        },
    }
    if is_extra and parent_app_id:
        manifest["parent_app"] = parent_app_id
    return manifest


def create_app_package(
    app_id: str,
    name: str,
    category: str,
    install_type: str = "winget",
    package_id: Optional[str] = None,
    winget_id: Optional[str] = None,
    choco_id: Optional[str] = None,
    scoop_id: Optional[str] = None,
    local_installer: Optional[str] = None,
    args: Optional[str] = None,
    silent_args: Optional[str] = None,
    check_command: Optional[str] = None,
    check_paths: Optional[List[str]] = None,
    priority: int = 3,
    depends_on: Optional[List[str]] = None,
    target_location: str = "apps",
    min_ram_gb: float = 2.0,
    min_disk_gb: float = 0.5,
    has_direct_config: bool = False,
    config_files: Optional[List[Dict]] = None,
    config_commands: Optional[List[str]] = None,
    environment_vars: Optional[Dict[str, str]] = None,
    files_to_copy: Optional[Dict[str, str]] = None,
    imported_files_map: Optional[Dict[str, str]] = None,
    apps_base_dir: Optional[str] = None,
    is_extra: bool = False,
    parent_app_id: Optional[str] = None,
) -> str:
    """Scaffold a modular app or extra directory with manifest.json, files/, and hooks."""
    if apps_base_dir is None:
        apps_base_dir = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "apps")
        )

    # Extras live strictly 1 level below their parent app's extras/ folder
    if is_extra and parent_app_id:
        app_dir = os.path.join(apps_base_dir, category, parent_app_id, "extras", app_id)
    else:
        app_dir = os.path.join(apps_base_dir, category, app_id)

    files_dir = os.path.join(app_dir, "files")
    os.makedirs(files_dir, exist_ok=True)

    resolved_pkg_id = package_id or winget_id or choco_id or scoop_id or local_installer
    resolved_args = args or silent_args
    manifest = _build_manifest_dict(
        app_id, name, category, install_type, resolved_pkg_id, resolved_args,
        check_command, check_paths, priority, depends_on, target_location,
        min_ram_gb, min_disk_gb, has_direct_config, config_files, config_commands,
        environment_vars, is_extra, parent_app_id,
    )

    # Persist manifest.json as UTF-8 without BOM
    with open(os.path.join(app_dir, "manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)

    # Write inline file contents into files/
    for file_name, file_content in (files_to_copy or {}).items():
        with open(os.path.join(files_dir, file_name), "w", encoding="utf-8") as handle:
            handle.write(file_content)

    # Copy any imported host files into files/
    for src_path, target_filename in (imported_files_map or {}).items():
        if os.path.exists(src_path):
            shutil.copy2(src_path, os.path.join(files_dir, target_filename))

    # Generate a starter configure.ps1 hook when direct commands are declared
    if has_direct_config and config_commands:
        lines = [
            'param([string]$SourceFilesDir, [PSCustomObject]$TargetPaths)',
            f'Write-Host "Running direct configuration for {name}..." -ForegroundColor Cyan',
        ]
        for cmd in config_commands:
            lines.append(f'Write-Host "Executing command: {cmd}" -ForegroundColor Yellow')
            lines.append(cmd)
        lines.append(f'Write-Host "Configuration for {name} completed." -ForegroundColor Green')
        with open(os.path.join(app_dir, "configure.ps1"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")

    return app_dir
