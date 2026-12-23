"""Windows 11 Configurator — Unified Main Orchestrator Entry Point.

Parses CLI arguments, resolves multi-drive storage locations, runs host
diagnostics, launches the interactive TUI selector (or unattended mode),
resolves the dependency DAG, and executes the installation pipeline.
"""

import argparse
import os
import sys
from typing import Dict, List, Optional

# Ensure project root is importable when executed directly as `python src/main.py`
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.console import ConsoleWriter, default_console
from src.core.dag import resolve_app_dependencies_and_order
from src.core.diagnostics import (
    discover_applications,
    flatten_all_catalog_items,
    get_system_diagnostics,
)
from src.core.locations import export_location_env_vars, prompt_all_locations
from src.core.logger import Logger, get_logger
from src.core.pipeline import run_installation_pipeline
from src.core.tui import run_tui_app_selector
from src.core.ui import (
    print_banner,
    print_diagnostics_card,
    print_header,
    print_summary_table,
)

# Re-export discovery and diagnostics helpers for existing test imports
__all__ = [
    "get_system_diagnostics",
    "discover_applications",
    "flatten_all_catalog_items",
    "build_cli_overrides",
    "main",
]


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI flags for drive overrides, dry-run, test-mode, and single-app runs."""
    parser = argparse.ArgumentParser(description="Windows 11 Configurator - Unified Engine")
    parser.add_argument("--target-drive", default=None, help="Global default target drive")
    parser.add_argument("--drive-apps", default=None, help="Target drive for apps and runtimes")
    parser.add_argument("--drive-games", default=None, help="Target drive for games and libraries")
    parser.add_argument("--drive-data", default=None, help="Target drive for data and documents")
    parser.add_argument("--drive", action="append", help="Override specific pool (format: id=drive)")
    parser.add_argument("--dry-run", action="store_true", help="Simulation mode without OS changes")
    parser.add_argument("--test-mode", action="store_true", help="Unattended run across active apps")
    parser.add_argument("--app", default=None, help="Install a single application or extra by ID")
    return parser.parse_args(argv)


def build_cli_overrides(args: argparse.Namespace) -> Dict[str, str]:
    """Assemble per-location drive overrides from parsed CLI arguments."""
    overrides: Dict[str, str] = {}
    if args.target_drive:
        overrides["apps"] = args.target_drive
        overrides["games"] = args.target_drive
        overrides["data"] = args.target_drive
    if args.drive_apps:
        overrides["apps"] = args.drive_apps
    if args.drive_games:
        overrides["games"] = args.drive_games
    if args.drive_data:
        overrides["data"] = args.drive_data
    for spec in args.drive or []:
        if "=" in spec:
            key, val = spec.split("=", 1)
            overrides[key.strip().lower()] = val.strip()
    return overrides


def _select_catalog_items(
    args: argparse.Namespace,
    discovered: List[Dict],
    all_flat: List[Dict],
    log: Logger,
    out: ConsoleWriter,
) -> List[Dict]:
    """Select target applications via --app, --test-mode, or interactive TUI."""
    if args.app:
        target_id = args.app.lower()
        matches = [it for it in all_flat if it["manifest"].get("id", "").lower() == target_id]
        if not matches:
            log.error("Application or extra ID not found", app_id=args.app)
            return []
        item = matches[0]
        if item["manifest"].get("disabled", False) or item["manifest"].get("enabled") is False:
            reason = item["manifest"].get("disabled_reason", "Requires manual installer")
            log.warning("Selected item is marked disabled", app=item["manifest"].get("name"), reason=reason)
        log.info("Selected specific item", app=item["manifest"].get("name"))
        return matches

    if args.test_mode:
        active = [
            it for it in all_flat
            if not it["manifest"].get("disabled", False) and it["manifest"].get("enabled") is not False
        ]
        log.info("Unattended test mode selecting active catalog items", count=len(active))
        return active

    # Interactive mode: launch the TUI tree selector
    selected = run_tui_app_selector(discovered, console=out)
    if not selected:
        log.info("Execution cancelled by user or empty selection")
    return selected


def main(
    argv: Optional[List[str]] = None,
    log: Optional[Logger] = None,
    console: Optional[ConsoleWriter] = None,
) -> None:
    """Run the end-to-end Windows 11 Configurator CLI workflow."""
    args = _parse_args(argv)
    active_logger = log or get_logger()
    out = console or default_console()

    script_root = os.path.abspath(os.path.dirname(__file__))
    project_root = os.path.abspath(os.path.join(script_root, ".."))
    installers_dir = os.path.join(project_root, "instaladores")

    # 1. Banner, drive selection, and host diagnostics
    print_banner(console=out)
    active_logger.info("Initializing Windows 11 Configurator", dry_run=args.dry_run)
    if args.dry_run:
        active_logger.warning("Dry-run simulation mode enabled: no OS changes will be applied")

    cli_overrides = build_cli_overrides(args)
    is_interactive = not (args.test_mode or args.app)
    selected_drives = prompt_all_locations(cli_overrides=cli_overrides, interactive=is_interactive)
    export_location_env_vars(selected_drives)

    sys_info = get_system_diagnostics(selected_drives)
    print_diagnostics_card(sys_info, console=out)

    # 2. Catalog discovery and item selection
    discovered = discover_applications(script_root, log=active_logger)
    if not discovered:
        active_logger.error("No applications discovered under apps/")
        return

    all_flat = flatten_all_catalog_items(discovered)
    selected = _select_catalog_items(args, discovered, all_flat, active_logger, out)
    if not selected:
        return

    # 3. DAG dependency resolution and pipeline execution
    ordered_selected = resolve_app_dependencies_and_order(selected, all_flat)
    if len(ordered_selected) > len(selected):
        active_logger.info("Auto-included prerequisite dependencies", count=len(ordered_selected) - len(selected))

    print_header("Installation & Configuration Pipeline", console=out)
    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    target_paths = {
        "DriveLetter": sys_info["TargetDrive"],
        "DriveApps": selected_drives.get("apps", "C:"),
        "DriveGames": selected_drives.get("games", "C:"),
        "DriveData": selected_drives.get("data", "C:"),
        "UserProfilePath": user_profile,
        "AppDataPath": os.environ.get("APPDATA", ""),
        "LocalAppDataPath": os.environ.get("LOCALAPPDATA", ""),
        "DocumentsPath": os.environ.get("DOCUMENTS", os.path.join(user_profile, "Documents")),
    }

    summary_results = run_installation_pipeline(
        ordered_selected=ordered_selected,
        installers_dir=installers_dir,
        target_drive=sys_info["TargetDrive"],
        target_paths=target_paths,
        dry_run=args.dry_run,
        log=active_logger,
        console=out,
    )

    # 4. Final summary table
    print_summary_table(summary_results, console=out)
    active_logger.log("Configurator execution finished", "SUCCESS", log_file=active_logger.log_file)


if __name__ == "__main__":
    main()
