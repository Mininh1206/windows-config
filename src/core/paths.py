"""Unified path resolution, path-traversal guards, and PowerShell escaping utilities.

This module centralizes environment-variable expansion and path safety checks
so both the installer and configurer layers share a single source of truth (DRY).
"""

import os
import re


def _resolve_documents_dir(user_profile: str) -> str:
    """Resolve the user's Documents folder, honoring Windows folder redirection."""
    documents = os.environ.get("DOCUMENTS")
    if documents:
        return documents

    # Query the Windows User Shell Folders registry key when DOCUMENTS is unset
    try:
        import winreg

        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            val, _ = winreg.QueryValueEx(key, "Personal")
            if val:
                return os.path.expandvars(str(val))
    except OSError:
        # Non-Windows hosts or restricted registry contexts fall back gracefully
        pass

    return os.path.join(user_profile, "Documents")


def resolve_path_vars(path_str: str) -> str:
    """Expand drive aliases, PowerShell $env tokens, and Windows %VAR% placeholders.

    Supports:
    - Multi-drive tokens: $DRIVE_APPS, $DRIVE_GAMES, $DRIVE_DATA, $TARGET_DRIVE
    - Shell aliases: $HOME, $ProgramData, $env:DOCUMENTS
    - PowerShell syntax: $env:VAR, ${env:VAR}, $env:ProgramFiles(x86)
    - Standard Windows syntax: %APPDATA%, %LOCALAPPDATA%
    """
    if not path_str:
        return ""

    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    documents = _resolve_documents_dir(user_profile)

    drive_apps = os.environ.get("DRIVE_APPS", os.environ.get("TARGET_DRIVE", "C:"))
    drive_games = os.environ.get("DRIVE_GAMES", "C:")
    drive_data = os.environ.get("DRIVE_DATA", "C:")
    target_drive = os.environ.get("TARGET_DRIVE", drive_apps)

    # 1. Replace custom multi-drive and profile aliases
    resolved = path_str.replace("$DRIVE_APPS", drive_apps)
    resolved = resolved.replace("$DRIVE_GAMES", drive_games)
    resolved = resolved.replace("$DRIVE_DATA", drive_data)
    resolved = resolved.replace("$TARGET_DRIVE", target_drive)
    resolved = resolved.replace("$HOME", user_profile)
    resolved = resolved.replace("$env:DOCUMENTS", documents)

    # 2. Expand braced PowerShell environment tokens such as ${env:LOCALAPPDATA}
    def _replace_env_token(match: re.Match) -> str:
        var_name = match.group(1)
        val = os.environ.get(var_name)
        return val if val is not None else match.group(0)

    resolved = re.sub(
        r"\$\{env:([a-zA-Z0-9_]+(?:\([a-zA-Z0-9_]+\))?)\}",
        _replace_env_token,
        resolved,
        flags=re.IGNORECASE,
    )

    # 3. Expand unbraced PowerShell environment tokens such as $env:APPDATA
    resolved = re.sub(
        r"\$env:([a-zA-Z0-9_]+(?:\([a-zA-Z0-9_]+\))?)",
        _replace_env_token,
        resolved,
        flags=re.IGNORECASE,
    )

    # 4. Expand ProgramData alias and standard Windows %VAR% tokens
    resolved = resolved.replace(
        "$ProgramData",
        os.environ.get("ProgramData", r"C:\ProgramData"),
    )
    resolved = os.path.expandvars(resolved)
    return os.path.normpath(resolved)


def safe_join_within(base_dir: str, relative_path: str) -> str:
    """Join a relative path under base_dir and reject any path-traversal escape.

    Raises ValueError if the resolved target escapes base_dir (for example via
    '..' segments or an absolute path pointing outside the allowed root).
    """
    if not base_dir or not relative_path:
        raise ValueError("Both base_dir and relative_path must be non-empty.")

    abs_base = os.path.abspath(base_dir)
    abs_target = os.path.abspath(os.path.join(abs_base, relative_path))

    # Ensure the resolved target stays strictly inside the base directory tree
    try:
        common = os.path.commonpath([abs_base, abs_target])
    except ValueError as exc:
        # Occurs on Windows when base_dir and target are on different drives
        raise ValueError(
            f"Target path '{relative_path}' escapes base directory '{abs_base}'."
        ) from exc

    if common != abs_base:
        raise ValueError(
            f"Target path '{relative_path}' escapes base directory '{abs_base}'."
        )

    return abs_target


def escape_powershell_single_quoted(value: str) -> str:
    """Escape a string for safe embedding inside PowerShell single quotes.

    In PowerShell, single-quoted strings treat all characters literally except
    for single quotes themselves, which are escaped by doubling them (' -> '').
    """
    return str(value).replace("'", "''")
