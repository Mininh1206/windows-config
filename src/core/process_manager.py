"""Windows process lifecycle manager for safe configuration deployment.

Detects active processes, stops them cleanly to avoid file-lock conflicts while
writing dotfiles, and relaunches them afterward with hardened PowerShell quoting.
"""

import os
import shutil
import subprocess
import time
from typing import List, Optional

from src.core.logger import Logger, get_logger
from src.core.paths import escape_powershell_single_quoted, resolve_path_vars

# Guard against hanging PowerShell subprocesses during process checks
PROCESS_QUERY_TIMEOUT_SEC = 5
PROCESS_LAUNCH_TIMEOUT_SEC = 3


def _strip_exe_suffix(process_name: str) -> str:
    """Normalize a Windows process name by stripping any trailing '.exe'."""
    return process_name[:-4] if process_name.lower().endswith(".exe") else process_name


def is_process_running(
    process_name: str,
    log: Optional[Logger] = None,
) -> bool:
    """Return True if a Windows process with the given name is currently active."""
    _ = log
    if not process_name:
        return False

    # Escape single quotes before embedding into PowerShell's -Command script
    clean_name = escape_powershell_single_quoted(_strip_exe_suffix(process_name))
    try:
        # Query active processes silently and signal status via exit code
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            (
                "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                f"if (Get-Process -Name '{clean_name}' -ErrorAction SilentlyContinue) "
                "{ exit 0 } else { exit 1 }"
            ),
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=PROCESS_QUERY_TIMEOUT_SEC)
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def stop_processes(
    process_names: List[str],
    log: Optional[Logger] = None,
) -> List[str]:
    """Stop any running processes in process_names and return those that were active."""
    active_logger = log or get_logger()
    active_procs: List[str] = []
    if not process_names:
        return active_procs

    # Stop only processes that are actively running so we know which ones to relaunch
    for proc in process_names:
        clean_name = _strip_exe_suffix(proc)
        if not is_process_running(clean_name, log=active_logger):
            continue

        active_procs.append(clean_name)
        active_logger.info("Stopping active process before config deploy", process=clean_name)
        safe_name = escape_powershell_single_quoted(clean_name)
        try:
            cmd = [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                f"Stop-Process -Name '{safe_name}' -Force -ErrorAction SilentlyContinue",
            ]
            subprocess.run(cmd, capture_output=True, timeout=PROCESS_QUERY_TIMEOUT_SEC)
        except (OSError, subprocess.SubprocessError) as exc:
            active_logger.warning("Failed to stop process", process=clean_name, error=str(exc))

    # Brief pause to let Windows release file handles before overwriting dotfiles
    if active_procs:
        time.sleep(1)

    return active_procs


def launch_detached_process(
    executable_path: str,
    cwd: Optional[str] = None,
    log: Optional[Logger] = None,
) -> bool:
    """Launch a Windows executable detached without blocking the configurator."""
    active_logger = log or get_logger()
    if not executable_path:
        return False

    # Prefer os.startfile for native detached launch when the file exists
    try:
        if hasattr(os, "startfile") and os.path.exists(executable_path):
            os.startfile(executable_path)
            return True

        # Fall back to PowerShell Start-Process with escaped path literal
        safe_path = escape_powershell_single_quoted(executable_path)
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            (
                f"$p = Start-Process -FilePath '{safe_path}' "
                "-WindowStyle Normal -PassThru -ErrorAction SilentlyContinue"
            ),
        ]
        subprocess.run(
            cmd,
            cwd=cwd or os.path.dirname(executable_path),
            capture_output=True,
            timeout=PROCESS_LAUNCH_TIMEOUT_SEC,
        )
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        active_logger.debug(
            "Unable to launch detached process",
            executable=executable_path,
            error=str(exc),
        )
        return False


def _find_executable_on_disk(exe_basename: str) -> Optional[str]:
    """Locate an executable via PATH or up to 2 levels under standard install roots."""
    which_match = shutil.which(exe_basename)
    if which_match and os.path.exists(which_match):
        return which_match

    prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    prog_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local_app = os.environ.get("LOCALAPPDATA", "")

    search_roots = [
        prog_files,
        prog_files_x86,
        os.path.join(local_app, "Programs"),
        local_app,
    ]
    for root in search_roots:
        if not root or not os.path.exists(root):
            continue
        direct = os.path.join(root, exe_basename)
        if os.path.exists(direct):
            return direct
        match = _scan_subdirectories(root, exe_basename)
        if match:
            return match
    return None


def _scan_subdirectories(root: str, exe_basename: str) -> Optional[str]:
    """Search 1- and 2-level child directories under root for exe_basename."""
    try:
        entries = os.listdir(root)
    except OSError:
        return None

    for entry in entries:
        sub = os.path.join(root, entry)
        if not os.path.isdir(sub):
            continue
        candidate = os.path.join(sub, exe_basename)
        if os.path.exists(candidate):
            return candidate
        try:
            for sub_entry in os.listdir(sub):
                nested = os.path.join(sub, sub_entry, exe_basename)
                if os.path.exists(nested):
                    return nested
        except OSError:
            continue
    return None


def restart_processes(
    process_names: List[str],
    launch_executable: Optional[str] = None,
    active_processes: Optional[List[str]] = None,
    cwd: Optional[str] = None,
    log: Optional[Logger] = None,
) -> None:
    """Relaunch previously active processes or an explicit launch_executable."""
    active_logger = log or get_logger()
    to_restart = active_processes if active_processes is not None else process_names
    if not to_restart and not launch_executable:
        return

    # 1. Prefer explicit launch_executable when declared in the manifest
    if launch_executable:
        resolved_exe = resolve_path_vars(launch_executable)
        target_exe = (
            resolved_exe
            if os.path.exists(resolved_exe)
            else _find_executable_on_disk(os.path.basename(resolved_exe))
        )
        if target_exe:
            active_logger.info("Relaunching application via executable", executable=target_exe)
            launch_detached_process(target_exe, cwd=cwd or os.path.dirname(target_exe), log=active_logger)
            return

    # 2. Fall back to relaunching each stopped process by name
    ps_exe = "pwsh" if shutil.which("pwsh") else "powershell"
    for proc in to_restart:
        clean_name = _strip_exe_suffix(proc)
        active_logger.info("Relaunching process after configuration", process=clean_name)
        exe_path = _find_executable_on_disk(f"{clean_name}.exe")
        if exe_path and os.path.exists(exe_path):
            launch_detached_process(exe_path, cwd=cwd or os.path.dirname(exe_path), log=active_logger)
            continue

        safe_name = escape_powershell_single_quoted(clean_name)
        try:
            cmd = [
                ps_exe,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                f"Start-Process -FilePath '{safe_name}' -WindowStyle Normal -ErrorAction SilentlyContinue",
            ]
            subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=PROCESS_LAUNCH_TIMEOUT_SEC)
        except (OSError, subprocess.SubprocessError) as exc:
            active_logger.debug("Unable to relaunch process", process=clean_name, error=str(exc))
