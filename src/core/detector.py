"""Application presence detection across PATH, filesystem, Windows Registry, and Winget.

Separated from installer.py to enforce Single Responsibility (SRP): this module
answers only whether an application is already installed on the host machine.
"""

import os
import shutil
import subprocess
import winreg
from typing import Dict, List, Optional

from src.core.paths import resolve_path_vars

# Maximum seconds to wait when probing Winget's installed package list
WINGET_LIST_TIMEOUT_SEC = 12


def check_registry_uninstall(app_name: str, winget_id: Optional[str] = None) -> bool:
    """Check Windows Uninstall registry hives for a matching display name or ID."""
    if not app_name and not winget_id:
        return False

    registry_paths = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    target_name = app_name.strip().lower() if app_name else ""
    target_winget = winget_id.strip().lower() if winget_id else ""

    for hkey, subkey_path in registry_paths:
        try:
            with winreg.OpenKey(hkey, subkey_path) as key:
                num_subkeys = winreg.QueryInfoKey(key)[0]
                for idx in range(num_subkeys):
                    if _subkey_matches(key, idx, target_name, target_winget):
                        return True
        except OSError:
            continue

    return False


def _subkey_matches(key, index: int, target_name: str, target_winget: str) -> bool:
    """Return True when a single Uninstall registry subkey matches target_name or ID."""
    try:
        subkey_name = winreg.EnumKey(key, index)
        # 1. Direct match against the subkey identifier
        if target_winget and subkey_name.lower() == target_winget:
            return True

        with winreg.OpenKey(key, subkey_name) as subkey:
            display_name, _ = winreg.QueryValueEx(subkey, "DisplayName")
            if not display_name:
                return False
            d_lower = str(display_name).strip().lower()

            # 2. Exact display name or version-suffixed prefix match
            if target_name:
                if d_lower == target_name:
                    return True
                if len(target_name) >= 5 and (
                    d_lower.startswith(f"{target_name} ")
                    or d_lower.startswith(f"{target_name} -")
                ):
                    return True
            if target_winget and len(target_winget) >= 6 and target_winget in d_lower:
                return True
    except (OSError, ValueError):
        return False
    return False


def check_standard_paths(
    check_command: Optional[str] = None,
    check_paths: Optional[List[str]] = None,
    app_id: Optional[str] = None,
) -> bool:
    """Check whether an app exists via PATH, explicit check_paths, or standard roots."""
    _ = app_id

    # 1. Fast check for executable availability on PATH
    if check_command and shutil.which(check_command):
        return True

    # 2. Explicit filesystem probes declared in manifest.json
    for raw_path in check_paths or []:
        resolved = resolve_path_vars(raw_path)
        if resolved and os.path.exists(resolved):
            return True

    # 3. Generic search for <check_command>.exe inside standard Windows install folders
    if not check_command:
        return False

    cmd_clean = check_command.strip()
    exe_name = cmd_clean if cmd_clean.lower().endswith(".exe") else f"{cmd_clean}.exe"
    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    local_app_data = os.environ.get("LOCALAPPDATA", os.path.join(user_profile, "AppData", "Local"))
    standard_roots = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.path.join(local_app_data, "Programs"),
        local_app_data,
    ]

    for root in standard_roots:
        if not root or not os.path.exists(root):
            continue
        if os.path.exists(os.path.join(root, exe_name)):
            return True
        try:
            for entry in os.listdir(root):
                sub_dir = os.path.join(root, entry)
                if os.path.isdir(sub_dir) and os.path.exists(os.path.join(sub_dir, exe_name)):
                    return True
        except OSError:
            continue

    return False


def check_winget_list(winget_id: str) -> bool:
    """Return True if Winget reports winget_id as currently installed."""
    if not winget_id or not shutil.which("winget"):
        return False

    try:
        cmd = ["winget", "list", "--id", winget_id, "--exact", "--accept-source-agreements"]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=WINGET_LIST_TIMEOUT_SEC,
            encoding="utf-8",
            errors="ignore",
        )
        return res.returncode == 0 and winget_id.lower() in (res.stdout or "").lower()
    except (OSError, subprocess.SubprocessError):
        return False


def is_app_installed_advanced(manifest: Dict) -> bool:
    """Evaluate all detection layers to determine if an application is installed."""
    app_id = manifest.get("id", "")
    app_name = manifest.get("name", "")
    install_meta = manifest.get("install", {})
    install_type = install_meta.get("type", "winget").lower()

    # Script/manual entries have no static binary check
    if install_type in ("script", "none", "manual"):
        return False

    package_id = (
        install_meta.get("package_id")
        or install_meta.get("winget_id")
        or install_meta.get("choco_id")
        or install_meta.get("scoop_id")
        or install_meta.get("local_installer")
        or manifest.get("winget_id")
    )
    check_command = install_meta.get("check_command") or manifest.get("check_command")
    check_paths = list(install_meta.get("check_paths", []))
    if install_meta.get("check_path"):
        check_paths.append(install_meta["check_path"])

    if check_standard_paths(check_command=check_command, check_paths=check_paths, app_id=app_id):
        return True
    if check_registry_uninstall(app_name, package_id):
        return True
    if install_type == "winget" and package_id and check_winget_list(package_id):
        return True

    return False
