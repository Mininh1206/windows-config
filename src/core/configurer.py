"""Declarative post-installation configuration engine for Windows applications.

Deploys static dotfiles with timestamped backups, enforces path-traversal
guards, runs configure.ps1/configure.py hooks with UTF-8 safety and zero
command-line path interpolation, applies environment variables, and coordinates
process stop/restart lifecycles.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
from typing import Callable, Dict, List, Optional

from src.core.logger import Logger, get_logger
from src.core.paths import resolve_path_vars, safe_join_within
from src.core.process_manager import (
    is_process_running,
    launch_detached_process,
    restart_processes,
    stop_processes,
)

# Generous timeout for configuration hooks that may install modules or run DISM
CONFIG_HOOK_TIMEOUT_SEC = 300
CONFIG_COMMAND_TIMEOUT_SEC = 180

# Re-export symbols for backward compatibility with existing callers and tests
__all__ = [
    "resolve_path_vars",
    "is_process_running",
    "stop_processes",
    "launch_detached_process",
    "restart_processes",
    "apply_direct_configuration",
]


def _deploy_static_files(
    app_folder_path: str,
    file_rules: List[Dict],
    notify: Callable[[str], None],
    log: Logger,
) -> bool:
    """Copy declared static dotfiles from files/ to resolved OS destinations."""
    overall_ok = True
    files_dir = os.path.join(app_folder_path, "files")

    for rule in file_rules:
        src_name = rule.get("source")
        dest_raw = rule.get("destination")
        create_backup = rule.get("create_backup", True)
        if not src_name or not dest_raw:
            continue

        # Block path-traversal attempts inside manifest source references
        try:
            src_path = safe_join_within(files_dir, src_name)
        except ValueError as exc:
            log.error("Blocked unsafe source path in manifest", source=src_name, error=str(exc))
            overall_ok = False
            continue

        dest_path = resolve_path_vars(dest_raw)
        if not os.path.exists(src_path):
            log.warning("Declared source file missing", source=src_name, files_dir=files_dir)
            continue

        # Ensure target directory exists and back up any pre-existing file
        try:
            notify(f"Deploying {src_name}...")
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            if os.path.exists(dest_path) and create_backup:
                # Preserve the original file using a sortable timestamp suffix
                bak_suffix = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                bak_path = f"{dest_path}.bak_{bak_suffix}"
                log.warning("Creating backup before overwrite", backup=bak_path)
                shutil.copy2(dest_path, bak_path)

            # Copy while preserving metadata timestamps
            log.info("Deploying static file", source=src_name, destination=dest_path)
            shutil.copy2(src_path, dest_path)
        except OSError as exc:
            log.error("Failed to deploy static file", source=src_name, error=str(exc))
            overall_ok = False

    return overall_ok


def _run_config_hook(
    app_folder_path: str,
    notify: Callable[[str], None],
    log: Logger,
) -> tuple[bool, bool]:
    """Execute configure.ps1 or configure.py if present. Returns (ok, ps1_ran)."""
    script_ps1 = os.path.join(app_folder_path, "configure.ps1")
    script_py = os.path.join(app_folder_path, "configure.py")

    if os.path.exists(script_ps1):
        log.info("Executing configure.ps1 hook", script=script_ps1)
        notify("Running configuration script...")
        try:
            ps_exe = "pwsh" if shutil.which("pwsh") else "powershell"
            # Pass script path via environment variable to eliminate command interpolation
            hook_env = dict(os.environ)
            hook_env["_WC_SCRIPT_PATH"] = script_ps1
            ps_command = (
                "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "$content = [System.IO.File]::ReadAllText($env:_WC_SCRIPT_PATH, [System.Text.Encoding]::UTF8); "
                "$sb = [ScriptBlock]::Create($content); & $sb"
            )
            ps_cmd = [
                ps_exe,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps_command,
            ]
            res = subprocess.run(
                ps_cmd,
                cwd=app_folder_path,
                env=hook_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=CONFIG_HOOK_TIMEOUT_SEC,
            )
            log.log_raw(res.stdout)
            log.log_raw(res.stderr)
            if res.returncode != 0:
                log.warning("configure.ps1 exited with non-zero code", returncode=res.returncode)
            return True, True
        except (OSError, subprocess.SubprocessError) as exc:
            log.error("Failed to execute configure.ps1", error=str(exc))
            return False, False

    # Support Python hooks as an alternative to PowerShell hooks
    if os.path.exists(script_py):
        log.info("Executing configure.py hook", script=script_py)
        notify("Running configuration script...")
        try:
            # Invoke with the active Python interpreter to preserve venv/packages
            res = subprocess.run(
                [sys.executable, script_py],
                cwd=app_folder_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=CONFIG_HOOK_TIMEOUT_SEC,
            )
            log.log_raw(res.stdout)
            log.log_raw(res.stderr)
            if res.returncode != 0:
                log.warning("configure.py exited with non-zero code", returncode=res.returncode)
            return True, False
        except (OSError, subprocess.SubprocessError) as exc:
            log.error("Failed to execute configure.py", error=str(exc))
            return False, False

    return True, False


def _run_post_commands(
    app_folder_path: str,
    commands: List[str],
    ps1_executed: bool,
    notify: Callable[[str], None],
    log: Logger,
) -> bool:
    """Run declarative post-install PowerShell commands from manifest.json."""
    overall_ok = True
    ps_exe = "pwsh" if shutil.which("pwsh") else "powershell"

    # Execute each manifest command in sequence, skipping duplicate hook calls
    for cmd_str in commands:
        cmd_strip = cmd_str.strip()
        if not cmd_strip or ("configure.ps1" in cmd_strip and ps1_executed):
            continue

        # Run non-interactively with UTF-8 output encoding enforced
        log.info("Executing post-install command", command=cmd_strip)
        notify("Running post-install commands...")
        try:
            ps_cmd = [
                ps_exe,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                (
                    "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                    f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {cmd_strip}"
                ),
            ]
            res = subprocess.run(
                ps_cmd,
                cwd=app_folder_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=CONFIG_COMMAND_TIMEOUT_SEC,
            )
            log.log_raw(res.stdout)
            log.log_raw(res.stderr)
            if res.returncode != 0:
                log.warning("Post-install command exited non-zero", returncode=res.returncode)
        except (OSError, subprocess.SubprocessError) as exc:
            log.error("Post-install command failed", command=cmd_strip, error=str(exc))
            overall_ok = False

    return overall_ok


def apply_direct_configuration(
    app_folder_path: str,
    target_paths: dict,
    dry_run: bool = False,
    progress_callback: Optional[Callable[[str], None]] = None,
    log: Optional[Logger] = None,
) -> bool:
    """Apply files, hooks, commands, env vars, and process restarts for an app."""
    _ = target_paths
    active_logger = log or get_logger()
    manifest_path = os.path.join(app_folder_path, "manifest.json")
    # Return early when the manifest is missing or unreadable
    if not os.path.exists(manifest_path):
        return False

    try:
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        active_logger.error("Failed to read manifest", path=manifest_path, error=str(exc))
        return False

    # Short-circuit in dry-run mode without mutating files or processes
    app_name = manifest.get("name", "Unknown")
    config_meta = manifest.get("config", {})

    def _notify(msg: str) -> None:
        if progress_callback:
            progress_callback(msg)

    active_logger.info("Applying direct configuration", app=app_name)
    _notify("Applying direct configuration...")

    if dry_run:
        active_logger.info("Simulated direct configuration", app=app_name, path=app_folder_path)
        _notify("Simulating configuration...")
        return True

    # 0. Stop active processes declared in restart_process before touching files
    restart_raw = config_meta.get("restart_process", [])
    restart_procs = [restart_raw] if isinstance(restart_raw, str) else list(restart_raw)
    launch_exe = config_meta.get("launch_executable")

    active_procs: List[str] = []
    if restart_procs:
        _notify("Checking running processes...")
        active_procs = stop_processes(restart_procs, log=active_logger)

    # 1-3. Deploy static files, run hooks, and run inline commands
    files_ok = _deploy_static_files(
        app_folder_path, config_meta.get("files", []), _notify, active_logger
    )
    hook_ok, ps1_executed = _run_config_hook(app_folder_path, _notify, active_logger)
    cmds_ok = _run_post_commands(
        app_folder_path, config_meta.get("commands", []), ps1_executed, _notify, active_logger
    )
    overall_success = files_ok and hook_ok and cmds_ok

    # 4. Export declared environment variables into the active session
    for var_name, var_val in config_meta.get("environment_vars", {}).items():
        resolved_val = resolve_path_vars(str(var_val))
        active_logger.info("Setting environment variable", name=var_name, value=resolved_val)
        os.environ[var_name] = resolved_val

    # 5. Relaunch stopped processes or explicit launch_executable
    if restart_procs or launch_exe:
        _notify("Restarting associated processes...")
        restart_processes(
            restart_procs,
            launch_executable=launch_exe,
            active_processes=active_procs,
            cwd=app_folder_path,
            log=active_logger,
        )

    if overall_success:
        active_logger.log("Direct configuration completed successfully", "SUCCESS", app=app_name)
        _notify("Configuration completed.")
    else:
        active_logger.warning("Direct configuration finished with warnings/errors", app=app_name)
        _notify("Configuration finished with warnings.")

    return overall_success
