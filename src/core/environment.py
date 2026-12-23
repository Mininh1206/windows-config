"""Windows environment variable and PATH refresher.

Reloads Machine and User environment keys from the Windows Registry into the
current Python process so newly installed package managers and runtimes become
immediately discoverable without restarting the shell.
"""

import os
import winreg
from typing import List, Optional

from src.core.logger import Logger, get_logger


def _read_registry_env(hkey, subkey_path: str) -> str:
    """Import non-PATH variables into os.environ and return the raw PATH string."""
    raw_path = ""
    try:
        with winreg.OpenKey(hkey, subkey_path) as key:
            num_vals = winreg.QueryInfoKey(key)[1]
            for idx in range(num_vals):
                name, val, _ = winreg.EnumValue(key, idx)
                if name.upper() == "PATH":
                    raw_path = str(val)
                else:
                    expanded = os.path.expandvars(str(val))
                    # Avoid storing unexpanded placeholder tokens
                    if expanded and not (expanded.startswith("%") and expanded.endswith("%")):
                        os.environ[name] = expanded
    except OSError:
        return ""
    return raw_path


def _ensure_valid_comspec() -> None:
    """Ensure COMSPEC points to an existing cmd.exe binary."""
    current = os.environ.get("COMSPEC", "")
    if not current or "%" in current or not os.path.exists(current):
        system_root = os.environ.get("SystemRoot", os.environ.get("windir", r"C:\Windows"))
        real_cmd = os.path.join(system_root, "System32", "cmd.exe")
        if os.path.exists(real_cmd):
            os.environ["COMSPEC"] = real_cmd


def _merge_path_segments(raw_paths: List[str]) -> List[str]:
    """Expand and deduplicate semicolon-separated PATH segments in order."""
    combined: List[str] = []
    seen = set()
    for raw in raw_paths:
        if not raw:
            continue
        for seg in raw.split(";"):
            clean = seg.strip()
            if not clean:
                continue
            expanded = os.path.expandvars(clean)
            key = expanded.lower()
            if key not in seen:
                seen.add(key)
                combined.append(expanded)
    return combined


def refresh_environment(log: Optional[Logger] = None) -> None:
    """Reload Windows Machine + User environment variables and rebuild PATH."""
    active_logger = log or get_logger()
    try:
        # 1. Load Machine and User environment hives from the Windows Registry
        system_path = _read_registry_env(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        )
        user_path = _read_registry_env(winreg.HKEY_CURRENT_USER, r"Environment")

        # 2. Repair COMSPEC if registry expansion left it invalid
        _ensure_valid_comspec()

        # 3. Rebuild deduplicated PATH preserving Machine -> User precedence
        combined_parts = _merge_path_segments([system_path, user_path])
        if combined_parts:
            os.environ["PATH"] = ";".join(combined_parts)
    except Exception as exc:
        active_logger.debug("Unable to refresh environment variables", error=str(exc))
