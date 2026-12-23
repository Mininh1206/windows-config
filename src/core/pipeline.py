"""Installation and configuration execution pipeline with parent-extra lifecycle.

Coordinates Keep-Awake power management, dual progress bars, fault isolation
per application, and deferred parent configuration so parent apps finish
configuring only after all their selected extras are installed.
"""

import os
from typing import Dict, List, Optional, Set, Tuple

from src.core.configurer import apply_direct_configuration
from src.core.console import ConsoleWriter, default_console
from src.core.installer import install_app
from src.core.logger import Logger, get_logger
from src.core.power import keep_awake
from src.core.tui import CATEGORY_NAMES
from src.core.ui import finish_progress_item, render_dual_progress


def _has_direct_config(manifest: Dict, folder: str) -> bool:
    """Return True if an app declares static files, commands, env vars, or hooks."""
    config_meta = manifest.get("config", {})
    return (
        config_meta.get("has_direct_config", False)
        or manifest.get("has_direct_config", False)
        or bool(config_meta.get("files"))
        or bool(config_meta.get("commands"))
        or bool(config_meta.get("environment_vars"))
        or bool(config_meta.get("restart_process"))
        or os.path.exists(os.path.join(folder, "configure.ps1"))
        or os.path.exists(os.path.join(folder, "configure.py"))
    )


def _format_summary_row(
    app_name: str,
    dry_run: bool,
    install_success: bool,
    config_success: bool,
    already_installed: bool,
    has_direct_config: bool,
) -> Dict[str, str]:
    """Compute standardized English summary table fields for one processed item."""
    # Map combined install/config outcome to standardized English status labels
    was_configured = has_direct_config and config_success
    if dry_run:
        status_text, installed_text = "SIMULATED", "Simulated"
    elif already_installed and was_configured:
        status_text, installed_text = "CONFIGURED", "Present"
    elif already_installed:
        status_text, installed_text = "INSTALLED", "Present"
    elif install_success and config_success:
        status_text, installed_text = "SUCCESS", "Yes (New)"
    else:
        status_text, installed_text = "ERROR", "No"

    # Express configuration outcome as Yes, No, or N/A
    configured_text = (
        "Yes"
        if (config_success and has_direct_config)
        else ("N/A" if not has_direct_config else "No")
    )
    return {
        "Application": app_name,
        "Installed": installed_text,
        "Configured": configured_text,
        "Status": status_text,
    }


def _process_single_item(
    item: Dict,
    idx: int,
    total_apps: int,
    installers_dir: str,
    target_drive: str,
    target_paths: Dict[str, str],
    dry_run: bool,
    parent_pending_extras: Dict[str, Set[str]],
    deferred_parent_data: Dict[str, Dict],
    log: Logger,
    out: ConsoleWriter,
) -> Dict[str, str]:
    """Install and configure a single catalog item with full exception isolation."""
    manifest = item["manifest"]
    folder = item["folder_path"]
    app_id = manifest.get("id", "")
    app_name = manifest.get("name", "Unknown")
    phase_name = CATEGORY_NAMES.get(manifest.get("category", "utilidades"), "APPS")
    has_cfg = _has_direct_config(manifest, folder)
    has_pending = bool(parent_pending_extras.get(app_id))
    total_steps = 3 if has_cfg else 2

    def _progress(step_desc: str, step_num: int = 1) -> None:
        render_dual_progress(
            idx, total_apps, app_name, step_num, total_steps, step_desc, phase_name, console=out
        )

    install_ok, config_ok, already_installed = False, False, False
    log.info("Processing catalog item", app=app_name, app_id=app_id)
    try:
        # Step 1: Presence check and package installation
        _progress("Starting installation...", 1)
        install_ok, already_installed = install_app(
            manifest,
            installers_dir=installers_dir,
            target_drive=target_drive,
            dry_run=dry_run,
            progress_callback=lambda msg: _progress(msg, 1),
            log=log,
        )

        # Step 2: Direct configuration (deferred if selected extras are still pending)
        if install_ok:
            if has_pending:
                log.info("Deferring parent configuration until extras finish", app=app_name)
                _progress("Installed. Deferring config until extras finish...", 2)
                deferred_parent_data[app_id] = {"item": item, "has_direct_config": has_cfg}
                config_ok = True
            elif has_cfg:
                _progress("Applying dotfiles and configuration...", 2)
                config_ok = apply_direct_configuration(
                    folder, target_paths, dry_run=dry_run,
                    progress_callback=lambda msg: _progress(msg, 2), log=log,
                )
            else:
                config_ok = True

        _progress("Finalizing component...", total_steps)

        # Step 3: If this extra completes a parent's pending set, run parent config now
        parent_id = item.get("parent_app_id") or manifest.get("parent_app")
        if parent_id and parent_id in parent_pending_extras:
            parent_pending_extras[parent_id].discard(app_id)
            if not parent_pending_extras[parent_id] and parent_id in deferred_parent_data:
                p_info = deferred_parent_data[parent_id]
                if p_info["has_direct_config"]:
                    log.info("Running deferred parent configuration", parent_id=parent_id)
                    apply_direct_configuration(
                        p_info["item"]["folder_path"], target_paths, dry_run=dry_run, log=log
                    )
    except Exception as exc:
        log.error("Unhandled error processing application", app=app_name, error=str(exc))
        install_ok, config_ok = False, False

    # Commit the permanent status badge for this item and return its table row
    finish_progress_item(
        app_name,
        success=(install_ok and config_ok),
        already_installed=already_installed,
        was_configured=(has_cfg and config_ok),
        console=out,
    )
    return _format_summary_row(app_name, dry_run, install_ok, config_ok, already_installed, has_cfg)


def run_installation_pipeline(
    ordered_selected: List[Dict],
    installers_dir: str,
    target_drive: str,
    target_paths: Dict[str, str],
    dry_run: bool = False,
    log: Optional[Logger] = None,
    console: Optional[ConsoleWriter] = None,
) -> List[Dict[str, str]]:
    """Execute the full ordered installation/configuration pipeline under Keep-Awake."""
    active_logger = log or get_logger()
    out = console or default_console()

    # Map parent_app_id -> set of selected child extras to enforce parent-extra lifecycle
    parent_pending_extras: Dict[str, Set[str]] = {}
    for item in ordered_selected:
        parent_id = item.get("parent_app_id") or item["manifest"].get("parent_app")
        if parent_id:
            parent_pending_extras.setdefault(parent_id, set()).add(item["manifest"]["id"])

    deferred_parent_data: Dict[str, Dict] = {}
    summary_results: List[Dict[str, str]] = []
    total_apps = len(ordered_selected)

    # Keep the Windows host awake for the entire pipeline duration
    with keep_awake(log=active_logger):
        for idx, item in enumerate(ordered_selected, 1):
            row = _process_single_item(
                item, idx, total_apps, installers_dir, target_drive, target_paths,
                dry_run, parent_pending_extras, deferred_parent_data, active_logger, out,
            )
            summary_results.append(row)

    return summary_results
